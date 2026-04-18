# Faculty Scraper Progress — 2026-04-16

## DB: quant_programs.db → faculty table

### Earlier session (cumulative rows up to last snapshot: 1034)
| School | Programs | Faculty rows | Status |
|--------|----------|-------------|--------|
| Cornell | CS + CFEM MFE | 156 | ✅ done |
| NYU Tandon | CS + FRE | 148 | ✅ done |
| CMU | CS + MSCF | 161 | ✅ done |
| MIT | CS (EECS) + MFin (Sloan) | 138 | ✅ done |
| Berkeley | CS (EECS) + Haas MFE | 133 | ✅ done |
| Columbia | CS + MAFN | 99 | ✅ done |
| Georgia Tech | CS (SCS) + QCF | 53 | ✅ done |
| Princeton | BCF/MFin | 41 | ✅ done |
| Harvard | CS (SEAS) | 27 | ✅ done |
| UChicago | Financial Mathematics | 21 | ✅ done |
| Oxford | Mathematical & Computational Finance | 20 | ✅ done |
| NYU Courant | MFE | 20 | ✅ done |
| Imperial | Mathematics & Finance | 17 | ✅ done |

### This session additions
| School | Program | Rows | Source strategy |
|--------|---------|-----:|-----------------|
| Stanford | Statistics | 42 | `statistics.stanford.edu/people/faculty`, `div.hb-card` |
| Yale | Statistics | 34 | `statistics.yale.edu/people/faculty`, `li.directory-listing-card` |
| Northwestern | CS | 102 | `mccormick.northwestern.edu/.../faculty`, `div.faculty` |
| Duke | Statistics | 40 | (replaces defunct Duke CS) |
| Penn | CS + Wharton Finance | 143 | - |
| UT Austin | CS + IROM (McCombs) | 208 | - |
| UCLA | CS | 81 | - |
| Brown | CS | 74 | - |
| UCSD | CS | 180 | - |
| Boston University | CS | 89 | - |
| Cambridge | Mathematics of Information | 684 | department-wide listing, broad tag |
| LSE | Financial Mathematics | 110 | - |
| **ETH Zurich** | **Quantitative Finance (D-MATH)** | **127** | `people.math.ethz.ch/` flat prof directory — regex Lastname, Firstname + `~username` href |
| **Ecole Polytechnique / Sorbonne** | **Probabilités et Finance (El Karoui)** | **17** | `lpsm.paris/equipes/mathfi/membres`, keep rows whose `Fonction` matches prof/directeur/chercheur; normalize "LAST First" → "First Last" |
| **Toronto** | **MMF (via Statistical Sciences)** | **94** | `statistics.utoronto.ca/people/directories/all-faculty?items_per_page=All`, `.views-row` — MMF site itself has no faculty page |
| **University of Washington** | **CS (Allen School)** | **94** | `cs.washington.edu/people/faculty-members/`, `.type-faculty` with 3 elementor blocks (name/title/areas) |
| **University of Washington** | **CFRM (MS CFRM)** | **19** | `depts.washington.edu/compfin/cfrmpeople/`, `.tmm_member` |
| **Baruch** | **MFE** | **31** | `mfe.baruch.cuny.edu/faculty/` (verify=False; self-signed cert), `<strong>` names inside `.post-content` |
| **Rutgers** | **MQF (Finance & Economics)** | **41** | A–Z `business.rutgers.edu/faculty-research/faculty-profiles/{letter}`, `.node--type-faculty`, area filter |
| **Stony Brook** | **MFE (AMS / Quant Finance)** | **32** | `stonybrook.edu/commcms/ams/people/`, `div.data` blocks (name \| title \| email \| View More) |
| **UCLA** | **MFE (Anderson Finance)** | **27** | `anderson.ucla.edu/faculty-and-research/faculty-directory`, filter `.card--person` to `/finance/` profile URLs |
| **UNC Charlotte** | **Mathematical Finance (Math & Stats)** | **87** | `math.charlotte.edu/people` + 12 more paginated pages, `.directory-item` with professor-keyword filter |
| **Boston University** | **MFE (MSMF, Questrom Finance)** | **54** | `bu.edu/questrom/faculty/academic-departments/finance/`, parse `data-profiles` JSON and filter `faculty-departments == 1171` |
| **UC Irvine** | **CS (Donald Bren ICS)** | **72** | `cs.ics.uci.edu/faculty/`, `.item--person` cards |
| **UC Santa Barbara** | **CS** | **44** | `cs.ucsb.edu/people/faculty`, `.views-row` pipe-split |

**DB total as of end-of-session: 3560 rows across 46 (school, program) pairs.**

---

## Blocked / deferred

| School | Reason | Notes |
|--------|--------|-------|
| Rice | Drupal profiles served via `profiles.rice.edu` respond HTTP 406 to all plain clients, even with browser headers | Would need Playwright/headless browser |
| UNC Chapel Hill CS | `cs.unc.edu/*` returns HTTP 403 from CDN regardless of headers | Same — needs headless browser |
| Michigan (CSE + LSA Math) | `cse.engin.umich.edu` and `lsa.umich.edu` return HTTP 403 (Akamai bot protection) | Same |
| UC Davis CS | `cs.ucdavis.edu` returns HTTP 403 (Cloudflare) | Same |
| UC Boulder CS | `colorado.edu/cs/faculty` and `/faculty-staff-directory` are server-rendered shells with no faculty data — directory loads via JS | Needs Playwright or an as-yet-unknown internal API |

---

## Still to write (lower priority, not yet attempted this session)

- SUNY Buffalo / generic SUNY CS + MFE (current `suny_cs`, `suny_mfe` dirs empty — unclear which campus they refer to)
- New-naming-convention duplicates — several programs already covered under short-name dirs (`berkeley` vs `berkeley_cs`+`berkeley_mfe`, etc.) have empty "long name" dirs. Cover later if a cross-referenceable canonical form is needed.

---

## Per-scraper pattern (unchanged)

Each school lives in `prof_parsing/{school}/scraper.py`:
- Fetches with `requests` + `BeautifulSoup/lxml`
- Writes to `{school}/faculty.json`
- Writes to `quant_programs.db` → `faculty` table (school, program, name, title, profile_url, source_url)
- Run: `uv run python3 prof_parsing/{school}/scraper.py`
- Debug: probe page structure with `Counter` on element classes, then target specific selectors

## DB schema

```sql
CREATE TABLE faculty (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  school TEXT, program TEXT, name TEXT, title TEXT,
  research TEXT, profile_url TEXT, email TEXT, source_url TEXT
);
```
