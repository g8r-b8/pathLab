#!/usr/bin/env python3
"""Michigan faculty — CS (CSE) + MFE (Ross/Math).

Both target pages respond 403 to requests (Akamai-style bot protection on
umich.edu / lsa.umich.edu), so we cannot fetch them without a real browser.
Script probes URLs and skips JS/bot-protected pages silently per spec.
"""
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
    return r


def scrape_cs():
    url = "https://cse.engin.umich.edu/people/faculty/"
    r = fetch(url)
    if r.status_code != 200 or len(r.text) < 5000:
        print(f"  CS: skipped (status={r.status_code}, len={len(r.text)}; bot-blocked)")
        return []
    soup = BeautifulSoup(r.text, "lxml")
    cards = soup.select("div[class*='person'], article[class*='person'], div[class*='faculty']")
    out, seen = [], set()
    for c in cards:
        a = c.find("a", href=True)
        if not a:
            continue
        name = a.get_text(strip=True)
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        title = ""
        for p in c.find_all(["p", "div"]):
            t = p.get_text(strip=True)
            if t and t != name:
                title = t
                break
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(url, a["href"]),
                    "program": "CS", "source_url": url})
    print(f"  CS: {len(out)}")
    return out


def scrape_mfe():
    url = "https://lsa.umich.edu/math/people/financial-mathematics.html"
    r = fetch(url)
    if r.status_code != 200 or len(r.text) < 5000:
        print(f"  MFE: skipped (status={r.status_code}, len={len(r.text)}; bot-blocked)")
        return []
    soup = BeautifulSoup(r.text, "lxml")
    cards = soup.select("div[class*='person'], article[class*='person'], .profile, li[class*='profile']")
    out, seen = [], set()
    for c in cards:
        a = c.find("a", href=True)
        if not a:
            continue
        name = a.get_text(strip=True)
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        out.append({"name": name, "title": "",
                    "profile_url": urljoin(url, a["href"]),
                    "program": "MFE (Ross/Math)", "source_url": url})
    print(f"  MFE: {len(out)}")
    return out


def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")


def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Michigan'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Michigan", r["program"], r["name"], r.get("title", ""),
             r.get("profile_url", ""), r.get("source_url", ""))
        )
    conn.commit(); conn.close()
    print("  -> DB updated")


if __name__ == "__main__":
    results = scrape_cs() + scrape_mfe()
    save(results)
    write_db(results)
    print("done.")
