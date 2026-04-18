#!/usr/bin/env python3
"""UNC Chapel Hill CS faculty.

NOTE: https://cs.unc.edu/* returns HTTP 403 to plain requests and appears
to gate the whole site behind a bot-detection layer (short HTML error page,
not a JS challenge we can solve with requests). Leaving scraper in place
with a header set that may work later; it reports 0 and moves on for now.
"""
import json, sqlite3, re, time
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
}
URL = "https://cs.unc.edu/people/faculty/"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    return r

def scrape_cs():
    out, seen = [], set()
    for page in range(20):
        url = URL + (f"?page={page}" if page else "")
        r = fetch(url)
        if r.status_code != 200:
            print(f"  page {page} status={r.status_code} — cs.unc.edu bot-blocked, stopping")
            break
        soup = BeautifulSoup(r.text, "lxml")
        cards = soup.select(
            "article[class*=profile], div[class*=faculty], div.views-row, "
            "div.person, div[class*=people-row], div.directory-card"
        )
        if not cards:
            break
        new = 0
        for c in cards:
            a = c.find("a", href=lambda h: h and ("/profile" in h or "/faculty/" in h or "/person" in h))
            if not a:
                a = c.find("a", href=True)
            if not a:
                continue
            name = (c.find(["h2","h3","h4"]) or a).get_text(" ", strip=True)
            name = re.sub(r"\s+", " ", name).strip()
            if not name or len(name.split()) < 2 or name in seen:
                continue
            seen.add(name); new += 1
            title = ""
            for p in c.find_all(["p","div","span"]):
                t = p.get_text(" ", strip=True)
                if t and t != name and any(w in t.lower() for w in ["professor","lecturer","chair","fellow","instructor"]):
                    title = t; break
            out.append({"name": name, "title": title,
                        "profile_url": urljoin(URL, a["href"]),
                        "program": "CS"})
        if new == 0:
            break
        time.sleep(0.5)
    print(f"  CS: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='UNC Chapel Hill'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("UNC Chapel Hill", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), URL)
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_cs()
    save(results)
    write_db(results)
    print("done.")
