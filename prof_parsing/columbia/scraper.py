#!/usr/bin/env python3
"""Columbia faculty scraper — CS + MAFN (Math of Finance)
   MSFE/IEOR was 403 — skipped, can_curl=0
"""
import json, sqlite3, re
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

# ── CS: cs.columbia.edu/people/faculty/  (div.faculty-row) ──────────────────
def scrape_cs():
    url  = "https://www.cs.columbia.edu/people/faculty/"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out  = []
    for card in soup.select("div.faculty-row"):
        name_tag  = card.select_one(".faculty-name")
        title_tag = card.select_one(".faculty-title")
        a         = card.find("a", href=True)
        name  = name_tag.get_text(strip=True)  if name_tag  else ""
        title = title_tag.get_text(strip=True) if title_tag else ""
        if not name: continue
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(url, a["href"]) if a else "",
                    "program": "CS"})
    print(f"  CS: {len(out)}")
    return out

# ── MAFN: math.columbia.edu/mafn/mafn-faculty/  (bare h3/h4 names) ──────────
def scrape_mafn():
    url  = "https://www.math.columbia.edu/mafn/mafn-faculty/"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    SKIP = {"MAFN Faculty", "Faculty", "Lecturers"}
    for tag in soup.find_all(["h2","h3","h4","h5"]):
        name = tag.get_text(strip=True)
        if not name or name in seen or name in SKIP or len(name.split()) < 2:
            continue
        # skip nav/menu headings
        if any(p.name in ("nav","header") for p in tag.parents):
            continue
        seen.add(name)
        # title is often the next sibling p or div
        title = ""
        sib = tag.find_next_sibling(["p","div"])
        if sib:
            t = sib.get_text(strip=True)
            if t and len(t) < 120:
                title = t
        # profile link nearest to the heading
        a = tag.find("a") or tag.find_next("a", href=lambda h: h and "columbia" in str(h))
        profile = a["href"] if a and a.get("href") else ""
        out.append({"name": name, "title": title, "profile_url": profile,
                    "program": "MAFN (Math of Finance)"})
    print(f"  MAFN: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} total to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Columbia'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school, program, name, title, profile_url, source_url) VALUES (?,?,?,?,?,?)",
            ("Columbia", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_cs() + scrape_mafn()
    save(results)
    write_db(results)
    print("done.")
