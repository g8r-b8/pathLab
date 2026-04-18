#!/usr/bin/env python3
"""Ecole Polytechnique / Sorbonne — Master Probabilités et Finance (El Karoui).
Source: LPSM mathfi team page (program is jointly run with LPSM)."""
import json, sqlite3, re
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "Ecole Polytechnique / Sorbonne"
PROGRAM = "Probabilités et Finance (El Karoui)"
SOURCE  = "https://www.lpsm.paris/equipes/mathfi/membres"

# Only permanent academic staff — skip doctorants / stagiaires.
PROF_ROLES = ("professeur", "maître.sse de conférences",
              "maitresse de conférences", "directeur", "enseignant-chercheur",
              "chargé de recherche", "directeur de recherche")

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

def normalize_name(raw):
    # Table order is "Lastname Firstname" — normalize to "Firstname Lastname".
    parts = raw.split()
    if len(parts) < 2:
        return raw
    # heuristic: uppercase all-caps token = last name
    last = [p for p in parts if p.isupper()]
    if last:
        first = " ".join(p for p in parts if not p.isupper())
        return f"{first} {' '.join(last)}".strip()
    # otherwise assume "LAST First" style where LAST is the first token
    return f"{' '.join(parts[1:])} {parts[0]}".strip()

def scrape():
    html = fetch(SOURCE)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    tables = soup.find_all("table")
    for t in tables:
        rows = t.find_all("tr")
        if not rows:
            continue
        header = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["th","td"])]
        if not any("fonction" in h for h in header):
            continue
        name_i = next((i for i,h in enumerate(header) if "nom" in h), 0)
        role_i = next((i for i,h in enumerate(header) if "fonction" in h), 2)
        for row in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in row.find_all(["td","th"])]
            if len(cells) <= max(name_i, role_i):
                continue
            role = cells[role_i].lower()
            if not any(p in role for p in PROF_ROLES):
                continue
            raw_name = cells[name_i]
            name = normalize_name(raw_name)
            if not name or name in seen:
                continue
            seen.add(name)
            a = row.find("a", href=True)
            href = urljoin(SOURCE, a["href"]) if a else ""
            out.append({"name": name, "title": cells[role_i],
                        "profile_url": href, "program": PROGRAM})
    print(f"  {SCHOOL}: {len(out)} faculty")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school=?", (SCHOOL,))
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            (SCHOOL, r["program"], r["name"], r.get("title",""), r.get("profile_url",""), SOURCE)
        )
    conn.commit(); conn.close()
    print("  -> DB updated")

if __name__ == "__main__":
    records = scrape()
    save(records)
    write_db(records)
    print("done.")
