#!/usr/bin/env python3
"""Brown CS faculty."""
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

def scrape_cs():
    base = "https://cs.brown.edu"
    url  = f"{base}/people/faculty/"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    # Every faculty card has a .profile-name; climb to the nearest <li> wrapper
    items = []
    for pn in soup.select(".profile-name"):
        wrapper = pn.find_parent(["li", "article", "div"]) or pn.parent
        items.append(wrapper)
    for item in items:
        name_el  = item.select_one(".profile-name")
        title_el = item.select_one(".profile-title")
        link_el  = item.select_one(".profile-link a") or item.find("a", href=True)
        if not name_el:
            continue
        name = name_el.get_text(strip=True)
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        title = title_el.get_text(strip=True) if title_el else ""
        href  = link_el["href"] if link_el and link_el.has_attr("href") else ""
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(base, href) if href else "",
                    "program": "CS"})
    print(f"  CS: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Brown'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Brown", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "https://cs.brown.edu/people/faculty/")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_cs()
    save(results)
    write_db(results)
    print("done.")
