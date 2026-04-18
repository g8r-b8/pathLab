#!/usr/bin/env python3
"""Cornell faculty — CS + ORIE/CFEM (MFE)"""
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

def scrape_cs():
    base = "https://www.cs.cornell.edu/people/faculty"
    out, seen = [], set()
    page = 0
    while True:
        url = base if page == 0 else f"{base}?page={page}"
        soup = BeautifulSoup(fetch(url), "lxml")
        cards = soup.select("div.directory-card")
        if not cards:
            break
        for card in cards:
            name_el = card.select_one(".name")
            if not name_el: continue
            name = name_el.get_text(strip=True)
            if not name or name in seen or len(name.split()) < 2: continue
            seen.add(name)
            title_el = card.select_one(".position-titles")
            title = title_el.get_text(" ", strip=True) if title_el else ""
            a = card.find("a", href=True)
            out.append({"name": name, "title": title,
                        "profile_url": urljoin(url, a["href"]) if a else "",
                        "program": "CS"})
        # stop if no next page link
        if not soup.select_one(f'a[href*="page={page+1}"]'):
            break
        page += 1
    print(f"  CS: {len(out)} (pages 0..{page})")
    return out

def scrape_mfe():
    url  = "https://www.orie.cornell.edu/orie/cfem"
    soup = BeautifulSoup(fetch(url), "lxml")
    out, seen = [], set()
    for card in soup.select(".ce-block__people-list-item"):
        name_el = card.select_one(".ce-block__people-list-person-name")
        if not name_el: continue
        name = name_el.get_text(strip=True)
        if not name or name in seen or len(name.split()) < 2: continue
        seen.add(name)
        title_el = card.select_one(".ce-block__people-list-person-title")
        title = title_el.get_text(" ", strip=True) if title_el else ""
        a = card.find("a", href=True)
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(url, a["href"]) if a else "",
                    "program": "MFE (CFEM)"})
    print(f"  CFEM MFE: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Cornell'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Cornell", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_cs() + scrape_mfe()
    save(results)
    write_db(results)
    print("done.")
