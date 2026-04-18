#!/usr/bin/env python3
"""UChicago faculty — Financial Mathematics program"""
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

def scrape_finmath():
    url  = "https://finmath.uchicago.edu/about/faculty-and-lecturers/"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    # Page is a simple list of <a> links to faculty profiles
    KEEP_DOMAINS = ("finmath.uchicago", "stat.uchicago", "economics.uchicago",
                    "math.uchicago", "chicagobooth", "cs.uchicago")
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not any(d in href for d in KEEP_DOMAINS): continue
        name = a.get_text(strip=True)
        if not name or name in seen or len(name.split()) < 2: continue
        seen.add(name)
        out.append({"name": name, "title": "",
                    "profile_url": urljoin(url, href),
                    "program": "Financial Mathematics"})
    print(f"  FinMath: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school IN ('UChicago','University of Chicago')")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("UChicago", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_finmath()
    save(results)
    write_db(results)
    print("done.")
