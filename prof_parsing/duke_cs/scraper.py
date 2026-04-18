#!/usr/bin/env python3
"""Duke Statistical Science faculty (primary + secondary)"""
import json, sqlite3
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
BASE  = "https://stat.duke.edu"
URLS  = [
    "https://stat.duke.edu/people/appointed-faculty/primary-faculty",
    "https://stat.duke.edu/people/appointed-faculty/secondary-faculty",
]
SOURCE = URLS[0]

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

def scrape_stats():
    out, seen = [], set()
    for url in URLS:
        html = fetch(url)
        soup = BeautifulSoup(html, "lxml")
        cards = soup.select(".member-card")
        for card in cards:
            a = card.find("a")
            heading = card.find(attrs={"role": "heading"}) or card.find(["h3","h4","h5"])
            name = heading.get_text(strip=True) if heading else (a.get_text(strip=True) if a else "")
            if not name or len(name.split()) < 2 or name in seen:
                continue
            seen.add(name)
            href = a["href"] if (a and a.has_attr("href")) else ""
            # title rarely in card; try nearby views-field
            title = ""
            parent = card.parent
            if parent:
                t_el = parent.select_one(".views-field-field-title, .views-field-field-position, .views-field-nothing")
                if t_el and t_el.get_text(strip=True) != name:
                    title = t_el.get_text(" ", strip=True)[:200]
            out.append({"name": name, "title": title,
                        "profile_url": urljoin(BASE, href) if href else "",
                        "program": "Statistics"})
    print(f"  Statistics: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Duke' AND program='Statistics'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Duke", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), SOURCE)
        )
    conn.commit(); conn.close()
    print("  -> DB updated")

if __name__ == "__main__":
    results = scrape_stats()
    save(results)
    write_db(results)
    print("done.")
