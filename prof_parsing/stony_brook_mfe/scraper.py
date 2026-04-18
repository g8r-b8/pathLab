#!/usr/bin/env python3
"""Stony Brook — Applied Math & Statistics (host of MS Quantitative Finance)."""
import json, sqlite3, re
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "Stony Brook"
PROGRAM = "MFE (Quantitative Finance, AMS)"
SOURCE  = "https://www.stonybrook.edu/commcms/ams/people/"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

def scrape():
    soup = BeautifulSoup(fetch(SOURCE), "lxml")
    out, seen = [], set()
    for card in soup.select("div.data"):
        # Grab child spans/blocks in order. The page has name as <h4>/<strong>
        # followed by a title-like line, an email, then a "View More" link.
        a_vm = card.find("a", string=lambda s: s and "View More" in s)
        if not a_vm:
            continue
        name_el = card.find(["h4","h3","strong"])
        name = name_el.get_text(" ", strip=True) if name_el else ""
        if not name:
            # first text node before any <a>
            for txt in card.stripped_strings:
                name = txt; break
        name = re.sub(r"\s+", " ", name).strip()
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        # Title: text between name and email
        full = card.get_text("|", strip=True)
        parts = [p for p in (x.strip() for x in full.split("|")) if p]
        title = ""
        if name in parts:
            i = parts.index(name)
            if i + 1 < len(parts) and "@" not in parts[i + 1]:
                title = parts[i + 1]
        href = urljoin(SOURCE, a_vm["href"])
        out.append({"name": name, "title": title,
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
