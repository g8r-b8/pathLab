#!/usr/bin/env python3
"""Princeton faculty scraper — MFin (Bendheim Center)
   ORFE (CS/MFE) returns 403 — skipped, can_curl=0
"""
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

def scrape_bcf():
    url  = "https://bcf.princeton.edu/people/"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    for card in soup.select("div[class*='person'], article[class*='person'], "
                            "div[class*='faculty'], div[class*='member'], li[class*='person']"):
        heading = card.find(["h2","h3","h4","h5"])
        if not heading: continue
        name = heading.get_text(strip=True)
        if not name or name in seen or len(name.split()) < 2: continue
        seen.add(name)
        title = ""
        for p in card.find_all(["p","span"]):
            t = p.get_text(strip=True)
            if t and t != name:
                title = t; break
        a = card.find("a", href=True)
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(url, a["href"]) if a else "",
                    "program": "MFin (Bendheim)"})
    # fallback — BCF page sometimes renders as definition list or plain links
    if not out:
        for a in soup.select("a[href]"):
            href = a.get("href","")
            if not ("bcf.princeton.edu" in href or "/people/" in href): continue
            name = a.get_text(strip=True)
            if not name or name in seen or len(name.split()) < 2: continue
            seen.add(name)
            out.append({"name": name, "title": "", "profile_url": href,
                        "program": "MFin (Bendheim)"})
    print(f"  BCF MFin: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} total to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Princeton'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school, program, name, title, profile_url, source_url) VALUES (?,?,?,?,?,?)",
            ("Princeton", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_bcf()
    save(results)
    write_db(results)
    print("done.")
