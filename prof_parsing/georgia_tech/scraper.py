#!/usr/bin/env python3
"""Georgia Tech faculty — CS (SCS) + QCF"""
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

# ── SCS CS ───────────────────────────────────────────────────────────────────
def scrape_cs():
    base = "https://scs.gatech.edu"
    out, seen = [], set()
    for page in range(10):
        url  = f"{base}/people/faculty" + (f"?page={page}" if page else "")
        html = fetch(url)
        soup = BeautifulSoup(html, "lxml")
        cards = soup.select("div.views-col")
        if not cards: break
        for card in cards:
            h = card.find("h4", class_="card-block__title")
            if not h: h = card.find(["h4","h3","h2"])
            if not h: continue
            name = h.get_text(strip=True)
            if not name or name in seen or len(name.split()) < 2: continue
            seen.add(name)
            subtitle = card.find(class_="card-block__subtitle")
            title = subtitle.get_text(strip=True) if subtitle else ""
            a = h.find("a") or card.find("a", href=True)
            out.append({"name": name, "title": title,
                        "profile_url": urljoin(base, a["href"]) if a else "",
                        "program": "CS"})
        # stop if no next page link
        if not soup.select("li.pager-next a, a[title='Go to next page'], a[rel='next']"):
            break
    print(f"  CS: {len(out)}")
    return out

# ── QCF ──────────────────────────────────────────────────────────────────────
def scrape_qcf():
    url  = "https://qcf.gatech.edu/faculty"
    html = fetch(url)
    soup = BeautifulSoup(html, "lxml")
    out, seen = [], set()
    for card in soup.select("div[class*='person'], article[class*='person'], "
                            "div[class*='views-row'], div[class*='faculty']"):
        heading = card.find(["h2","h3","h4","h5"])
        if not heading: continue
        name = heading.get_text(strip=True)
        if not name or name in seen or len(name.split()) < 2: continue
        seen.add(name)
        title = ""
        for p in card.find_all("p"):
            t = p.get_text(strip=True)
            if t and t != name: title = t; break
        a = card.find("a", href=True)
        out.append({"name": name, "title": title,
                    "profile_url": urljoin(url, a["href"]) if a else "",
                    "program": "QCF"})
    print(f"  QCF: {len(out)}")
    return out

def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  → saved {len(records)} to {OUT}")

def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school IN ('Georgia Tech','Georgia Institute of Technology')")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("Georgia Tech", r["program"], r["name"], r.get("title",""), r.get("profile_url",""), "")
        )
    conn.commit(); conn.close()
    print(f"  → DB updated")

if __name__ == "__main__":
    results = scrape_cs() + scrape_qcf()
    save(results)
    write_db(results)
    print("done.")
