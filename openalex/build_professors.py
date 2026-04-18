#!/usr/bin/env python3
"""Curate a list of 'desirable' professors with their research fingerprint.

Criteria (combined score):
  - OpenAlex display_name must roughly match faculty_name (weeds out bad
    snapshot matches like 'Thomas Connor → Christopher J L Murray').
  - Score = log(cited_by_count+1) * 2
           + log(machine_favorited_count+1) * 3    -- quant-relevance weight
           + log(works_count+1) * 0.5
  - Keep the top 150 by score.

For each professor we emit:
  name, school, program, cites, works, top_fields (top 3 by paper count),
  quant_papers (machine-favorited count), top_papers (top 5 by cites).
"""
import json, re, sqlite3, math, unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "graph_data" / "professors.json"
DB  = HERE.parent / "quant_programs.db"
FAV = HERE / "graph_data" / "machine_favorites.json"

TOP_N = 150
TOP_PAPERS_PER_PROF = 5
TOP_FIELDS_PER_PROF = 4


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[.,]", " ", s).lower()
    s = re.sub(r"\s+", " ", s).strip()
    return s


def name_overlap(a, b):
    """Return ratio of shared tokens (≥3 chars). 1.0 = strong match."""
    ta = {t for t in norm(a).split() if len(t) >= 3}
    tb = {t for t in norm(b).split() if len(t) >= 3}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(len(ta), len(tb))


def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    machine_favs = set(json.load(FAV.open()))

    # One row per faculty with OpenAlex stats
    fac_rows = list(conn.execute("""
        SELECT school, faculty_name, openalex_display_name,
               works_count, cited_by_count, openalex_author_id, status
        FROM faculty_openalex
        WHERE status IN ('ok', 'ok_snapshot')
    """))

    # Index faculty.program from faculty table (for program labeling)
    fac_prog = {}
    for r in conn.execute("SELECT DISTINCT school, name, program FROM faculty"):
        fac_prog[(r["school"], r["name"])] = r["program"]

    # Gather papers per (school, faculty_name)
    papers = {}
    for r in conn.execute("""
        SELECT school, faculty_name, openalex_work_id, title, primary_field,
               cited_by_count, publication_year, venue, doi, oa_url,
               landing_page_url
        FROM papers
    """):
        key = (r["school"], r["faculty_name"])
        papers.setdefault(key, []).append(dict(r))

    candidates = []
    for fr in fac_rows:
        name  = fr["faculty_name"]
        disp  = fr["openalex_display_name"] or ""
        overlap = name_overlap(name, disp) if disp else 0.0
        # Only keep rows with a real name match (overlap >= 0.5, or exact)
        if overlap < 0.5:
            continue

        school = fr["school"]
        prog   = fac_prog.get((school, name), "")
        cites  = fr["cited_by_count"] or 0
        works  = fr["works_count"] or 0

        ps = papers.get((school, name), [])

        # Count quant-favorited papers (by work_id match)
        quant_n = 0
        for p in ps:
            wid = f"paper::{p['openalex_work_id']}"
            if wid in machine_favs:
                quant_n += 1

        # Top fields by paper count
        field_counter = Counter()
        for p in ps:
            f = p.get("primary_field")
            if f:
                field_counter[f] += 1
        top_fields = [{"name": f, "papers": n}
                      for f, n in field_counter.most_common(TOP_FIELDS_PER_PROF)]

        # Top papers by citation count
        ps_sorted = sorted(ps, key=lambda p: -(p["cited_by_count"] or 0))
        top_papers = []
        seen_wid = set()
        for p in ps_sorted:
            wid = p["openalex_work_id"]
            if wid in seen_wid:
                continue
            seen_wid.add(wid)
            top_papers.append({
                "id":     f"paper::{school}::{name}::{wid}",
                "work_id": f"paper::{wid}",
                "title":  p["title"],
                "year":   p["publication_year"],
                "cites":  p["cited_by_count"],
                "venue":  p["venue"],
                "field":  p["primary_field"],
                "doi":    p["doi"],
                "oa_url": p["oa_url"],
                "landing_page_url": p["landing_page_url"],
                "machine_fav": f"paper::{wid}" in machine_favs,
            })
            if len(top_papers) >= TOP_PAPERS_PER_PROF:
                break

        # Gate: must have quant-adjacent signal. Either publishes
        # meaningfully in machine-favorited territory OR their dominant
        # field is finance-adjacent.
        FINANCE_ISH = {"Economics", "Economics, Econometrics and Finance",
                       "Business, Management and Accounting", "Business",
                       "Mathematics", "Decision Sciences"}
        dominant = top_fields[0]["name"] if top_fields else ""
        finance_gate = quant_n >= 3 or dominant in FINANCE_ISH
        if not finance_gate:
            continue

        score = (math.log(cites + 1) * 1.0
                 + math.log(quant_n + 1) * 4.0
                 + math.log(works + 1) * 0.4)

        candidates.append({
            "name": name,
            "display_name": disp,
            "school": school,
            "program": prog,
            "cites": cites,
            "works": works,
            "quant_papers": quant_n,
            "top_fields": top_fields,
            "top_papers": top_papers,
            "openalex_id": fr["openalex_author_id"],
            "score": round(score, 2),
        })

    candidates.sort(key=lambda c: -c["score"])
    top = candidates[:TOP_N]

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(top, indent=2))
    print(f"{len(candidates)} clean-matched professors · kept top {len(top)} by score")
    print(f"wrote {OUT}")
    print()
    print("Top 15 by score:")
    for c in top[:15]:
        prog = (c['program'] or '')[:25]
        fields = ', '.join(f["name"] for f in c["top_fields"][:3])
        print(f"  {c['name'][:25]:25s}  {c['school'][:14]:14s}  "
              f"cites={c['cites']:>6,}  quant={c['quant_papers']:>3}  "
              f"[{fields[:60]}]")


if __name__ == "__main__":
    main()
