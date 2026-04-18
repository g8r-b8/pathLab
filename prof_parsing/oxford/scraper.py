#!/usr/bin/env python3
"""Oxford faculty — Mathematical and Computational Finance"""
import json, sqlite3
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

def scrape_mcf():
    url  = "https://www.maths.ox.ac.uk/groups/mathematical-finance/faculty"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    # Each row has a td.views-field-field-display-name with name text
    # Keep only Academic Faculty and Postdoctoral (not Postgraduate students)
    in_faculty_section = False
    for td in soup.find_all(class_="views-field-field-display-name"):
        raw = td.get_text(strip=True)
        # Skip student entries (no Prof./Dr prefix)
        if not (raw.startswith("Prof.") or raw.startswith("Dr ")):
            continue
        name = raw.replace("Prof. ", "").replace("Dr ", "").strip()
        if not name or name in seen or len(name.split()) < 2: continue
        seen.add(name)
        row = td.parent
        a = row.find("a", href=lambda h: h and "/people/" in str(h)) if row else None
        out.append({"name": name, "title": raw.split()[0],
                    "profile_url": urljoin(url, a["href"]) if a else "",
                    "program": "Mathematical and Computational Finance"})
    print(f"  Oxford MCF: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Oxford'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Oxford", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_mcf()
    save(results)
    write_db(results)
    print("done.")
