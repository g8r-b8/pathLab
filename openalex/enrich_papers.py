#!/usr/bin/env python3
"""Enrich existing papers rows with abstract + field-of-study from
Semantic Scholar. We rate-limited ourselves out of OpenAlex for ~21 hours,
so this uses Semantic Scholar's free /paper/batch endpoint which accepts up
to 500 IDs per call and returns abstract + s2FieldsOfStudy.

IDs are passed as `OpenAlex:W12345` (preferred — we have these for every
row), falling back to `DOI:<doi>` where the openalex id is absent.

Usage:
    uv run python3 openalex/enrich_papers.py               # backfill all
    uv run python3 openalex/enrich_papers.py --limit 500   # smoke test
"""
import argparse, json, sqlite3, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import requests

HERE = Path(__file__).parent
DB   = HERE.parent / "quant_programs.db"

BASE  = "https://api.semanticscholar.org/graph/v1"
BATCH = 100             # S2 allows up to 500; 100 keeps errors contained
TIMEOUT = 30
MAX_WORKERS = 1         # S2 unauthenticated: ~1 RPS
RATE_PER_SEC = 0.5      # 0.5 req/s to absorb inevitable 429 retries
FIELDS = "title,abstract,openAccessPdf,s2FieldsOfStudy,externalIds,citationCount"

_TLS = threading.local()
def _sess():
    s = getattr(_TLS, "s", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": "pathLab-enricher (+wingatejones@gmail.com)"})
        _TLS.s = s
    return s


class RateLimiter:
    def __init__(self, rps):
        self.iv = 1.0 / rps
        self.lock = threading.Lock()
        self.next_at = 0.0
    def acquire(self):
        with self.lock:
            now = time.monotonic()
            wait = self.next_at - now
            if wait > 0:
                time.sleep(wait); self.next_at += self.iv
            else:
                self.next_at = now + self.iv

RL = RateLimiter(RATE_PER_SEC)
DB_LOCK = threading.Lock()


def s2_batch(ids):
    for attempt in range(5):
        RL.acquire()
        try:
            r = _sess().post(f"{BASE}/paper/batch",
                             params={"fields": FIELDS},
                             json={"ids": ids}, timeout=TIMEOUT)
        except requests.RequestException as e:
            time.sleep(2 + attempt); continue
        if r.status_code == 429:
            wait = int(r.headers.get("Retry-After", "5"))
            time.sleep(min(wait, 30) + attempt)
            continue
        if r.status_code >= 500:
            time.sleep(2 + attempt); continue
        r.raise_for_status()
        return r.json()
    return []


def pick_primary_field(s2fields):
    """Prefer publisher-supplied 'external' source, else s2-fos-model."""
    if not s2fields:
        return ""
    ext = [f["category"] for f in s2fields if f.get("source") == "external"]
    if ext:
        return ext[0]
    model = [f["category"] for f in s2fields if f.get("source") == "s2-fos-model"]
    return model[0] if model else (s2fields[0].get("category") or "")


def build_update(row, s2):
    abstract = (s2.get("abstract") or "") or None
    primary_field = pick_primary_field(s2.get("s2FieldsOfStudy"))
    topics_json = json.dumps(s2.get("s2FieldsOfStudy") or []) or None
    # Prefer S2 open-access PDF if we don't have one yet
    oa_url = (s2.get("openAccessPdf") or {}).get("url") or ""
    return abstract, primary_field or None, topics_json, oa_url


def enrich_batch(conn, batch_rows):
    # batch_rows: list of (paper_id, openalex_work_id, doi)
    # S2 only accepts DOI/MAG/DBLP/ACL/ARXIV/PMID/PMCID/CorpusId/URL — not OpenAlex.
    # We use DOI where present and skip others (90% coverage in our table).
    lookup = {}
    ids = []
    for pid, _wid, doi in batch_rows:
        if not doi:
            continue
        key = f"DOI:{doi}"
        ids.append(key); lookup[key] = pid

    if not ids:
        return 0

    results = s2_batch(ids)
    now = int(time.time())
    updates = []
    for key, data in zip(ids, results):
        if not data:
            continue
        pid = lookup[key]
        abstract, primary_field, topics_json, oa_url = build_update(None, data)
        updates.append((abstract, primary_field, topics_json, oa_url, pid))

    with DB_LOCK:
        for u in updates:
            abstract, primary_field, topics_json, oa_url, pid = u
            # only overwrite oa_url if we don't already have one
            conn.execute(
                "UPDATE papers SET "
                "  abstract = COALESCE(?, abstract),"
                "  primary_field = COALESCE(?, primary_field),"
                "  topics_json = COALESCE(?, topics_json),"
                "  oa_url = CASE WHEN (oa_url IS NULL OR oa_url = '') THEN ? ELSE oa_url END "
                "WHERE id = ?",
                (abstract, primary_field, topics_json, oa_url, pid))
        conn.commit()
    return len(updates)


def iter_targets(conn, limit):
    # Only pull rows that have a DOI (S2's only supported id here) AND are
    # still missing enrichment data.
    q = ("SELECT id, openalex_work_id, doi FROM papers "
         "WHERE doi != '' AND doi IS NOT NULL "
         "  AND ((abstract IS NULL OR abstract = '') "
         "    OR (primary_field IS NULL OR primary_field = '')) "
         "ORDER BY id")
    if limit:
        q += f" LIMIT {int(limit)}"
    return list(conn.execute(q))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--batch", type=int, default=BATCH)
    ap.add_argument("--workers", type=int, default=MAX_WORKERS)
    args = ap.parse_args()

    conn = sqlite3.connect(DB, check_same_thread=False, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")

    targets = iter_targets(conn, args.limit)
    total = len(targets)
    print(f"enriching {total} papers in batches of {args.batch}, {args.workers} workers")

    batches = [targets[i:i+args.batch] for i in range(0, total, args.batch)]
    done = updated = 0
    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(enrich_batch, conn, b): b for b in batches}
        for fut in as_completed(futs):
            try:
                n = fut.result()
                updated += n
            except Exception as e:
                print(f"  ! batch err: {e}")
                n = 0
            done += 1
            elapsed = time.monotonic() - t0
            rate = done / elapsed if elapsed else 0
            eta = (len(batches) - done) / rate if rate else 0
            print(f"  [{done}/{len(batches)}] +{n} rows, total updated={updated} "
                  f"({rate:.2f} batch/s, ETA {eta/60:.1f}m)")

    print(f"done. {updated}/{total} papers enriched")


if __name__ == "__main__":
    main()
