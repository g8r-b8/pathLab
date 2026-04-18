#!/usr/bin/env python3
"""UT Austin faculty — CS + McCombs IROM.

CS: /people/faculty-researchers requires login; /people lists all 128
faculty-researchers in .views-row cards (single page, no pagination).
IROM: McCombs directory renders all 385 business-school faculty in
.utm-faculty__item cards; filter by the department label inside the card.
"""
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
    url = "https://www.cs.utexas.edu/people"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    rows = soup.select(".views-row")
    out, seen = [], set()
    for row in rows:
        a = row.find("a", href=lambda h: h and "/people/faculty-researchers/" in h)
        if not a:
            continue
        name = a.get_text(strip=True)
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        title_el = row.select_one(".views-field-field-contact-faculty-title .field-content")
        title = title_el.get_text(" ", strip=True) if title_el else ""
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(url, a["href"]),
                    "program": "CS", "source_url": "https://www.cs.utexas.edu/people/faculty-researchers"})
    print(f"  CS: {len(out)}")
    return out


def scrape_irom():
    url = ("https://www.mccombs.utexas.edu/faculty-and-research/faculty-directory/"
           "?department=information-risk-and-operations-management")
    r = requests.get(url, headers=HEADS, timeout=20)
    if r.status_code != 200 or len(r.text) < 5000:
        print(f"  IROM: skipped (status={r.status_code}, len={len(r.text)}; JS-only)")
        return []
    soup = BeautifulSoup(r.text, "lxml")
    items = soup.select(".utm-faculty__item")
    out, seen = [], set()
    for it in items:
        dept_el = it.select_one(".utm-faculty__department")
        dept = dept_el.get_text(" ", strip=True) if dept_el else ""
        if "Information, Risk" not in dept and "Operations Management" not in dept:
            continue
        name_el = it.select_one(".utm-faculty__name")
        title_el = it.select_one(".utm-faculty__title")
        a = it.find("a", href=True)
        name = name_el.get_text(" ", strip=True) if name_el else ""
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        out.append({
            "name": name,
            "title": title_el.get_text(" ", strip=True) if title_el else "",
            "profile_url": urljoin(url, a["href"]) if a else "",
            "program": "IROM (McCombs)", "source_url": url,
        })
    print(f"  IROM: {len(out)}")
    return out


def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")


def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='UT Austin'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("UT Austin", r["program"], r["name"], r.get("title", ""),
             r.get("profile_url", ""), r.get("source_url", ""))
        )
    conn.commit(); conn.close()
    print("  -> DB updated")


if __name__ == "__main__":
    results = scrape_cs() + scrape_irom()
    save(results)
    write_db(results)
    print("done.")
