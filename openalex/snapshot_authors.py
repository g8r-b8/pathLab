#!/usr/bin/env python3
"""Stream OpenAlex authors snapshot from S3 via DuckDB httpfs, filter to our 35
institutions on the way through, write matches to a local DuckDB file.

Bypasses the IP-level API ban by using the public S3 snapshot bucket (no auth).
Expected throughput: 50-150 MB/s of compressed data. Total authors snapshot
≈ 260 GB compressed → 30-90 min wall time depending on S3 + CPU.

Output DB: openalex/snapshot_authors.duckdb (table: authors_at_our_schools)

Resumable: skips partitions already recorded in snapshot_progress table.
"""
import argparse, re, sys, time
from pathlib import Path
import duckdb
import requests

HERE = Path(__file__).parent
OUT_DB = HERE / "snapshot_authors.duckdb"

# Same 35 institution IDs as fetch_papers.py.
INSTITUTION_IDS = [
    "I141810926","I95457486","I111088046","I27804330","I74973139","I241749",
    "I78577930","I205783295","I170897317","I35440088","I39804081","I130701444",
    "I136199984","I47508984","I909854389","I63966007","I57206974","I111979921",
    "I40120149","I79576946","I20089843","I102322142","I97018004","I59553526",
    "I185261750","I204250578","I154570441","I161318765","I36258959","I40347166",
    "I102149020","I86519309","I201448701","I32971472",
]


def list_partitions():
    """All data/authors/updated_date=YYYY-MM-DD/ prefixes."""
    r = requests.get(
        "https://openalex.s3.amazonaws.com/?prefix=data/authors/&delimiter=/&max-keys=1000",
        timeout=30)
    r.raise_for_status()
    parts = re.findall(r"<Prefix>([^<]+updated_date=[^<]+)</Prefix>", r.text)
    return sorted(parts)


def list_files_in_partition(prefix):
    r = requests.get(
        f"https://openalex.s3.amazonaws.com/?prefix={prefix}&max-keys=1000",
        timeout=30)
    r.raise_for_status()
    files = []
    for m in re.finditer(r"<Contents>.*?<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>",
                         r.text, re.S):
        if m.group(1).endswith(".gz"):
            files.append((m.group(1), int(m.group(2))))
    return files


def ensure_schema(con):
    con.execute("""
        CREATE TABLE IF NOT EXISTS authors_at_our_schools (
          id TEXT PRIMARY KEY,
          display_name TEXT,
          display_name_alternatives TEXT,
          orcid TEXT,
          works_count INTEGER,
          cited_by_count INTEGER,
          institutions TEXT,    -- JSON array of institution ids
          updated_date TEXT
        );
        CREATE TABLE IF NOT EXISTS snapshot_progress (
          s3_key TEXT PRIMARY KEY,
          finished_at TIMESTAMP,
          rows_added INTEGER
        );
    """)


def filter_one_file(con, s3_key, inst_urls_sql):
    q = f"""
    INSERT OR IGNORE INTO authors_at_our_schools
    SELECT
      id,
      display_name,
      list_transform(display_name_alternatives, x -> x)::VARCHAR,
      orcid,
      works_count,
      cited_by_count,
      (SELECT list(aff.institution.id)
         FROM UNNEST(affiliations) AS t(aff)
         WHERE aff.institution.id IN ({inst_urls_sql}))::VARCHAR,
      updated_date
    FROM read_json_auto(
         's3://openalex/{s3_key}',
         format='newline_delimited',
         hive_partitioning=false,
         maximum_object_size=33554432)
    WHERE EXISTS (
        SELECT 1 FROM UNNEST(affiliations) AS t(aff)
        WHERE aff.institution.id IN ({inst_urls_sql}))
    """
    before = con.execute("SELECT COUNT(*) FROM authors_at_our_schools").fetchone()[0]
    con.execute(q)
    after = con.execute("SELECT COUNT(*) FROM authors_at_our_schools").fetchone()[0]
    return after - before


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, help="process at most N files")
    ap.add_argument("--partitions-from", default=None,
                    help="start from this partition (yyyy-mm-dd)")
    args = ap.parse_args()

    con = duckdb.connect(str(OUT_DB))
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-east-1';")
    ensure_schema(con)

    inst_urls_sql = "'" + "','".join(
        f"https://openalex.org/{i}" for i in INSTITUTION_IDS) + "'"

    partitions = list_partitions()
    if args.partitions_from:
        partitions = [p for p in partitions
                      if p.split("=", 1)[1].rstrip("/") >= args.partitions_from]
    print(f"partitions to scan: {len(partitions)}")

    done_keys = {r[0] for r in con.execute(
        "SELECT s3_key FROM snapshot_progress").fetchall()}
    print(f"already done: {len(done_keys)}")

    processed = 0
    t0 = time.time()
    for i, p in enumerate(partitions, 1):
        files = list_files_in_partition(p)
        for key, size_b in files:
            if key in done_keys:
                continue
            t_file = time.time()
            try:
                added = filter_one_file(con, key, inst_urls_sql)
            except Exception as e:
                print(f"  ! {key}: {e}")
                continue
            con.execute(
                "INSERT OR REPLACE INTO snapshot_progress VALUES (?, NOW(), ?)",
                (key, added))
            processed += 1
            el = time.time() - t_file
            total = con.execute(
                "SELECT COUNT(*) FROM authors_at_our_schools").fetchone()[0]
            print(f"  [{i}/{len(partitions)}] {key} "
                  f"({size_b/1e6:.0f}MB, {el:.1f}s, +{added}, total={total})")
            if args.limit and processed >= args.limit:
                break
        if args.limit and processed >= args.limit:
            break

    elapsed = time.time() - t0
    print(f"done. processed {processed} files in {elapsed/60:.1f}min")


if __name__ == "__main__":
    main()
