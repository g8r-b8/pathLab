#!/usr/bin/env python3
"""
prof_parsing/scraper.py
Scrape faculty from every program's faculty page and store results in
  - prof_parsing/{school}/{program}/faculty.json
  - quant_programs.db  (faculty table)

Run:  uv run python3 prof_parsing/scraper.py
      uv run python3 prof_parsing/scraper.py --school MIT
      uv run python3 prof_parsing/scraper.py --dry-run
"""

import argparse
import json
import re
import sqlite3
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

# ── Paths ─────────────────────────────────────────────────────────────────────
ROOT     = Path(__file__).parent.parent
DB_PATH  = ROOT / "quant_programs.db"
PROF_DIR = Path(__file__).parent

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    )
}
DELAY = 1.0   # seconds between requests


# ── Helpers ───────────────────────────────────────────────────────────────────

def fetch(url: str, verify: bool = True, timeout: int = 20) -> str:
    try:
        r = requests.get(url, headers=HEADERS, verify=verify,
                         timeout=timeout, allow_redirects=True)
        if r.status_code == 403:
            print(f"  [403] {url}")
            return None
        r.raise_for_status()
        return r.text
    except requests.exceptions.SSLError:
        print(f"  [SSL] retrying without verify: {url}")
        return fetch(url, verify=False, timeout=timeout)
    except Exception as e:
        print(f"  [ERR] {url}: {e}")
        return None


def school_dir(school: str) -> Path:
    name = school.lower()
    name = re.sub(r"[ /()&,]+", "_", name)
    name = re.sub(r"_+", "_", name).strip("_")
    return PROF_DIR / name


def save_json(school: str, program: str, records: list) -> Path:
    """Append this program's records into one per-school faculty.json."""
    d = school_dir(school)
    d.mkdir(parents=True, exist_ok=True)
    p = d / "faculty.json"
    # Load existing data so multiple programs accumulate in one file
    existing = []
    if p.exists():
        with open(p) as f:
            existing = json.load(f)
    # Remove stale entries for this program then re-add
    existing = [r for r in existing if r.get("program") != program]
    for r in records:
        r["program"] = program
    existing.extend(records)
    with open(p, "w") as f:
        json.dump(existing, f, indent=2)
    return p


def insert_db(school: str, program: str, source_url: str,
              records: list, conn: sqlite3.Connection):
    cur = conn.cursor()
    cur.execute("DELETE FROM faculty WHERE school=? AND program=?", (school, program))
    for r in records:
        cur.execute(
            "INSERT INTO faculty (school, program, name, title, research, profile_url, source_url) "
            "VALUES (?,?,?,?,?,?,?)",
            (school, program, r["name"], r.get("title",""),
             r.get("research",""), r.get("profile_url",""), source_url)
        )
    conn.commit()


def update_can_curl(school: str, program: str, val: int, conn: sqlite3.Connection):
    conn.execute(
        "UPDATE applications SET can_curl=? WHERE school=? AND program=?",
        (val, school, program)
    )
    conn.commit()


# ── Generic parser (fallback) ─────────────────────────────────────────────────

def parse_generic(html: str, base: str):
    soup = BeautifulSoup(html, "lxml")
    results = []

    CARD_SELECTORS = [
        "div.views-row", "li.views-row",
        "div.person", "article.person", "li.person",
        "div[class*='faculty-item']", "div[class*='faculty_item']",
        "div[class*='member']", "div[class*='profile']",
        "div[class*='people-item']", "div[class*='team-member']",
        "article[class*='person']", "div.card",
        "li[class*='faculty']",
    ]

    cards = []
    for sel in CARD_SELECTORS:
        cards = soup.select(sel)
        if len(cards) >= 3:
            break

    if not cards:
        # Last-ditch: grab links whose text looks like a personal name
        for a in soup.find_all("a", href=True):
            text = a.get_text(strip=True)
            words = text.split()
            if (2 <= len(words) <= 5
                    and sum(1 for w in words if w and w[0].isupper()) >= 2):
                results.append({
                    "name": text, "title": "", "research": "",
                    "profile_url": urljoin(base, a["href"])
                })
        seen = set()
        return [r for r in results
                if not (r["name"] in seen or seen.add(r["name"]))]

    for card in cards:
        name = ""
        profile_url = ""
        # Prefer name in a heading tag
        for tag in card.find_all(["h2", "h3", "h4", "h5", "strong"]):
            a = tag.find("a")
            candidate = (a or tag).get_text(strip=True)
            if candidate and len(candidate.split()) >= 2:
                name = candidate
                if a and a.get("href"):
                    profile_url = urljoin(base, a["href"])
                break
        if not name:
            a = card.find("a")
            if a:
                name = a.get_text(strip=True)
                profile_url = urljoin(base, a.get("href", ""))
        if not name:
            continue

        title = ""
        TITLE_KW = {"Professor", "Lecturer", "Associate", "Assistant",
                    "Research", "Director", "Fellow", "Chair", "Instructor",
                    "Scientist", "Adjunct", "Emeritus"}
        for p in card.find_all(["p", "span", "div"]):
            text = p.get_text(strip=True)
            if text and text != name and any(kw in text for kw in TITLE_KW):
                title = text
                break

        results.append({"name": name, "title": title,
                        "research": "", "profile_url": profile_url})
    return results


# ── Site-specific parsers ─────────────────────────────────────────────────────

def parse_mit_eecs(html: str, base: str):
    soup = BeautifulSoup(html, "lxml")
    results = []
    for card in soup.select("div.people-entry"):
        h5 = card.find("h5")
        if not h5:
            continue
        a = h5.find("a")
        name = (a or h5).get_text(strip=True)
        profile_url = a["href"] if a and a.get("href") else ""
        title = ""
        p = card.find("p")
        if p:
            title = p.get_text(strip=True)
        results.append({"name": name, "title": title,
                        "research": "", "profile_url": profile_url})
    return results or parse_generic(html, base)


def parse_columbia_cs(html: str, base: str):
    soup = BeautifulSoup(html, "lxml")
    results = []
    for card in soup.select("div.views-row, li.views-row"):
        a = card.find("a")
        if not a:
            continue
        name = a.get_text(strip=True)
        if not name:
            continue
        title = ""
        for tag in card.find_all(["div", "p", "span"]):
            text = tag.get_text(strip=True)
            if (text and text != name
                    and any(kw in text for kw in ("Professor", "Lecturer", "Dean"))):
                title = text
                break
        results.append({"name": name, "title": title, "research": "",
                        "profile_url": urljoin(base, a.get("href", ""))})
    return results or parse_generic(html, base)


def parse_cmu_mscf(html: str, base: str):
    soup = BeautifulSoup(html, "lxml")
    results = []
    seen = set()
    for card in soup.select("div[class*='person'], div[class*='faculty'], article"):
        a = card.find("a", href=True)
        heading = card.find(["h3", "h4", "h5"])
        name = (heading or a).get_text(strip=True) if (heading or a) else ""
        if not name or name in seen or len(name.split()) < 2:
            continue
        seen.add(name)
        title = ""
        for tag in card.find_all(["p", "span"]):
            text = tag.get_text(strip=True)
            if text and text != name and any(kw in text for kw in (
                    "Professor", "Lecturer", "Associate", "Assistant", "Director")):
                title = text
                break
        profile_url = urljoin(base, a["href"]) if a else ""
        results.append({"name": name, "title": title,
                        "research": "", "profile_url": profile_url})
    return results or parse_generic(html, base)


def parse_cmu_cs_paginated(base: str):
    results = []
    seen = set()
    for page in range(7):
        url = f"https://csd.cmu.edu/people/faculty?page={page}"
        html = fetch(url)
        if not html:
            break
        soup = BeautifulSoup(html, "lxml")
        cards = soup.select("div.views-row, li.views-row")
        if not cards:
            break
        for card in cards:
            a = card.find("a")
            if not a:
                continue
            name = a.get_text(strip=True)
            if not name or name in seen:
                continue
            seen.add(name)
            title = ""
            for tag in card.find_all(["p", "span", "div"]):
                text = tag.get_text(strip=True)
                if text and text != name and any(kw in text for kw in (
                        "Professor", "Lecturer", "Associate", "Assistant")):
                    title = text
                    break
            results.append({"name": name, "title": title, "research": "",
                            "profile_url": urljoin(base, a.get("href", ""))})
        time.sleep(DELAY)
    return results


def parse_harvard_cs_paginated(base: str):
    results = []
    seen = set()
    for page in range(20):
        url = (f"https://seas.harvard.edu/computer-science/people"
               + (f"?page={page}" if page > 0 else ""))
        html = fetch(url)
        if not html:
            break
        soup = BeautifulSoup(html, "lxml")
        cards = soup.select("div.person, article.person, div.views-row, li.views-row")
        if not cards:
            break
        for card in cards:
            a = card.find("a", href=lambda h: h and "/person/" in h)
            if not a:
                a = card.find("a")
            if not a:
                continue
            name = a.get_text(strip=True)
            if not name or name in seen:
                continue
            seen.add(name)
            title = ""
            for p in card.find_all("p"):
                text = p.get_text(strip=True)
                if text and text != name:
                    title = text
                    break
            results.append({"name": name, "title": title, "research": "",
                            "profile_url": urljoin("https://seas.harvard.edu",
                                                   a.get("href", ""))})
        if not soup.select("a[rel='next'], .pager-next a, li.next a"):
            break
        time.sleep(DELAY)
    return results


def parse_bcf_princeton(html: str, base: str):
    soup = BeautifulSoup(html, "lxml")
    results = []
    seen = set()
    for card in soup.select("div[class*='person'], article[class*='person'], "
                            "div[class*='faculty'], div[class*='member']"):
        heading = card.find(["h2", "h3", "h4", "h5"])
        if not heading:
            continue
        name = heading.get_text(strip=True)
        if not name or name in seen or len(name.split()) < 2:
            continue
        seen.add(name)
        title = ""
        for tag in card.find_all(["p", "span"]):
            text = tag.get_text(strip=True)
            if text and text != name:
                title = text
                break
        a = card.find("a", href=True)
        profile_url = urljoin(base, a["href"]) if a else ""
        results.append({"name": name, "title": title,
                        "research": "", "profile_url": profile_url})
    return results or parse_generic(html, base)


def parse_oxford_mcf(html: str, base: str):
    soup = BeautifulSoup(html, "lxml")
    results = []
    for item in soup.select("div[class*='node--person'], div.person, li.person, "
                            "div[class*='views-row']"):
        a = item.find("a", href=lambda h: h and "/people/" in h)
        if not a:
            a = item.find("a")
        if not a:
            continue
        name = a.get_text(strip=True)
        if not name or len(name.split()) < 2:
            continue
        title = ""
        for tag in item.find_all(["p", "span", "div"]):
            text = tag.get_text(strip=True)
            if text and text != name and any(kw in text for kw in (
                    "Prof", "Dr", "Research", "Chair")):
                title = text
                break
        results.append({"name": name, "title": title, "research": "",
                        "profile_url": urljoin(base, a["href"])})
    return results or parse_generic(html, base)


def parse_imperial(html: str, base: str):
    soup = BeautifulSoup(html, "lxml")
    results = []
    for card in soup.select("div[class*='profile'], div.person, li[class*='person'], article"):
        a = card.find("a", href=lambda h: h and "profiles.imperial" in str(h))
        if not a:
            a = card.find("a")
        if not a:
            continue
        name = a.get_text(strip=True)
        if not name or len(name.split()) < 2:
            continue
        title = ""
        for tag in card.find_all(["p", "span"]):
            text = tag.get_text(strip=True)
            if text and text != name:
                title = text
                break
        results.append({"name": name, "title": title, "research": "",
                        "profile_url": urljoin(base, a["href"])})
    return results or parse_generic(html, base)


def parse_nyu_courant_mfe(html: str, base: str):
    soup = BeautifulSoup(html, "lxml")
    results = []
    seen = set()
    for card in soup.select("div[class*='team'], div[class*='faculty'], "
                            "div[class*='person'], article"):
        heading = card.find(["h4", "h3", "h2"])
        if not heading:
            continue
        name = heading.get_text(strip=True)
        if not name or name in seen or len(name.split()) < 2:
            continue
        seen.add(name)
        title = ""
        for p in card.find_all("p"):
            text = p.get_text(strip=True)
            if text and text != name:
                title = text
                break
        a = card.find("a", href=lambda h: h and "/team/" in str(h))
        profile_url = urljoin(base, a["href"]) if a else ""
        results.append({"name": name, "title": title,
                        "research": "", "profile_url": profile_url})
    return results or parse_generic(html, base)


def parse_uchicago_finmath(html: str, base: str):
    soup = BeautifulSoup(html, "lxml")
    results = []
    seen = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not any(kw in href for kw in ("faculty", "lecturer", "uchicago", "chicago", "stat.", "economics")):
            continue
        name = a.get_text(strip=True)
        if not name or name in seen or len(name.split()) < 2:
            continue
        seen.add(name)
        results.append({"name": name, "title": "", "research": "",
                        "profile_url": urljoin(base, href)})
    return results


# ── Dispatcher ────────────────────────────────────────────────────────────────

# Maps (school, program) → special handler that returns list[dict] directly
# (no html arg — these handle fetching internally)
PAGINATED = {
    ("CMU", "CS"): lambda: parse_cmu_cs_paginated("https://csd.cmu.edu"),
    ("Carnegie Mellon", "Computational Finance (MSCF)"): lambda: [],  # same as CMU MFE
    ("Harvard", "CS"): lambda: parse_harvard_cs_paginated("https://seas.harvard.edu"),
}

# Maps (school, program) → (url_override, parser_fn)
# url_override=None means use faculty_url from DB
PARSERS = {
    ("MIT", "CS"):  ("https://www.eecs.mit.edu/role/faculty-cs/", parse_mit_eecs),
    ("MIT", "MFE"): ("https://www.eecs.mit.edu/role/faculty-cs/", parse_mit_eecs),
    ("MIT", "MFin (Sloan)"):                    (None, parse_generic),
    ("Columbia", "CS"):                         (None, parse_columbia_cs),
    ("Columbia", "MAFN (Math of Finance)"):     (None, parse_generic),
    ("CMU", "MFE"):                             (None, parse_cmu_mscf),
    ("CMU", "CS"):                              (None, parse_generic),   # handled by PAGINATED
    ("Carnegie Mellon", "Computational Finance (MSCF)"): (None, parse_cmu_mscf),
    ("Berkeley", "MFE"):                        (None, parse_generic),
    ("Berkeley", "CS"):                         (None, parse_generic),
    ("Princeton", "MFin (Bendheim Center for Finance)"): (None, parse_bcf_princeton),
    ("Oxford", "Mathematical and Computational Finance"): (None, parse_oxford_mcf),
    ("Imperial College London", "Mathematics and Finance"):
        ("https://www.imperial.ac.uk/natural-sciences/departments/mathematics"
         "/research/mathematical-finance/people/academic-staff/", parse_imperial),
    ("NYU Courant", "MFE"):
        ("https://math-finance.cims.nyu.edu/about", parse_nyu_courant_mfe),
    ("NYU Courant", "CS"):
        ("https://math-finance.cims.nyu.edu/about", parse_nyu_courant_mfe),
    ("UChicago", "CS"):                         (None, parse_uchicago_finmath),
    ("UChicago", "MFE"):                        (None, parse_uchicago_finmath),
    ("University of Chicago", "Financial Mathematics"): (None, parse_uchicago_finmath),
}


def scrape_one(school: str, program: str, faculty_url: str,
               conn: sqlite3.Connection, dry_run: bool = False) -> int:
    """Scrape one program. Returns number of faculty records saved."""
    key = (school, program)

    # Paginated sites — handler fetches its own pages
    if key in PAGINATED:
        print(f"  → paginated handler")
        records = PAGINATED[key]()
        if not records:
            return 0
        if not dry_run:
            save_json(school, program, records)
            insert_db(school, program, faculty_url, records, conn)
        print(f"  ✓ {len(records)} faculty")
        return len(records)

    # Determine URL and parser
    url_override, parser_fn = PARSERS.get(key, (None, parse_generic))
    url = url_override or faculty_url

    html = fetch(url)
    if html is None:
        update_can_curl(school, program, 0, conn)
        return 0

    records = parser_fn(html, url)

    # Deduplicate by name
    seen: set[str] = set()
    records = [r for r in records
               if r["name"] and not (r["name"] in seen or seen.add(r["name"]))]

    if not dry_run:
        save_json(school, program, records)
        insert_db(school, program, url, records, conn)
    print(f"  ✓ {len(records)} faculty")
    return len(records)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--school",   help="Only run this school")
    ap.add_argument("--program",  help="Only run this program (requires --school)")
    ap.add_argument("--dry-run",  action="store_true",
                    help="Fetch and parse but don't write to DB or JSON")
    ap.add_argument("--skip-zero", action="store_true",
                    help="Skip rows where can_curl=0")
    args = ap.parse_args()

    conn = sqlite3.connect(DB_PATH)
    cur  = conn.cursor()

    query = "SELECT school, program, faculty_url, can_curl FROM applications"
    params: list = []
    if args.school:
        query += " WHERE school=?"
        params.append(args.school)
        if args.program:
            query += " AND program=?"
            params.append(args.program)
    query += " ORDER BY school, program"

    rows = cur.execute(query, params).fetchall()
    total_saved = 0

    for school, program, faculty_url, can_curl in rows:
        if args.skip_zero and can_curl == 0:
            print(f"[SKIP] {school} / {program}")
            continue
        if not faculty_url:
            print(f"[NO URL] {school} / {program}")
            continue

        print(f"\n[{school}] {program}")
        print(f"  url: {faculty_url}")
        try:
            n = scrape_one(school, program, faculty_url, conn, dry_run=args.dry_run)
            total_saved += n
        except Exception as e:
            print(f"  [EXCEPTION] {e}")
        time.sleep(DELAY)

    print(f"\n{'='*50}")
    print(f"Done. Total faculty records: {total_saved}")
    conn.close()


if __name__ == "__main__":
    main()
