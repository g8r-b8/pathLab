#!/usr/bin/env python3
"""Penn faculty: CIS (CS) + Wharton Finance"""
import json, sqlite3
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}

CIS_URL     = "https://www.cis.upenn.edu/people/faculty/"   # redirects to /faculty/
WHARTON_URL = "https://fnce.wharton.upenn.edu/faculty/"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20, allow_redirects=True)
    r.raise_for_status()
    return r.text, r.url

def scrape_cis():
    html, final = fetch(CIS_URL)
    base = "https://www.cis.upenn.edu"
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select("div.card.offset-image")
    out, seen = [], set()
    for card in cards:
        h = card.select_one("h3.card-headline, .card-headline, h3, h4")
        if not h: continue
        name = h.get_text(strip=True)
        if not name or len(name.split()) < 2 or name in seen: continue
        seen.add(name)
        # cards don't expose an href on this page
        out.append({"name": name, "title": "",
                    "profile_url": "",
                    "program": "CS"})
    print(f"  CS: {len(out)}")
    return out

def scrape_wharton():
    html, final = fetch(WHARTON_URL)
    base = "https://fnce.wharton.upenn.edu"
    soup = BeautifulSoup(html, "lxml")
    toggles = soup.select("div.vc_toggle")
    out, seen = [], set()
    for t in toggles:
        title_el = t.select_one(".vc_toggle_title")
        group = title_el.get_text(strip=True) if title_el else ""
        if group.lower().startswith("emeritus"):
            continue  # skip emeritus to match "standing / active" focus
        links = t.select(".vc_toggle_content a")
        for a in links:
            name = a.get_text(strip=True)
            if not name or len(name.split()) < 2 or name in seen: continue
            seen.add(name)
            href = a.get("href","")
            out.append({"name": name, "title": group,
                        "profile_url": urljoin(base, href) if href else "",
                        "program": "Finance (Wharton)"})
    print(f"  Finance (Wharton): {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Penn'")
    for r in records:
        src = CIS_URL if r["program"] == "CS" else WHARTON_URL
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Penn", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), src)
        )
    conn.commit(); conn.close()
    print("  -> DB updated")

if __name__ == "__main__":
    results = scrape_cis() + scrape_wharton()
    save(results)
    write_db(results)
    print("done.")
