#!/usr/bin/env python3
"""UCSD CSE faculty."""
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

def scrape_cs():
    base = "https://cse.ucsd.edu"
    url  = f"{base}/people/faculty-profiles"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    # profile cards
    cards = soup.select("div.col-sm-6.col-md-3.col-lg-3")
    for c in cards:
        # link w/ non-empty text (first is usually image, second has name)
        name = ""
        href = ""
        for a in c.find_all("a", href=True):
            if "/people/faculty-profiles/" not in a["href"]:
                continue
            t = a.get_text(" ", strip=True)
            if t and len(t.split()) >= 2:
                name = t; href = a["href"]; break
            if not href:
                href = a["href"]
        if not name:
            h = c.find(["h3", "h4", "h5"])
            if h: name = h.get_text(" ", strip=True)
        if not href:
            continue
        name = re.sub(r"\s+", " ", name).strip()
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        # title: whatever text follows the name inside the card
        card_text = c.get_text(" ", strip=True)
        title = card_text.replace(name, "", 1).strip()
        # only keep first line/short chunk
        title = re.sub(r"\s+", " ", title)[:160]
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(base, href),
                    "program": "CS"})
    print(f"  CS: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='UCSD'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("UCSD", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "https://cse.ucsd.edu/people/faculty-profiles")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_cs()
    save(results)
    write_db(results)
    print("done.")
