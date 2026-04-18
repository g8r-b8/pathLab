#!/usr/bin/env python3
"""Alternative graph model: each paper is a node. Faculty + schools are also
nodes (different colors). Fields are encoded as paper node colors, not nodes.

Outputs to openalex/graph_data/:
  papers.json           — paper nodes (top-N per faculty, min cites)
  faculty.json          — faculty nodes (already present; overwritten)
  schools.json          — school nodes (already present; overwritten)
  fields_meta.json      — field name → color mapping
  paper_faculty.json    — paper ↔ faculty (authorship)
  faculty_school.json   — faculty ↔ school (affiliation)

Run: uv run python3 openalex/graph_builder_papers.py
"""
import json, sqlite3
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
OUT  = HERE / "graph_data"
DB   = HERE.parent / "quant_programs.db"

MIN_CITES_PAPER   = 10
TOP_PAPERS_PER_FACULTY = 25

# Categorical palette big enough for ~25 fields. Curated Tableau + d3 hybrids,
# tuned for a dark background (bright enough to read against #0b0f1a).
PALETTE = [
    "#4fb3ff", "#ffa24a", "#6ec36a", "#e26868",
    "#b07cff", "#bb8566", "#f08bd2", "#9aa2b1",
    "#d4c84a", "#4ecfd4", "#ff5f98", "#78c08a",
    "#c98fff", "#ffcf66", "#71b8c4", "#ff8a6a",
    "#a6d66a", "#c486c4", "#6fa8dc", "#d4b06a",
    "#8fc9a1", "#d68d8d", "#9a9fb8", "#e2c985",
]


def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    OUT.mkdir(exist_ok=True)

    # -- fields color map (by paper count, descending) --
    field_counts = Counter()
    for r in conn.execute(
        "SELECT primary_field f, COUNT(*) n FROM papers "
        "WHERE primary_field != '' AND primary_field IS NOT NULL "
        "GROUP BY primary_field ORDER BY n DESC"):
        field_counts[r["f"]] = r["n"]
    fields_meta = {}
    for i, (f, n) in enumerate(field_counts.most_common()):
        fields_meta[f] = {
            "color": PALETTE[i % len(PALETTE)],
            "papers": n,
            "rank": i,
        }
    fields_meta["_unknown"] = {"color": "#555c6a", "papers": 0, "rank": -1}
    (OUT / "fields_meta.json").write_text(json.dumps(fields_meta, indent=2))

    # -- paper nodes: top-N per (school, faculty), min cite threshold --
    # Pull all candidates, then window by rank within (school, faculty).
    candidates = list(conn.execute("""
        SELECT id, school, faculty_name, title, primary_field, cited_by_count,
               publication_year, venue, oa_url, landing_page_url, doi,
               openalex_work_id
        FROM papers
        WHERE cited_by_count >= ?
    """, (MIN_CITES_PAPER,)))
    print(f"candidates ≥{MIN_CITES_PAPER} cites: {len(candidates)}")

    per_faculty = defaultdict(list)
    for r in candidates:
        per_faculty[(r["school"], r["faculty_name"])].append(r)

    papers = []
    for key, rows in per_faculty.items():
        rows.sort(key=lambda r: -(r["cited_by_count"] or 0))
        for r in rows[:TOP_PAPERS_PER_FACULTY]:
            field = r["primary_field"] or "_unknown"
            wid = r["openalex_work_id"] or r["id"]
            # Include school+faculty so co-authored papers across our DB
            # stay unique (one row per authorship, same as the SQLite table).
            papers.append({
                "id": f"paper::{r['school']}::{r['faculty_name']}::{wid}",
                "work_id": f"paper::{wid}",
                "type": "paper",
                "label": (r["title"] or "")[:120],
                "field": field,
                "color": fields_meta.get(field, fields_meta["_unknown"])["color"],
                "school": r["school"],
                "faculty": r["faculty_name"],
                "year": r["publication_year"],
                "cites": r["cited_by_count"],
                "venue": r["venue"],
                "doi": r["doi"],
                "oa_url": r["oa_url"],
                "landing_page_url": r["landing_page_url"],
            })
    (OUT / "papers.json").write_text(json.dumps(papers))  # compact — this is ~5MB+
    print(f"paper nodes: {len(papers)}")

    # -- faculty nodes (each colored by their dominant field) --
    fac_field_counts = defaultdict(Counter)
    fac_paper_counts = Counter()
    for p in papers:
        k = (p["school"], p["faculty"])
        fac_paper_counts[k] += 1
        fac_field_counts[k][p["field"]] += 1

    faculty = []
    for (school, name), n in fac_paper_counts.items():
        dom_field, dom_n = fac_field_counts[(school, name)].most_common(1)[0]
        faculty.append({
            "id": f"faculty::{school}::{name}",
            "type": "faculty",
            "label": name,
            "school": school,
            "papers": n,
            "dominant_field": dom_field,
            "color": fields_meta.get(dom_field, fields_meta["_unknown"])["color"],
        })
    (OUT / "faculty.json").write_text(json.dumps(faculty, indent=2))
    print(f"faculty nodes (with ≥1 visible paper): {len(faculty)}")

    # -- school nodes (colored by dominant field too) --
    school_field_counts = defaultdict(Counter)
    school_totals = Counter()
    for p in papers:
        school_totals[p["school"]] += 1
        school_field_counts[p["school"]][p["field"]] += 1

    schools = []
    for s, n in school_totals.items():
        dom_field, dom_n = school_field_counts[s].most_common(1)[0]
        schools.append({
            "id": f"school::{s}",
            "type": "school",
            "label": s,
            "papers": n,
            "dominant_field": dom_field,
            "color": fields_meta.get(dom_field, fields_meta["_unknown"])["color"],
        })
    (OUT / "schools.json").write_text(json.dumps(schools, indent=2))

    # -- edges: paper → faculty (1:1 now that paper id is scoped per authorship) --
    paper_faculty = [{
        "source": p["id"],
        "target": f"faculty::{p['school']}::{p['faculty']}",
        "weight": 1,
    } for p in papers]
    (OUT / "paper_faculty.json").write_text(json.dumps(paper_faculty))
    print(f"paper→faculty edges: {len(paper_faculty)}")

    # -- edges: faculty → school --
    faculty_school = [{
        "source": f["id"],
        "target": f"school::{f['school']}",
        "weight": f["papers"],
    } for f in faculty]
    (OUT / "faculty_school.json").write_text(json.dumps(faculty_school, indent=2))

    # -- summary --
    print()
    print(f"{'Field':30s}  {'Papers':>8s}  Color")
    for f, meta in sorted(fields_meta.items(), key=lambda x: -x[1]["papers"])[:15]:
        if f.startswith("_"): continue
        print(f"  {f:30s}  {meta['papers']:>7,}  {meta['color']}")


if __name__ == "__main__":
    main()
