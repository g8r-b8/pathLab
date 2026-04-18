#!/usr/bin/env python3
"""Rice CS faculty.

Primary page (https://csweb.rice.edu/people/faculty) renders profiles via JS
against .js-profiles containers with only a data-tags attribute, so no profile
data is present server-side. We fall back to the Rice Engineering faculty
directory filtered by department=Computer Science.
"""
import json, sqlite3, re, time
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

def _parse_listing(html, base):
    soup = BeautifulSoup(html, "lxml")
    out = []
    # try several card patterns
    cards = soup.select("article, div.views-row, li.views-row, div.profile, div.card, div[class*='profile']")
    for c in cards:
        a = c.find("a", href=lambda h: h and ("/faculty/" in h or "/people/" in h or "/profile" in h))
        if not a:
            a = c.find("a", href=True)
        if not a:
            continue
        name = (c.find(["h2", "h3", "h4"]) or a).get_text(" ", strip=True)
        name = re.sub(r"\s+", " ", name).strip()
        if not name or len(name.split()) < 2:
            continue
        title = ""
        for p in c.find_all(["p", "div", "span"]):
            t = p.get_text(" ", strip=True)
            if t and t != name and len(t) < 200 and any(w in t.lower() for w in ["professor", "lecturer", "chair", "fellow", "instructor"]):
                title = t; break
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(base, a["href"]),
                    "program": "CS"})
    return out

def scrape_cs():
    """Rice CS and the Rice Engineering directory are both JS-only (Drupal
    view rendered client-side, server returns an empty .js-profiles shell),
    and the backing endpoints return HTTP 406 to plain requests clients.
    Tried: csweb.rice.edu/people/faculty, engineering.rice.edu/research-faculty,
    /rest/profile-filter, /views/ajax, /_rice-profiles/profiles.json — all 406
    or empty. Would need a headless browser (Playwright) to scrape. Skipping
    and reporting 0 for now.
    """
    base = "https://csweb.rice.edu"
    url  = f"{base}/people/faculty"
    try:
        html = fetch(url)
        rows = _parse_listing(html, base)
    except Exception as e:
        print(f"  CS fetch err {e}"); rows = []
    out, seen = [], set()
    for r in rows:
        if r["name"] in seen: continue
        seen.add(r["name"]); out.append(r)
    if not out:
        print("  CS: JS-only page; server-side HTML has no profile data. Skipping.")
    print(f"  CS: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Rice'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Rice", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "https://csweb.rice.edu/people/faculty")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_cs()
    save(results)
    write_db(results)
    print("done.")
