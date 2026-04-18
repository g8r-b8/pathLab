#!/usr/bin/env python3
"""LSE Financial Mathematics — Dept of Finance people page."""
import json, sqlite3
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "LSE"
PROGRAM = "Financial Mathematics"
SOURCE  = "https://www.lse.ac.uk/finance/people"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

def scrape():
    html = fetch(SOURCE)
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select(".accordion__imgTxt")
    if not cards:
        # counter-probe
        cls = Counter()
        for d in soup.find_all("div", class_=True):
            for c in d.get("class", []): cls[c] += 1
        print("  first selector empty; top classes:", cls.most_common(15))
        cards = soup.select("div[class*='accordion']")
    out, seen = [], set()
    for card in cards:
        # Name: usually inside a heading or strong link
        name_el = card.find(["h3", "h4", "h2", "strong"])
        if not name_el:
            a = card.find("a")
            name_el = a
        name = name_el.get_text(" ", strip=True) if name_el else ""
        name = name.strip()
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        # Title: first <p> or text after name
        title = ""
        for p in card.find_all(["p", "span", "div"]):
            t = p.get_text(" ", strip=True)
            if t and t != name and len(t) < 200:
                title = t; break
        a = card.find("a", href=True)
        profile_url = urljoin(SOURCE, a["href"]) if a else ""
        out.append({"name": name, "title": title,
                    "profile_url": profile_url, "program": PROGRAM})
    print(f"  {SCHOOL} {PROGRAM}: {len(out)} faculty")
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
    try:
        records = scrape()
    except Exception as e:
        print(f"  ERROR: {e}")
        records = []
    save(records)
    write_db(records)
    print("done.")
