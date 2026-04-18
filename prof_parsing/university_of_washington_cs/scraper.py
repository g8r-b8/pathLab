#!/usr/bin/env python3
"""University of Washington — Paul G. Allen School of CS faculty."""
import json, sqlite3, re
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "University of Washington"
PROGRAM = "CS (Allen School)"
SOURCE  = "https://www.cs.washington.edu/people/faculty-members/"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=25)
    r.raise_for_status()
    return r.text

def scrape():
    soup = BeautifulSoup(fetch(SOURCE), "lxml")
    out, seen = [], set()
    for card in soup.select(".type-faculty"):
        # Card contents are three elementor heading/text blocks in order:
        # name, title, research areas. Pull top-level divs' outer text.
        blocks = []
        for w in card.select(".elementor-widget-container"):
            txt = w.get_text(" ", strip=True)
            if txt and (not blocks or blocks[-1] != txt):
                blocks.append(txt)
        if len(blocks) < 2:
            continue
        name, title = blocks[0], blocks[1]
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        a = card.find("a", href=True)
        href = urljoin(SOURCE, a["href"]) if a else ""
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
