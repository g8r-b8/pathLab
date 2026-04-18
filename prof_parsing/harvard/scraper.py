#!/usr/bin/env python3
"""Harvard faculty — CS (SEAS, paginated)"""
import json, sqlite3, time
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
    base = "https://seas.harvard.edu"
    out, seen = [], set()
    for page in range(20):
        url  = f"{base}/computer-science/people" + (f"?page={page}" if page else "")
        html = fetch(url)
        soup = BeautifulSoup(html, "lxml")
        cards = soup.select("div[class*='person'], article[class*='person'], div[class*='views-row']")
        if not cards: break
        for card in cards:
            a = card.find("a", href=lambda h: h and "/person/" in str(h))
            if not a: a = card.find("a")
            if not a: continue
            name = a.get_text(strip=True)
            if not name or name in seen or len(name.split()) < 2: continue
            seen.add(name)
            title = ""
            for p in card.find_all("p"):
                t = p.get_text(strip=True)
                if t and t != name: title = t; break
            out.append({"name": name, "title": title,
                        "profile_url": urljoin(base, a["href"]),
                        "program": "CS"})
        if not soup.select("a[rel='next'], .pager-next a, li.next a"):
            break
        time.sleep(0.8)
    print(f"  CS: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Harvard'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Harvard", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_cs()
    save(results)
    write_db(results)
    print("done.")
