#!/usr/bin/env python3
"""NYU faculty — Courant MFE + Tandon CS + Tandon FRE"""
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

# ── Courant Math in Finance ──────────────────────────────────────────────────
def scrape_courant_mfe():
    url  = "https://math-finance.cims.nyu.edu/about/"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    # Faculty names are uppercase h4.text-dark-purple.weight-7; students use mixed case
    for h in soup.select("h4.text-dark-purple.weight-7"):
        name_raw = h.get_text(strip=True)
        if not name_raw or not name_raw.isupper(): continue
        # Normalize: KENNETH C. ABBOTT -> Kenneth C. Abbott
        name = " ".join(w if len(w) <= 2 and w.endswith(".") else w.title() for w in name_raw.split())
        if name in seen or len(name.split()) < 2: continue
        seen.add(name)
        title = ""
        nxt = h.find_next_sibling("p")
        if nxt: title = nxt.get_text(" ", strip=True)
        out.append({"name": name, "title": title,
                    "profile_url": "",
                    "program": "MFE (Courant)"})
    print(f"  Courant MFE: {len(out)}")
    return out

def _scrape_nyu_eng(url, program_label, print_label):
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    # Each faculty card is an <article class="node node--type-profile ...">
    for card in soup.find_all(class_="node--type-profile"):
        heading = card.find(["h2","h3","h4","h5"])
        if not heading: continue
        name = heading.get_text(strip=True)
        if not name or name in seen or len(name.split()) < 2: continue
        seen.add(name)
        title_div = card.find(class_="field--name-field-title")
        title = title_div.get_text(strip=True) if title_div else ""
        a = card.find("a", href=lambda h: h and "/faculty/" in str(h))
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(url, a["href"]) if a else "",
                    "program": program_label})
    print(f"  {print_label}: {len(out)}")
    return out

# ── Tandon CS ────────────────────────────────────────────────────────────────
def scrape_tandon_cs():
    return _scrape_nyu_eng(
        "https://engineering.nyu.edu/academics/departments/computer-science-and-engineering/people",
        "CS (Tandon)", "Tandon CS")

# ── Tandon Finance & Risk Engineering ────────────────────────────────────────
def scrape_tandon_fre():
    return _scrape_nyu_eng(
        "https://engineering.nyu.edu/academics/departments/finance-and-risk-engineering/people",
        "MFE (Tandon FRE)", "Tandon FRE")

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school IN ('NYU Courant','NYU Tandon')")
    for r in records:
        school = "NYU Courant" if "Courant" in r["program"] else "NYU Tandon"
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            (school, r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_courant_mfe() + scrape_tandon_cs() + scrape_tandon_fre()
    save(results)
    write_db(results)
    print("done.")
