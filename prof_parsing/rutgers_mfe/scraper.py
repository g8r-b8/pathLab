#!/usr/bin/env python3
"""Rutgers — MQF faculty. No dedicated MQF faculty page exists in 2026, so we
harvest Rutgers Business School 'Finance & Economics' area entries across the
A-Z alphabetical directory."""
import json, sqlite3, string, time
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "Rutgers"
PROGRAM = "MQF (Finance & Economics faculty)"
BASE    = "https://www.business.rutgers.edu"

AREA_FILTER = "finance & economics"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=25)
    r.raise_for_status()
    return r.text

def parse_letter(letter):
    url = f"{BASE}/faculty-research/faculty-profiles/{letter}"
    soup = BeautifulSoup(fetch(url), "lxml")
    rows = []
    for c in soup.select(".node--type-faculty"):
        text_parts = [p.strip() for p in c.get_text("|", strip=True).split("|") if p.strip()]
        if len(text_parts) < 2:
            continue
        name = text_parts[0]
        title = text_parts[1] if len(text_parts) > 1 else ""
        area  = text_parts[2] if len(text_parts) > 2 else ""
        if AREA_FILTER not in area.lower():
            continue
        a = c.find("a", href=True)
        href = urljoin(BASE, a["href"]) if a else ""
        rows.append({"name": name, "title": title,
                     "profile_url": href, "program": PROGRAM})
    return rows

def scrape():
    out, seen = [], set()
    for letter in string.ascii_lowercase:
        try:
            recs = parse_letter(letter)
        except Exception as e:
            print(f"  letter {letter}: err {type(e).__name__}")
            continue
        for r in recs:
            if r["name"] in seen:
                continue
            seen.add(r["name"]); out.append(r)
        time.sleep(0.25)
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
            (SCHOOL, r["program"], r["name"], r.get("title",""), r.get("profile_url",""),
             f"{BASE}/faculty-research/faculty-profiles/all")
        )
    conn.commit(); conn.close()
    print("  -> DB updated")

if __name__ == "__main__":
    records = scrape()
    save(records)
    write_db(records)
    print("done.")
