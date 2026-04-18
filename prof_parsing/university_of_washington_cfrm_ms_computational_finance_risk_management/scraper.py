#!/usr/bin/env python3
"""UW — Computational Finance & Risk Management (MS-CFRM), Applied Math dept."""
import json, sqlite3, re
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "University of Washington"
PROGRAM = "CFRM (MS Computational Finance & Risk Management)"
SOURCE  = "https://depts.washington.edu/compfin/cfrmpeople/"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=25)
    r.raise_for_status()
    return r.text

def clean_title(raw, name):
    # Strip the "More about <Name>" tail from the desc block.
    t = re.sub(rf"\s*More about {re.escape(name)}\s*$", "", raw).strip()
    return t

def scrape():
    soup = BeautifulSoup(fetch(SOURCE), "lxml")
    out, seen = [], set()
    for m in soup.select(".tmm_member"):
        fn = m.select_one(".tmm_fname")
        ln = m.select_one(".tmm_lname")
        if not fn or not ln:
            continue
        name = f"{fn.get_text(' ', strip=True)} {ln.get_text(' ', strip=True)}".strip()
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        desc = m.select_one(".tmm_desc")
        title = clean_title(desc.get_text(" ", strip=True), name) if desc else ""
        a = m.find("a", href=True)
        href = urljoin(SOURCE, a["href"]) if a else ""
        out.append({"name": name, "title": title,
                    "profile_url": href, "program": PROGRAM})
    print(f"  {SCHOOL} CFRM: {len(out)} faculty")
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
