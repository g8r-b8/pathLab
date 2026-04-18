#!/usr/bin/env python3
"""Match our 3,556 faculty (name + school) against the 3.1M authors in
authors_at_our_schools (snapshot), populate faculty_openalex with any
newly-discovered author_ids.

Matching strategy per faculty:
  1. Constrain to authors whose institutions list contains the faculty's
     school OpenAlex institution id.
  2. Prefer exact normalized-name match.
  3. Tiebreak by highest works_count.

Writes matches (including ones already present via API) to faculty_openalex
with status='ok_snapshot' when newly found, leaves 'ok' rows untouched.
"""
import re, sqlite3, unicodedata
from collections import defaultdict
from pathlib import Path
import duckdb

HERE = Path(__file__).parent
DUCK_DB   = HERE / "snapshot_authors.duckdb"
PAPERS_DB = HERE.parent / "quant_programs.db"

SCHOOL_TO_INST = {
    "Baruch": "I141810926", "Berkeley": "I95457486",
    "Boston University": "I111088046", "Brown": "I27804330", "CMU": "I74973139",
    "Cambridge": "I241749", "Columbia": "I78577930", "Cornell": "I205783295",
    "Duke": "I170897317", "ETH Zurich": "I35440088",
    "Ecole Polytechnique / Sorbonne": "I39804081",
    "Georgia Tech": "I130701444", "Harvard": "I136199984",
    "Imperial College London": "I47508984", "LSE": "I909854389",
    "MIT": "I63966007", "NYU Courant": "I57206974", "NYU Tandon": "I57206974",
    "Northwestern": "I111979921", "Oxford": "I40120149", "Penn": "I79576946",
    "Princeton": "I20089843", "Rutgers": "I102322142", "Stanford": "I97018004",
    "Stony Brook": "I59553526", "Toronto": "I185261750",
    "UC Irvine": "I204250578", "UC Santa Barbara": "I154570441",
    "UCLA": "I161318765", "UCSD": "I36258959", "UChicago": "I40347166",
    "UNC Charlotte": "I102149020", "UT Austin": "I86519309",
    "University of Washington": "I201448701", "Yale": "I32971472",
}


def normalize(name):
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^\w\s]", "", s).lower().strip()
    s = re.sub(r"\s+", " ", s)
    return s


def main():
    duck = duckdb.connect(str(DUCK_DB), read_only=True)
    sqlite_conn = sqlite3.connect(PAPERS_DB)
    sqlite_conn.row_factory = sqlite3.Row

    # Load current faculty_openalex state
    already_ok = {(r["school"], r["faculty_name"])
                  for r in sqlite_conn.execute(
        "SELECT school, faculty_name FROM faculty_openalex WHERE status='ok'")}
    print(f"already matched via API: {len(already_ok)}")

    # Load all faculty
    faculty_rows = list(sqlite_conn.execute(
        "SELECT DISTINCT school, name FROM faculty"))
    print(f"total faculty: {len(faculty_rows)}")

    # Group by institution for efficient per-school scanning.
    by_school = defaultdict(list)
    for fr in faculty_rows:
        by_school[fr["school"]].append(fr["name"])

    new_matches = 0
    no_match    = 0

    for school, names in by_school.items():
        inst_id = SCHOOL_TO_INST.get(school)
        if not inst_id:
            continue

        # Pull all authors at this school, normalized for matching.
        # The institutions column is a string like "['https://openalex.org/I...']"
        inst_url = f"https://openalex.org/{inst_id}"
        rows = duck.execute(
            "SELECT id, display_name, display_name_alternatives, works_count "
            "FROM authors_at_our_schools "
            "WHERE institutions LIKE ?", (f"%{inst_url}%",)).fetchall()
        if not rows:
            continue

        # Build normalized-name → list of (author_id, works_count)
        idx = defaultdict(list)
        for aid, dn, alts, wc in rows:
            idx[normalize(dn)].append((aid, wc or 0))
            if alts:
                # alts is stringified list; split on quotes
                for m in re.finditer(r"'([^']+)'", alts or ""):
                    idx[normalize(m.group(1))].append((aid, wc or 0))

        for name in names:
            if (school, name) in already_ok:
                continue
            key = normalize(name)
            if key in idx:
                # best by works_count
                aid, wc = max(idx[key], key=lambda t: t[1])
                aid_short = aid.rsplit("/", 1)[-1]
                sqlite_conn.execute(
                    "INSERT OR REPLACE INTO faculty_openalex "
                    "(faculty_name, school, openalex_author_id, status, last_tried) "
                    "VALUES (?,?,?,?,datetime('now'))",
                    (name, school, aid_short, "ok_snapshot"))
                new_matches += 1
            else:
                no_match += 1

        sqlite_conn.commit()
        print(f"  {school:35s} authors={len(rows):,} +new={new_matches}")

    print(f"\ntotal new matches: {new_matches}, still unmatched: {no_match}")


if __name__ == "__main__":
    main()
