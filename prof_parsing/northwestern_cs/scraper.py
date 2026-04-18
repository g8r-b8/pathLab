#!/usr/bin/env python3
"""Northwestern CS (McCormick) faculty"""
import json, sqlite3
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
URL   = "https://www.mccormick.northwestern.edu/computer-science/people/faculty/"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

def scrape_cs():
    base = "https://www.mccormick.northwestern.edu"
    html = fetch(URL)
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select("div.faculty")
    out, seen = [], set()
    for card in cards:
        info = card.select_one("div.faculty-info") or card
        a = info.find("a")
        name_el = info.find(["h2","h3","h4","h5","a"])
        name = (a.get_text(strip=True) if a else (name_el.get_text(strip=True) if name_el else ""))
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        # title often in p or span after the name
        title = ""
        for el in info.find_all(["p","span","div"]):
            t = el.get_text(" ", strip=True)
            if t and t != name and "@" not in t and len(t) < 200:
                title = t; break
        href = a["href"] if (a and a.has_attr("href")) else ""
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(base, href) if href else "",
                    "program": "CS"})
    print(f"  CS: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Northwestern'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Northwestern", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), URL)
        )
    conn.commit(); conn.close()
    print("  -> DB updated")

if __name__ == "__main__":
    results = scrape_cs()
    save(results)
    write_db(results)
    print("done.")
