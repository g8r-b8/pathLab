#!/usr/bin/env python3
"""Stanford Statistics faculty"""
import json, sqlite3
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
URL   = "https://statistics.stanford.edu/people/faculty"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

def scrape_stats():
    base = "https://statistics.stanford.edu"
    html = fetch(URL)
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select("div.hb-card")
    out, seen = [], set()
    for card in cards:
        title_el = card.select_one("div.hb-card__title")
        if not title_el:
            continue
        a = title_el.find("a")
        name = (a.get_text(strip=True) if a else title_el.get_text(strip=True))
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        pos = card.select_one("div.hb-card__author")
        title = pos.get_text(" ", strip=True) if pos else ""
        href = a["href"] if (a and a.has_attr("href")) else ""
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(base, href) if href else "",
                    "program": "Statistics"})
    print(f"  Statistics: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Stanford' AND program='Statistics'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Stanford", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), URL)
        )
    conn.commit(); conn.close()
    print("  -> DB updated")

if __name__ == "__main__":
    results = scrape_stats()
    save(results)
    write_db(results)
    print("done.")
