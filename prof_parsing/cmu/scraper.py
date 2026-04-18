#!/usr/bin/env python3
"""CMU faculty scraper — CS (csd.cmu.edu, 6 pages) + MSCF"""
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
    r.raise_for_status()
    return r.text

# ── CS: csd.cmu.edu/people/faculty  (table rows, views-field-field-first-name)
def scrape_cs():
    base = "https://csd.cmu.edu"
    out, seen = [], set()
    for page in range(8):
        url  = f"{base}/people/faculty" + (f"?page={page}" if page else "")
        html = fetch(url)
        soup = BeautifulSoup(html, "lxml")
        cells = soup.select("td.views-field-field-first-name")
        if not cells: break
        for cell in cells:
            a = cell.find("a")
            if not a: continue
            # Name is "Last, First" — reformat to "First Last"
            raw = a.get_text(strip=True)
            parts = [p.strip() for p in raw.split(",")]
            name = " ".join(reversed(parts)) if len(parts) == 2 else raw
            if not name or name in seen: continue
            seen.add(name)
            # title is text node after <br> in same cell
            text_nodes = [t.strip() for t in cell.stripped_strings]
            title = text_nodes[1] if len(text_nodes) > 1 else ""
            out.append({"name": name, "title": title,
                        "profile_url": urljoin(base, a.get("href","")),
                        "program": "CS"})
        time.sleep(0.8)
    print(f"  CS: {len(out)}")
    return out

# ── MSCF: cmu.edu/mscf/people/faculty/  (div.filterable, .name + p title) ───
def scrape_mscf():
    url  = "https://www.cmu.edu/mscf/people/faculty/index.html"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    for card in soup.select("div.filterable"):
        name_tag = card.select_one(".name")
        if not name_tag: continue
        name = name_tag.get_text(strip=True)
        # name field may have extra whitespace from nested spans
        name = " ".join(name.split())
        if not name or name in seen or len(name.split()) < 2: continue
        seen.add(name)
        # title is first <p> after .name
        title = ""
        for p in card.find_all("p"):
            t = p.get_text(strip=True)
            if t and t != name:
                title = t; break
        a = card.find("a", href=True)
        profile = urljoin(url, a["href"]) if a else ""
        out.append({"name": name, "title": title, "profile_url": profile, "program": "MFE (MSCF)"})
    print(f"  MSCF: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} total to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school IN ('CMU','Carnegie Mellon')")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school, program, name, title, profile_url, source_url) VALUES (?,?,?,?,?,?)",
            ("CMU", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_cs() + scrape_mscf()
    save(results)
    write_db(results)
    print("done.")
