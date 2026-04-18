#!/usr/bin/env python3
"""Yale Statistics faculty"""
import json, sqlite3
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
URL   = "https://statistics.yale.edu/people/faculty"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

def scrape_stats():
    base = "https://statistics.yale.edu"
    html = fetch(URL)
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select("li.directory-listing-card")
    out, seen = [], set()
    for card in cards:
        heading = card.select_one(".directory-listing-card__heading, h2, h3, h4")
        if not heading:
            a = card.find("a")
            name = a.get_text(strip=True) if a else ""
        else:
            a = heading.find("a") or card.find("a")
            name = heading.get_text(strip=True)
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        sub = card.select_one(".directory-listing-card__subheading")
        title = sub.get_text(" ", strip=True) if sub else ""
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
    conn.execute("DELETE FROM faculty WHERE school='Yale' AND program='Statistics'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Yale", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), URL)
        )
    conn.commit(); conn.close()
    print("  -> DB updated")

if __name__ == "__main__":
    results = scrape_stats()
    save(results)
    write_db(results)
    print("done.")
