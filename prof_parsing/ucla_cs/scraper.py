#!/usr/bin/env python3
"""UCLA faculty — CS (Samueli AJAX).

The CS faculty page at https://www.cs.ucla.edu/people/faculty/ redirects to
samueli.ucla.edu/search-faculty/#cs and the directory is rendered via AJAX
against the seas-people plugin at /wp-admin/admin-ajax.php. We POST the
load_seas_search_results action with the full role-dept category list and
department=cs to get all CS faculty cards server-side.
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

AJAX   = "https://samueli.ucla.edu/wp-admin/admin-ajax.php"
SOURCE = "https://www.cs.ucla.edu/people/faculty/"

# From data-category on #sp_search_button on the Samueli search-faculty page.
CATEGORY = ",".join([
    f"{role}-{d}" for role in (
        "chair", "vice-chair", "ieo", "core", "in-residence", "joint",
        "affiliate", "adjunct", "emeriti", "lecturer",
    ) for d in ("be", "cbe", "cee", "cs", "ece", "mae", "mse")
])


def scrape_cs():
    # primary: samueli ajax POST (since www.cs.ucla.edu/people/faculty/ is a
    # Divi page that redirects to Samueli and renders via JS client-side).
    r = requests.post(
        AJAX,
        data={
            "action": "load_seas_search_results",
            "category": CATEGORY,
            "department": "cs",
            "search_key": "",
        },
        headers=HEADS,
        timeout=20,
    )
    if r.status_code != 200 or len(r.text) < 500:
        # fallback probe: samueli/search-faculty#cs hash page (JS-only)
        r2 = requests.get("https://samueli.ucla.edu/search-faculty/", headers=HEADS, timeout=20)
        print(f"  CS: ajax failed ({r.status_code}); samueli page {r2.status_code} (JS-only). skipping.")
        return []
    soup = BeautifulSoup(r.text, "lxml")
    cards = soup.select("article.card")
    out, seen = [], set()
    for c in cards:
        title_el = c.select_one(".people-title") or c.find("h4")
        a = title_el.find("a", href=True) if title_el else c.find("a", href=True)
        name = (title_el.get_text(strip=True) if title_el else (a.get_text(strip=True) if a else ""))
        if not name or len(name.split()) < 2 or name in seen:
            continue
        seen.add(name)
        # Title is under the card description (role line); grab first <p> line
        title = ""
        desc = c.select_one(".card_description")
        if desc:
            for p in desc.find_all(["p", "div"]):
                t = p.get_text(" ", strip=True)
                if t and name not in t:
                    title = t.split("\n")[0][:200]
                    break
        out.append({
            "name": name, "title": title,
            "profile_url": urljoin(AJAX, a["href"]) if a else "",
            "program": "CS", "source_url": SOURCE,
        })
    print(f"  CS: {len(out)}")
    return out


def save(records):
    OUT.write_text(json.dumps(records, indent=2))
    print(f"  -> saved {len(records)} to {OUT}")


def write_db(records):
    conn = sqlite3.connect(DB)
    conn.execute("DELETE FROM faculty WHERE school='UCLA'")
    for r in records:
        conn.execute(
            "INSERT INTO faculty (school,program,name,title,profile_url,source_url) VALUES (?,?,?,?,?,?)",
            ("UCLA", r["program"], r["name"], r.get("title", ""),
             r.get("profile_url", ""), r.get("source_url", ""))
        )
    conn.commit(); conn.close()
    print("  -> DB updated")


if __name__ == "__main__":
    results = scrape_cs()
    save(results)
    write_db(results)
    print("done.")
