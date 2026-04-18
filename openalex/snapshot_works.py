#!/usr/bin/env python3
"""Stream OpenAlex works snapshot from S3, filter to works authored by any
author currently in faculty_openalex (~2,474 matched faculty), write rows
into snapshot_works_raw inside snapshot_authors.duckdb.

Differences from the first (hung) attempt:
  - Target set is 2,474 matched faculty author ids, NOT all 3.1M institutional
    authors. DuckDB's query planner handled the EXISTS subquery fine against
    a small table; the earlier hang was from pushing that against millions.
  - Explicit join on the exploded authorships array instead of EXISTS.
  - abstract_inverted_index kept as raw JSON (VARCHAR) — reconstruction
    happens in migrate_works_to_papers.py as a second pass.

Output DB: openalex/snapshot_authors.duckdb
  table: snapshot_works_raw
    id, title, doi, publication_year, cited_by_count,
    venue, oa_url, landing_page_url,
    primary_field, primary_subfield, primary_topic,
    abstract_inverted_index_json, author_ids_json

Resumable via snapshot_works_progress.
"""
import argparse, re, sqlite3, sys, time
from pathlib import Path
import duckdb
import requests

HERE = Path(__file__).parent
DUCK_DB   = HERE / "snapshot_authors.duckdb"
PAPERS_DB = HERE.parent / "quant_programs.db"


def list_partitions():
    r = requests.get(
        "https://openalex.s3.amazonaws.com/?prefix=data/works/&delimiter=/&max-keys=1000",
        timeout=30)
    r.raise_for_status()
    return sorted(re.findall(r"<Prefix>([^<]+updated_date=[^<]+)</Prefix>", r.text))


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


def load_target_author_ids(sqlite_path):
    """Matched faculty's OpenAlex author IDs, in URL form."""
    ids = set()
    conn = sqlite3.connect(sqlite_path)
    for (aid,) in conn.execute(
        "SELECT DISTINCT openalex_author_id FROM faculty_openalex "
        "WHERE openalex_author_id IS NOT NULL "
        "  AND status IN ('ok', 'ok_snapshot')").fetchall():
        if aid.startswith("http"):
            ids.add(aid)
        else:
            ids.add(f"https://openalex.org/{aid}")
    conn.close()
    return ids


def ensure_schema(con):
    con.execute("""
        CREATE TABLE IF NOT EXISTS snapshot_works_progress (
          s3_key TEXT PRIMARY KEY,
          finished_at TIMESTAMP,
          rows_added INTEGER
        );
        CREATE TABLE IF NOT EXISTS snapshot_works_raw (
          id TEXT PRIMARY KEY,
          title TEXT,
          doi TEXT,
          publication_year INTEGER,
          cited_by_count INTEGER,
          venue TEXT,
          oa_url TEXT,
          landing_page_url TEXT,
          primary_field TEXT,
          primary_subfield TEXT,
          primary_topic TEXT,
          abstract_inverted_index_json TEXT,
          author_ids_json TEXT
        );
    """)


def load_target_ids_to_duck(con, ids):
    con.execute("DROP TABLE IF EXISTS target_authors;")
    con.execute("CREATE TEMP TABLE target_authors (id VARCHAR PRIMARY KEY);")
    con.executemany("INSERT OR IGNORE INTO target_authors VALUES (?)",
                    [(i,) for i in ids])
    (n,) = con.execute("SELECT COUNT(*) FROM target_authors").fetchone()
    print(f"  loaded {n:,} target author ids into temp table", flush=True)


def filter_one_file(con, s3_key):
    """Stream a works file, explode authorships, inner-join target_authors.
    Re-aggregate to one row per work with a list of matched author ids."""
    # abstract_inverted_index is a free-form map with user-supplied keys.
    # A handful of partitions contain entries where two keys collide and
    # DuckDB's auto-detected struct rejects the whole file. We declare an
    # explicit minimal schema and keep the abstract field as opaque JSON,
    # which accepts arbitrary object shape.
    q = f"""
    INSERT OR IGNORE INTO snapshot_works_raw
    WITH raw AS (
      SELECT *
      FROM read_json(
           's3://openalex/{s3_key}',
           format='newline_delimited',
           hive_partitioning=false,
           maximum_object_size=67108864,
           columns={{
             id: 'VARCHAR',
             title: 'VARCHAR',
             doi: 'VARCHAR',
             publication_year: 'INTEGER',
             cited_by_count: 'INTEGER',
             primary_location: 'STRUCT(source STRUCT(display_name VARCHAR), landing_page_url VARCHAR)',
             open_access: 'STRUCT(oa_url VARCHAR)',
             primary_topic: 'STRUCT(display_name VARCHAR, field STRUCT(display_name VARCHAR), subfield STRUCT(display_name VARCHAR))',
             abstract_inverted_index: 'JSON',
             authorships: 'STRUCT(author STRUCT(id VARCHAR))[]'
           }})
    ),
    exploded AS (
      SELECT w.id,
             w.title,
             w.doi,
             w.publication_year,
             w.cited_by_count,
             w.primary_location,
             w.open_access,
             w.primary_topic,
             w.abstract_inverted_index,
             a.author.id AS author_id
      FROM raw w, UNNEST(w.authorships) AS t(a)
    ),
    matched AS (
      SELECT exploded.*
      FROM exploded
      INNER JOIN target_authors t ON exploded.author_id = t.id
    ),
    grouped AS (
      SELECT id,
             ANY_VALUE(title) AS title,
             ANY_VALUE(doi) AS doi,
             ANY_VALUE(publication_year) AS publication_year,
             ANY_VALUE(cited_by_count) AS cited_by_count,
             ANY_VALUE(primary_location) AS primary_location,
             ANY_VALUE(open_access) AS open_access,
             ANY_VALUE(primary_topic) AS primary_topic,
             ANY_VALUE(abstract_inverted_index) AS abstract_inverted_index,
             list(DISTINCT author_id) AS matched_authors
      FROM matched
      GROUP BY id
    )
    SELECT
      id,
      title,
      doi,
      publication_year,
      cited_by_count,
      COALESCE(primary_location.source.display_name, ''),
      COALESCE(open_access.oa_url, ''),
      COALESCE(primary_location.landing_page_url, ''),
      COALESCE(primary_topic.field.display_name, ''),
      COALESCE(primary_topic.subfield.display_name, ''),
      COALESCE(primary_topic.display_name, ''),
      abstract_inverted_index::VARCHAR,
      matched_authors::VARCHAR
    FROM grouped
    """
    before = con.execute("SELECT COUNT(*) FROM snapshot_works_raw").fetchone()[0]
    con.execute(q)
    after = con.execute("SELECT COUNT(*) FROM snapshot_works_raw").fetchone()[0]
    return after - before


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, help="process at most N files")
    ap.add_argument("--partitions-from", default=None)
    args = ap.parse_args()

    con = duckdb.connect(str(DUCK_DB))
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-east-1';")
    con.execute("SET threads TO 4;")  # S3-bound; don't over-thread CPU
    ensure_schema(con)

    target_ids = load_target_author_ids(str(PAPERS_DB))
    print(f"target author ids: {len(target_ids):,}", flush=True)
    load_target_ids_to_duck(con, target_ids)

    partitions = list_partitions()
    if args.partitions_from:
        partitions = [p for p in partitions
                      if p.split("=", 1)[1].rstrip("/") >= args.partitions_from]
    print(f"works partitions: {len(partitions)}", flush=True)

    done_keys = {r[0] for r in con.execute(
        "SELECT s3_key FROM snapshot_works_progress").fetchall()}
    print(f"already processed: {len(done_keys)}", flush=True)

    processed = 0
    t0 = time.time()
    for i, p in enumerate(partitions, 1):
        files = list_files_in_partition(p)
        for key, size_b in files:
            if key in done_keys:
                continue
            t_file = time.time()
            try:
                added = filter_one_file(con, key)
            except Exception as e:
                print(f"  ! {key}: {type(e).__name__}: {str(e)[:160]}", flush=True)
                continue
            con.execute(
                "INSERT OR REPLACE INTO snapshot_works_progress VALUES (?, NOW(), ?)",
                (key, added))
            processed += 1
            el = time.time() - t_file
            total = con.execute(
                "SELECT COUNT(*) FROM snapshot_works_raw").fetchone()[0]
            elapsed = time.time() - t0
            rate = processed / elapsed if elapsed else 0
            print(f"  [{i}/{len(partitions)}] {key} "
                  f"({size_b/1e6:.0f}MB, {el:.1f}s, +{added}, total={total:,}, "
                  f"{rate:.1f} files/s)", flush=True)
            if args.limit and processed >= args.limit:
                break
        if args.limit and processed >= args.limit:
            break

    print(f"done. {time.time()-t0:.0f}s elapsed, {processed} files processed",
          flush=True)


if __name__ == "__main__":
    main()
