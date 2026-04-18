#!/usr/bin/env python3
"""Imperial College London faculty — Mathematics and Finance (academic staff)"""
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

def scrape():
    url = ("https://www.imperial.ac.uk/mathematical-finance/people/academic-staff/")
    soup = BeautifulSoup(fetch(url), "lxml")
    out, seen = [], set()
    for a in soup.select('a[href^="https://profiles.imperial.ac.uk/"]'):
        href = a["href"].rstrip("/")
        if href == "https://profiles.imperial.ac.uk":
            continue
        p = a.select_one("p.story-title")
        if not p:
            continue
        strong = p.find("strong")
        if not strong:
            continue
        name = strong.get_text(" ", strip=True)
        # title is any text after the <br> inside p.story-title
        br = p.find("br")
        title = ""
        if br:
            tail_parts = []
            for sib in br.next_siblings:
                if getattr(sib, "name", None) == "br": break
                tail_parts.append(sib.get_text(" ", strip=True) if hasattr(sib, "get_text") else str(sib).strip())
            title = " ".join(t for t in tail_parts if t).strip()
        if not name or name in seen or len(name.split()) < 2:
            continue
        seen.add(name)
        out.append({"name": name, "title": title,
                    "profile_url": href,
                    "program": "Mathematics and Finance"})
    print(f"  Imperial MathFin: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Imperial College London'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Imperial College London", r["program"], r["name"],
             r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape()
    save(results)
    write_db(results)
    print("done.")
