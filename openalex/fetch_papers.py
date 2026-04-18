#!/usr/bin/env python3
"""Look up each faculty row in OpenAlex and store their top works.

Usage:
    uv run python3 openalex/fetch_papers.py               # full run, resumable
    uv run python3 openalex/fetch_papers.py --limit 20    # smoke test
    uv run python3 openalex/fetch_papers.py --school MIT  # one school

Rate policy: OpenAlex 'polite pool' via mailto param (10 req/s soft cap).
We cap per-author to the top 50 works by citation count, which is plenty
for getting a faculty member's impactful / downloadable papers.
"""
import argparse, datetime as dt, json, sqlite3, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote_plus
import requests

HERE = Path(__file__).parent
DB   = HERE.parent / "quant_programs.db"
MAIL = "wingatejones@gmail.com"
BASE = "https://api.openalex.org"

WORKS_PER_AUTHOR = 50   # top cited works per faculty
REQ_TIMEOUT      = 25
MAX_WORKERS      = 6
RATE_PER_SEC     = 8    # global cap; polite-pool-safe, with margin for 429

_TLS = threading.local()
def _sess():
    s = getattr(_TLS, "s", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": f"pathLab-scraper (+mailto:{MAIL})"})
        _TLS.s = s
    return s

# Simple token-bucket rate limiter shared by all workers.
class RateLimiter:
    def __init__(self, rate_per_sec):
        self.interval = 1.0 / rate_per_sec
        self.lock = threading.Lock()
        self.next_at = 0.0
    def acquire(self):
        with self.lock:
            now = time.monotonic()
            wait = self.next_at - now
            if wait > 0:
                time.sleep(wait)
                self.next_at += self.interval
            else:
                self.next_at = now + self.interval

RL = RateLimiter(RATE_PER_SEC)

# DB writes are serialized through this lock so the shared connection is safe.
DB_LOCK = threading.Lock()

# Our school name -> OpenAlex institution id. Verified interactively.
SCHOOL_TO_INST = {
    "Baruch":                         "I141810926",
    "Berkeley":                       "I95457486",
    "Boston University":              "I111088046",
    "Brown":                          "I27804330",
    "CMU":                            "I74973139",
    "Cambridge":                      "I241749",
    "Columbia":                       "I78577930",
    "Cornell":                        "I205783295",
    "Duke":                           "I170897317",
    "ETH Zurich":                     "I35440088",
    "Ecole Polytechnique / Sorbonne": "I39804081",
    "Georgia Tech":                   "I130701444",
    "Harvard":                        "I136199984",
    "Imperial College London":        "I47508984",
    "LSE":                            "I909854389",
    "MIT":                            "I63966007",
    "NYU Courant":                    "I57206974",
    "NYU Tandon":                     "I57206974",
    "Northwestern":                   "I111979921",
    "Oxford":                         "I40120149",
    "Penn":                           "I79576946",
    "Princeton":                      "I20089843",
    "Rutgers":                        "I102322142",
    "Stanford":                       "I97018004",
    "Stony Brook":                    "I59553526",
    "Toronto":                        "I185261750",
    "UC Irvine":                      "I204250578",
    "UC Santa Barbara":               "I154570441",
    "UCLA":                           "I161318765",
    "UCSD":                           "I36258959",
    "UChicago":                       "I40347166",
    "UNC Charlotte":                  "I102149020",
    "UT Austin":                      "I86519309",
    "University of Washington":       "I201448701",
    "Yale":                           "I32971472",
}


def get(url, **params):
    params["mailto"] = MAIL
    for attempt in range(4):
        RL.acquire()
        try:
            r = _sess().get(url, params=params, timeout=REQ_TIMEOUT)
        except requests.RequestException:
            time.sleep(1.0 + attempt)
            continue
        if r.status_code == 429:
            # server asked us to back off; grow wait exponentially
            time.sleep(2 ** attempt)
            continue
        r.raise_for_status()
        return r.json()
    # final attempt
    r = _sess().get(url, params=params, timeout=REQ_TIMEOUT)
    r.raise_for_status()
    return r.json()


def find_author(name, school):
    """Return (openalex_author_id, display_name, works_count, cited_by_count)
    or None if no confident match."""
    inst_id = SCHOOL_TO_INST.get(school)
    if not inst_id:
        return None

    # Primary: search by name, filter to institution (all historical
    # affiliations, not just last-known — catches emeritus and people with
    # empty last-known fields).
    data = get(f"{BASE}/authors",
               search=name,
               filter=f"affiliations.institution.id:{inst_id}",
               per_page=5)
    cands = data.get("results", [])
    if not cands:
        # Fallback: drop institution filter and take first name match — only
        # if exactly one result, to avoid wrong-person collisions.
        data = get(f"{BASE}/authors", search=name, per_page=3)
        cands = data.get("results", [])
        if len(cands) != 1:
            return None

    best = cands[0]
    return (best["id"].rsplit("/", 1)[-1],
            best.get("display_name", ""),
            best.get("works_count", 0),
            best.get("cited_by_count", 0))


WORKS_SELECT = ",".join([
    "id","doi","title","publication_year","cited_by_count",
    "open_access","primary_location","primary_topic","topics",
    "abstract_inverted_index",
])


def fetch_works(author_id, limit=WORKS_PER_AUTHOR):
    data = get(f"{BASE}/works",
               filter=f"authorships.author.id:{author_id}",
               sort="cited_by_count:desc",
               per_page=min(limit, 100),
               select=WORKS_SELECT)
    return data.get("results", [])[:limit]


def _reconstruct_abstract(inv_index):
    """OpenAlex stores abstracts as {word: [positions]}. Flatten to text."""
    if not inv_index:
        return ""
    flat = []
    for word, positions in inv_index.items():
        for p in positions:
            flat.append((p, word))
    flat.sort()
    return " ".join(w for _, w in flat)


def _paper_row(name, school, author_id, w):
    doi = (w.get("doi") or "").replace("https://doi.org/", "")
    oa  = w.get("open_access") or {}
    pl  = w.get("primary_location") or {}
    src = pl.get("source") or {}
    pt  = w.get("primary_topic") or {}
    field    = ((pt.get("field") or {}).get("display_name")) or ""
    subfield = ((pt.get("subfield") or {}).get("display_name")) or ""
    topic    = pt.get("display_name") or ""
    topics_compact = [
        {"name": t.get("display_name"),
         "field": ((t.get("field") or {}).get("display_name")),
         "score": t.get("score")}
        for t in (w.get("topics") or [])
    ]
    abstract = _reconstruct_abstract(w.get("abstract_inverted_index"))
    return (name, school, author_id,
            w["id"].rsplit("/", 1)[-1],
            doi, w.get("title") or "",
            w.get("publication_year"),
            src.get("display_name") or "",
            w.get("cited_by_count", 0),
            oa.get("oa_url") or "",
            pl.get("landing_page_url") or "",
            f"{BASE}/works?filter=authorships.author.id:{author_id}",
            abstract, field, subfield, topic, json.dumps(topics_compact))


def process(conn, name, school):
    """Network phase (thread-safe — only global rate limiter), followed by a
    small lock-held DB write phase. Returns (matched_bool, n_papers_written)."""
    now = dt.datetime.utcnow().isoformat(timespec="seconds")

    # Fast path: if snapshot reconciliation already found an author id, skip
    # the find_author API call and go straight to fetching works.
    with DB_LOCK:
        row = conn.execute(
            "SELECT openalex_author_id, status FROM faculty_openalex "
            "WHERE faculty_name=? AND school=?", (name, school)).fetchone()
    if row and row[0] and row[1] == "ok_snapshot":
        author_id = row[0]
        try:
            works = fetch_works(author_id)
        except requests.HTTPError as e:
            print(f"  ! HTTP {e.response.status_code} works for {name}")
            return (True, 0)
        rows = [_paper_row(name, school, author_id, w) for w in works]
        with DB_LOCK:
            conn.execute(
                "UPDATE faculty_openalex SET status='ok', last_tried=? "
                "WHERE faculty_name=? AND school=?", (now, name, school))
            conn.executemany(
                "INSERT OR IGNORE INTO papers "
                "(faculty_name, school, openalex_author_id, openalex_work_id, doi, title, "
                " publication_year, venue, cited_by_count, oa_url, landing_page_url, source_url, "
                " abstract, primary_field, primary_subfield, primary_topic, topics_json) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                rows)
            conn.commit()
        return (True, len(works))

    try:
        match = find_author(name, school)
    except requests.HTTPError as e:
        print(f"  ! HTTP {e.response.status_code} looking up {name} ({school})")
        return (False, 0)

    if not match:
        with DB_LOCK:
            conn.execute(
                "INSERT OR REPLACE INTO faculty_openalex "
                "(faculty_name, school, status, last_tried) VALUES (?,?,?,?)",
                (name, school, "no_match", now))
            conn.commit()
        return (False, 0)

    author_id, display, wcount, ccount = match
    try:
        works = fetch_works(author_id)
    except requests.HTTPError as e:
        print(f"  ! HTTP {e.response.status_code} fetching works for {name}")
        works = []

    rows = [_paper_row(name, school, author_id, w) for w in works]
    with DB_LOCK:
        conn.execute(
            "INSERT OR REPLACE INTO faculty_openalex "
            "(faculty_name, school, openalex_author_id, openalex_display_name, "
            " works_count, cited_by_count, status, last_tried) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (name, school, author_id, display, wcount, ccount, "ok", now))
        conn.executemany(
            "INSERT OR IGNORE INTO papers "
            "(faculty_name, school, openalex_author_id, openalex_work_id, doi, title, "
            " publication_year, venue, cited_by_count, oa_url, landing_page_url, source_url, "
            " abstract, primary_field, primary_subfield, primary_topic, topics_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            rows)
        conn.commit()
    return (True, len(works))


def iter_targets(conn, limit, only_school):
    # Include status='ok_snapshot' rows — they have an author_id from the
    # snapshot pass but no papers yet; process() fast-paths them.
    q = ("SELECT DISTINCT name, school FROM faculty "
         "WHERE (school, name) NOT IN ("
         " SELECT school, faculty_name FROM faculty_openalex "
         " WHERE status IN ('ok','no_match'))")
    args = []
    if only_school:
        q += " AND school = ?"; args.append(only_school)
    q += " ORDER BY school, name"
    if limit:
        q += f" LIMIT {int(limit)}"
    return list(conn.execute(q, args))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--school", default=None)
    ap.add_argument("--workers", type=int, default=MAX_WORKERS)
    args = ap.parse_args()

    conn = sqlite3.connect(DB, check_same_thread=False, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")

    targets = iter_targets(conn, args.limit, args.school)
    total = len(targets)
    print(f"processing {total} (school, name) pairs across {args.workers} workers "
          f"(rate cap {RATE_PER_SEC} req/s)")

    matched = papers = done = 0
    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(process, conn, name, school): (name, school)
                for name, school in targets}
        for fut in as_completed(futs):
            name, school = futs[fut]
            done += 1
            try:
                ok, got = fut.result()
            except Exception as e:
                print(f"  ! worker err for {school} — {name}: {e}")
                continue
            if ok:
                matched += 1; papers += got
            if done % 25 == 0 or done == total:
                elapsed = time.monotonic() - t0
                rate = done / elapsed if elapsed else 0
                eta = (total - done) / rate if rate else 0
                print(f"  [{done}/{total}] matched={matched} papers={papers} "
                      f"({rate:.1f}/s, ETA {eta/60:.1f}m)")

    print(f"done. matched {matched}/{total} faculty, {papers} papers stored")


if __name__ == "__main__":
    main()
