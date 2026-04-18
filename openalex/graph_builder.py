#!/usr/bin/env python3
"""Generate all JSON datasets for the interactive force graph.

Outputs to openalex/graph_data/:
  schools.json         — node table for schools  (id, label, papers, cites)
  fields.json          — node table for fields   (id, label, papers, cites)
  programs.json        — node table for programs (id, label, faculty_count)
  faculty.json         — node table for faculty  (id, name, school, program, papers)

  school_field.json    — school ↔ field, weight = paper count
  school_program.json  — school ↔ program bucket, weight = faculty count
  program_field.json   — program bucket ↔ field, weight = paper count
  school_school.json   — school ↔ school, weight = cosine sim of field vectors
  faculty_field.json   — faculty ↔ top fields (max 3 per faculty)

Run: uv run python3 openalex/graph_builder.py
"""
import json, re, sqlite3
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
OUT  = HERE / "graph_data"
OUT.mkdir(exist_ok=True)
DB   = HERE.parent / "quant_programs.db"

MIN_FIELD_PAPERS = 20
TOP_FIELDS_PER_FACULTY = 3


def program_bucket(prog):
    """Collapse 30 verbose program labels into ~5 canonical buckets."""
    p = (prog or "").lower()
    if "stat" in p:
        return "Statistics"
    if any(k in p for k in ("mfe", "mfin", "cfrm", "mqf", "mafn", "mmf", "qcf",
                            "quant", "financial math", "math finance",
                            "mathematical finance", "probabilit")):
        return "MFE / MFin"
    if "wharton" in p or "finance" in p and "cs" not in p:
        return "Finance (Business)"
    if "cs" in p or "computer science" in p:
        return "Computer Science"
    if "math" in p:
        return "Math (other)"
    return "Other"


def main():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    # ---------- schools ----------
    school_papers = defaultdict(int)
    school_cites  = defaultdict(int)
    for r in conn.execute(
        "SELECT school, COUNT(*) n, SUM(cited_by_count) c FROM papers GROUP BY school"):
        school_papers[r["school"]] = r["n"]
        school_cites[r["school"]]  = r["c"] or 0

    schools = [
        {"id": f"school::{s}", "type": "school", "label": s,
         "papers": school_papers[s], "cites": school_cites[s]}
        for s in sorted(school_papers)
    ]

    # ---------- fields ----------
    field_papers = defaultdict(int)
    field_cites  = defaultdict(int)
    for r in conn.execute(
        "SELECT primary_field f, COUNT(*) n, SUM(cited_by_count) c "
        "FROM papers WHERE primary_field != '' AND primary_field IS NOT NULL "
        "GROUP BY primary_field"):
        field_papers[r["f"]] = r["n"]
        field_cites[r["f"]]  = r["c"] or 0
    keep_fields = {f for f, n in field_papers.items() if n >= MIN_FIELD_PAPERS}

    fields = [
        {"id": f"field::{f}", "type": "field", "label": f,
         "papers": field_papers[f], "cites": field_cites[f]}
        for f in sorted(keep_fields)
    ]

    # ---------- programs ----------
    # Bucket the 30 raw program labels into canonical categories first.
    faculty_rows = list(conn.execute(
        "SELECT DISTINCT school, program, name FROM faculty"))
    faculty_program = {}
    program_faculty = defaultdict(int)
    for fr in faculty_rows:
        b = program_bucket(fr["program"])
        faculty_program[(fr["school"], fr["name"])] = b
        program_faculty[b] += 1

    programs = [
        {"id": f"program::{p}", "type": "program", "label": p,
         "faculty_count": n}
        for p, n in sorted(program_faculty.items())
    ]

    # ---------- faculty nodes ----------
    fac_papers = defaultdict(int)
    for r in conn.execute(
        "SELECT school, faculty_name, COUNT(*) n FROM papers "
        "GROUP BY school, faculty_name"):
        fac_papers[(r["school"], r["faculty_name"])] = r["n"]

    faculty = []
    for (school, name), n_papers in fac_papers.items():
        prog = faculty_program.get((school, name), "Other")
        faculty.append({
            "id": f"faculty::{school}::{name}",
            "type": "faculty",
            "label": name,
            "school": school,
            "program": prog,
            "papers": n_papers,
        })

    # ---------- school ↔ field ----------
    edges_sf = []
    for r in conn.execute(
        "SELECT school, primary_field f, COUNT(*) n, SUM(cited_by_count) c "
        "FROM papers WHERE primary_field != '' AND primary_field IS NOT NULL "
        "GROUP BY school, primary_field HAVING n > 1"):
        if r["f"] not in keep_fields:
            continue
        edges_sf.append({
            "source": f"school::{r['school']}",
            "target": f"field::{r['f']}",
            "weight": r["n"],
            "cites":  r["c"] or 0,
        })

    # ---------- school ↔ program ----------
    edges_sp = []
    school_prog_counts = Counter()
    for (school, name), prog in faculty_program.items():
        school_prog_counts[(school, prog)] += 1
    for (school, prog), n in school_prog_counts.items():
        edges_sp.append({
            "source": f"school::{school}",
            "target": f"program::{prog}",
            "weight": n,
        })

    # ---------- program ↔ field ----------
    # Attribute each paper to its faculty's program bucket.
    pf = defaultdict(int)
    pf_cites = defaultdict(int)
    for r in conn.execute(
        "SELECT school, faculty_name, primary_field f, cited_by_count c "
        "FROM papers WHERE primary_field != '' AND primary_field IS NOT NULL"):
        prog = faculty_program.get((r["school"], r["faculty_name"]))
        if not prog or r["f"] not in keep_fields:
            continue
        pf[(prog, r["f"])] += 1
        pf_cites[(prog, r["f"])] += r["c"] or 0
    edges_pf = [
        {"source": f"program::{p}", "target": f"field::{f}",
         "weight": n, "cites": pf_cites[(p, f)]}
        for (p, f), n in pf.items() if n > 3
    ]

    # ---------- school ↔ school (cosine similarity of field vectors) ----------
    import math
    school_vec = defaultdict(Counter)
    for r in conn.execute(
        "SELECT school, primary_field f, COUNT(*) n FROM papers "
        "WHERE primary_field != '' AND primary_field IS NOT NULL "
        "GROUP BY school, primary_field"):
        if r["f"] in keep_fields:
            school_vec[r["school"]][r["f"]] = r["n"]

    def cos(a, b):
        common = set(a) & set(b)
        if not common: return 0.0
        dot = sum(a[k] * b[k] for k in common)
        na = math.sqrt(sum(v*v for v in a.values()))
        nb = math.sqrt(sum(v*v for v in b.values()))
        return dot / (na * nb) if na and nb else 0.0

    schools_list = sorted(school_vec)
    edges_ss = []
    for i, s1 in enumerate(schools_list):
        for s2 in schools_list[i+1:]:
            sim = cos(school_vec[s1], school_vec[s2])
            if sim >= 0.5:
                edges_ss.append({
                    "source": f"school::{s1}",
                    "target": f"school::{s2}",
                    "weight": round(sim, 3),
                })

    # ---------- faculty ↔ top fields ----------
    fac_field_counts = defaultdict(Counter)
    for r in conn.execute(
        "SELECT school, faculty_name, primary_field f, COUNT(*) n "
        "FROM papers WHERE primary_field != '' AND primary_field IS NOT NULL "
        "GROUP BY school, faculty_name, primary_field"):
        if r["f"] in keep_fields:
            fac_field_counts[(r["school"], r["faculty_name"])][r["f"]] = r["n"]

    edges_ff = []
    for (school, name), fields_counter in fac_field_counts.items():
        for field, n in fields_counter.most_common(TOP_FIELDS_PER_FACULTY):
            edges_ff.append({
                "source": f"faculty::{school}::{name}",
                "target": f"field::{field}",
                "weight": n,
            })

    # ---------- write ----------
    datasets = {
        "schools.json":        schools,
        "fields.json":         fields,
        "programs.json":       programs,
        "faculty.json":        faculty,
        "school_field.json":   edges_sf,
        "school_program.json": edges_sp,
        "program_field.json":  edges_pf,
        "school_school.json":  edges_ss,
        "faculty_field.json":  edges_ff,
    }

    for name, data in datasets.items():
        (OUT / name).write_text(json.dumps(data, indent=2))
        print(f"  wrote {OUT / name}: {len(data):,} rows")

    # summary
    print()
    print("Top edges by weight:")
    for name, edges in [("school ↔ field", edges_sf),
                        ("program ↔ field", edges_pf),
                        ("school ↔ school (cos sim)", edges_ss)]:
        print(f"\n  {name}:")
        for e in sorted(edges, key=lambda x: -x["weight"])[:5]:
            print(f"    {e['source']:45s} → {e['target']:30s} w={e['weight']}")


if __name__ == "__main__":
    main()
