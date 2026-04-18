#!/usr/bin/env python3
"""UC Santa Barbara — CS faculty."""
import json, sqlite3, re
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "UC Santa Barbara"
PROGRAM = "CS"
SOURCE  = "https://www.cs.ucsb.edu/people/faculty"
BASE    = "https://www.cs.ucsb.edu"

FAC_WORDS = ("professor", "lecturer", "instructor", "chair", "fellow",
             "distinguished", "emeritus", "researcher")

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=25)
    r.raise_for_status()
    return r.text

def scrape():
    soup = BeautifulSoup(fetch(SOURCE), "lxml")
    out, seen = [], set()
    for row in soup.select(".views-row"):
        a = row.find("a", href=lambda h: h and "/people/faculty/" in h)
        if not a:
            continue
        href = urljoin(BASE, a["href"])
        parts = [p.strip() for p in row.get_text("|", strip=True).split("|") if p.strip()]
        if not parts:
            continue
        name = parts[0]
        if not name or len(name.split()) < 2 or name in seen:
            continue
        # Title is the first later piece that matches faculty words.
        title = ""
        for p in parts[1:]:
            if any(w in p.lower() for w in FAC_WORDS):
                title = p
                break
        seen.add(name)
        out.append({"name": name, "title": title,
                    "profile_url": href, "program": PROGRAM})
    print(f"  {SCHOOL} {PROGRAM}: {len(out)} faculty")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school=? AND program=?", (SCHOOL, PROGRAM))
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
