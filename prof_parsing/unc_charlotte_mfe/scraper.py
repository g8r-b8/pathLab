#!/usr/bin/env python3
"""UNC Charlotte — Mathematical Finance (MSMF / MSMF track). Faculty are the
Math & Stats department; we harvest the full paginated people directory and
keep entries whose title contains Professor/Lecturer/Associate/Assistant."""
import json, sqlite3, re, time
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "UNC Charlotte"
PROGRAM = "Mathematical Finance (Math & Stats)"
BASE    = "https://math.charlotte.edu"
SOURCE  = f"{BASE}/people"

FAC_WORDS = ("professor", "lecturer", "instructor", "chair", "fellow",
             "distinguished", "emeritus")

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=25)
    r.raise_for_status()
    return r.text

def parse_page(url):
    soup = BeautifulSoup(fetch(url), "lxml")
    rows = []
    for c in soup.select(".directory-item"):
        n = c.select_one(".name")
        t = c.select_one(".job-title")
        a = c.find("a", href=True)
        if not (n and t and a):
            continue
        name = re.sub(r"\s+", " ", n.get_text(" ", strip=True))
        title = t.get_text(" ", strip=True)
        if not any(w in title.lower() for w in FAC_WORDS):
            continue
        rows.append({"name": name, "title": title,
                     "profile_url": urljoin(BASE, a["href"]),
                     "program": PROGRAM})
    # pagination — read the last page number
    nav_hrefs = [a["href"] for a in soup.select("a.page-numbers, .pagination a[href]")]
    last_page = 1
    for h in nav_hrefs:
        m = re.search(r"/page/(\d+)/?", h)
        if m:
            last_page = max(last_page, int(m.group(1)))
    return rows, last_page

def scrape():
    rows, last_page = parse_page(SOURCE)
    out = list(rows)
    seen = {r["name"] for r in rows}
    for p in range(2, last_page + 1):
        time.sleep(0.3)
        try:
            more, _ = parse_page(f"{SOURCE}/page/{p}/")
        except Exception as e:
            print(f"  page {p} err: {e}")
            continue
        for r in more:
            if r["name"] in seen:
                continue
            seen.add(r["name"]); out.append(r)
    print(f"  {SCHOOL} {PROGRAM}: {len(out)} faculty (across {last_page} pages)")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school=? AND program=?", (SCHOOL, PROGRAM))
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            (SCHOOL, r["program"], r["name"], r.get("title",""), r.get("profile_url",""), SOURCE)
        )
    conn.commit(); conn.close()
    print("  -> DB updated")

if __name__ == "__main__":
    records = scrape()
    save(records)
    write_db(records)
    print("done.")
