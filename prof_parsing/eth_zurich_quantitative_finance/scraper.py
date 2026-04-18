#!/usr/bin/env python3
"""ETH Zurich — D-MATH professors (people.math.ethz.ch is a flat directory)."""
import json, sqlite3, re
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "ETH Zurich"
PROGRAM = "Quantitative Finance"
SOURCE  = "https://people.math.ethz.ch/"

# Finance/stochastics/probability-relevant last-name subset of the directory.
# The page lists all D-MATH profs; we tag them all under "Quantitative Finance"
# since this MFE-equivalent program is cross-listed. Downstream can filter.

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

def scrape():
    html = fetch(SOURCE)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    for a in soup.find_all("a", href=True):
        text = a.get_text(" ", strip=True)
        # anchor text: "Lastname, Firstname"; href: "~username"
        if not a["href"].startswith("~"):
            continue
        m = re.match(r"^([A-ZÀ-Ý][\wÀ-ÿ'.\-]+),\s+([A-ZÀ-Ý][\wÀ-ÿ\s.\-]+)$", text)
        if not m:
            continue
        last, first = m.group(1).strip(), m.group(2).strip()
        name = f"{first} {last}"
        if name in seen:
            continue
        seen.add(name)
        href = urljoin(SOURCE, a["href"])
        out.append({"name": name, "title": "Professor",
                    "profile_url": href, "program": PROGRAM})
    print(f"  {SCHOOL} {PROGRAM}: {len(out)} faculty")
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
