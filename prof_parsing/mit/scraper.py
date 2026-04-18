#!/usr/bin/env python3
"""MIT faculty scraper — EECS (CS) + Sloan MFin"""
import json, sqlite3, re, time
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE   = Path(__file__).parent
DB     = HERE.parent.parent / "quant_programs.db"
OUT    = HERE / "faculty.json"
HEADS  = {"User-Agent": "Mozilla/5.0"}

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

# ── EECS: /role/faculty-cs/  (.people-entry > h5 > a, p) ────────────────────
def scrape_eecs():
    html = fetch("https://www.eecs.mit.edu/role/faculty-cs/")
    soup = BeautifulSoup(html, "lxml")
    out = []
    for card in soup.select("div.people-entry"):
        h5 = card.find("h5")
        if not h5: continue
        a    = h5.find("a")
        name = (a or h5).get_text(strip=True)
        url  = a["href"] if a and a.get("href") else ""
        p    = card.find("p")
        title = p.get_text(strip=True) if p else ""
        out.append({"name": name, "title": title, "profile_url": url, "program": "CS"})
    print(f"  EECS CS:  {len(out)}")
    return out

# ── Sloan MFin: paginated table (/faculty/academic-groups/finance/faculty) ───
def scrape_sloan_mfin():
    base = "https://mitsloan.mit.edu"
    url  = f"{base}/faculty/academic-groups/finance/faculty"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out  = []
    seen = set()
    for card in soup.select("div[class*='person'], div[class*='faculty'], article, li[class*='person']"):
        heading = card.find(["h2","h3","h4","h5"])
        if not heading: continue
        name = heading.get_text(strip=True)
        if not name or name in seen or len(name.split()) < 2: continue
        seen.add(name)
        title = ""
        for p in card.find_all("p"):
            t = p.get_text(strip=True)
            if t and t != name:
                title = t; break
        a = card.find("a", href=True)
        profile = urljoin(base, a["href"]) if a else ""
        out.append({"name": name, "title": title, "profile_url": profile, "program": "MFin (Sloan)"})
    print(f"  Sloan MFin: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} total to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='MIT'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school, program, name, title, profile_url, source_url) VALUES (?,?,?,?,?,?)",
            ("MIT", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_eecs() + scrape_sloan_mfin()
    save(results)
    write_db(results)
    print("done.")
