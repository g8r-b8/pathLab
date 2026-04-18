#!/usr/bin/env python3
"""Baruch — MFE faculty. Self-signed cert sometimes, use verify=False."""
import json, sqlite3, re, urllib3
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}
SCHOOL  = "Baruch"
PROGRAM = "MFE"
SOURCE  = "https://mfe.baruch.cuny.edu/faculty/"

EXCLUDE_WORDS = ("professor", "director", "chair", "dean", "fellow", "associate",
                 "assistant", "instructor", "lecturer", "phd", "ph.d")

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=25, verify=False)
    r.raise_for_status()
    return r.text

def looks_like_name(text):
    t = text.strip()
    if not t or len(t) > 60: return False
    parts = t.split()
    if len(parts) < 2 or len(parts) > 5: return False
    if any(w in t.lower() for w in EXCLUDE_WORDS): return False
    # each word roughly starts with capital
    return all(re.match(r"^[A-Z][A-Za-z'.\-]*$", p) for p in parts if p)

def scrape():
    soup = BeautifulSoup(fetch(SOURCE), "lxml")
    content = soup.select_one(".post-content") or soup
    out, seen = [], set()
    for tag in content.find_all(["strong", "b"]):
        name = tag.get_text(" ", strip=True)
        if not looks_like_name(name) or name in seen:
            continue
        # The line immediately after the name in the same paragraph often
        # contains the title (e.g. "Presidential Professor").
        title = ""
        parent = tag.find_parent(["p", "div"])
        if parent:
            parent_text = parent.get_text(" ", strip=True)
            after = parent_text.split(name, 1)[-1].strip(" ,.\n")
            # title is first short sentence/comma-separated phrase
            m = re.match(r"^[,\s]*([^.;]{3,120})", after)
            if m:
                cand = m.group(1).strip()
                if any(w in cand.lower() for w in EXCLUDE_WORDS):
                    title = cand
        seen.add(name)
        out.append({"name": name, "title": title, "profile_url": "",
                    "program": PROGRAM})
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
