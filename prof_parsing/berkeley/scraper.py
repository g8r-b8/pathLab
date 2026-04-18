#!/usr/bin/env python3
"""Berkeley faculty — EECS CS + Haas MFE"""
import json, sqlite3
from pathlib import Path
from urllib.parse import urljoin
from collections import Counter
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

# ── EECS CS ──────────────────────────────────────────────────────────────────
def scrape_eecs():
    url  = "https://www2.eecs.berkeley.edu/Faculty/Lists/CS/faculty.html"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    # Links are: <a href="/Faculty/Homepages/abbeel.html">Pieter Abbeel</a>
    for a in soup.find_all("a", href=lambda h: h and "/Faculty/Homepages/" in str(h)):
        name = a.get_text(strip=True)
        if not name or name in seen or len(name.split()) < 2: continue
        if any(c.isdigit() for c in name): continue
        seen.add(name)
        out.append({"name": name, "title": "",
                    "profile_url": urljoin(url, a["href"]), "program": "CS"})
    print(f"  EECS CS: {len(out)}")
    return out

# ── Haas MFE ─────────────────────────────────────────────────────────────────
def scrape_mfe():
    url  = "https://mfe.haas.berkeley.edu/academics/faculty-profiles"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    # Detect repeating class
    cls = Counter(c for t in soup.find_all(True) for c in (t.get("class") or []))
    # Find cards by most-repeated class that contains a name-like heading
    for card in soup.select("div[class*='person'], div[class*='faculty'], "
                            "div[class*='profile'], article"):
        heading = card.find(["h2","h3","h4","h5"])
        if not heading: continue
        name = heading.get_text(strip=True)
        if not name or name in seen or len(name.split()) < 2: continue
        seen.add(name)
        title = ""
        for p in card.find_all("p"):
            t = p.get_text(strip=True)
            if t and t != name: title = t; break
        a = card.find("a", href=True)
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(url, a["href"]) if a else "",
                    "program": "MFE"})
    print(f"  Haas MFE: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Berkeley'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Berkeley", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_eecs() + scrape_mfe()
    save(results)
    write_db(results)
    print("done.")
