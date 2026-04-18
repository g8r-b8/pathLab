#!/usr/bin/env python3
"""Boston University — CS faculty + Questrom MFE/MSMF (finance faculty)."""
import json, sqlite3, re
from pathlib import Path
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

HERE  = Path(__file__).parent
DB    = HERE.parent.parent / "quant_programs.db"
OUT   = HERE / "faculty.json"
HEADS = {"User-Agent": "Mozilla/5.0"}

CS_URL      = "https://www.bu.edu/cs/people/faculty/"
FINANCE_URL = "https://www.bu.edu/questrom/faculty/academic-departments/finance/"

def fetch(url):
    r = requests.get(url, headers=HEADS, timeout=20)
    r.raise_for_status()
    return r.text

def scrape_cs():
    base = "https://www.bu.edu"
    html = fetch(CS_URL)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    for li in soup.select("ul.profile-listing li.profile-item"):
        name_el  = li.select_one(".profile-name")
        title_el = li.select_one(".profile-title")
        a        = li.find("a", href=True)
        if not name_el:
            continue
        name = name_el.get_text(" ", strip=True)
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        title = title_el.get_text(" ", strip=True) if title_el else ""
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(base, a["href"]) if a else "",
                    "program": "CS",
                    "source_url": CS_URL})
    print(f"  CS: {len(out)}")
    return out

def _flatten(v):
    """position/programNames may be lists of strings; coerce to comma-joined str."""
    if v is None: return ""
    if isinstance(v, list): return ", ".join(str(x) for x in v if x)
    return str(v).strip()

def scrape_mfe():
    """Questrom Finance faculty drive the MFE/MSMF program."""
    html = fetch(FINANCE_URL)
    soup = BeautifulSoup(html, "lxml")
    section = soup.select_one("section.wp-block-amp-directory[data-profiles]")
    out, seen = [], set()
    if not section:
        print("  MFE/MSMF: finance directory block not found")
        return out
    try:
        profiles  = json.loads(section.get("data-profiles", "[]"))
        prefilter = json.loads(section.get("data-prefilter", "{}"))
    except Exception as e:
        print(f"  MFE/MSMF: json parse err {e}")
        return out
    # filter to finance department ids from the page's own prefilter
    dept_ids = set()
    for k, v in (prefilter or {}).items():
        if "department" in k.lower():
            for x in (v or []):
                try: dept_ids.add(int(x))
                except: pass
    for p in profiles:
        if dept_ids:
            pd = set(p.get("faculty-departments") or [])
            if not (pd & dept_ids):
                continue
        name = (p.get("name") or "").strip()
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        title = _flatten(p.get("position") or p.get("title"))
        purl  = (p.get("url") or p.get("permalink") or "").strip()
        out.append({"name": name, "title": title,
                    "profile_url": purl,
                    "program": "MFE/MSMF",
                    "source_url": FINANCE_URL})
    print(f"  MFE/MSMF: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='Boston University'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Boston University", r["program"], r["name"],
             r.get("title",""), r.get("profile_url",""), r.get("source_url",""))
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_cs() + scrape_mfe()
    save(results)
    write_db(results)
    print("done.")
