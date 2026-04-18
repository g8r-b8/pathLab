# pathLab

An interactive research catalog and study tracker over ~52,000 academic papers from ~2,500 faculty across 35 quantitative-finance, CS, and statistics graduate programs. Built to answer "who's doing interesting work where, what should I actually read, and in what order."

| | |
|---|---:|
| Papers in catalog | 98,846 |
| Faculty fetched | 2,515 |
| Machine-curated as quant-finance | 2,379 |
| Field-classified | 88% |
| With abstracts | 55% |
| With free PDF link | 53% |
| Curated notable professors | 147 |
| Roadmap chapters | 10 |

## Tabs

- **Home** — roadmap-driven reading tracker. Auto-advances through the curriculum, gates papers behind the chapter's books / lectures, persists state in `localStorage`, and bundles a NotebookLM helper (opens the tool with the source URL pre-copied, detects the right source tab per URL type).
- **List** — full 22K-paper table with full-text search, field / school / citation / open-access / year filters, five sort modes, infinite scroll.
- **Roadmap** — 10-chapter quant-finance curriculum. Each chapter shows curated textbooks + free lecture courses (Shreve, Cochrane, MIT OCW 15.401 / 18.S096, Gatheral's volatility-surface PDF, etc.) followed by the most-cited papers on the topic from our catalog.
- **Professors** — 147 notable faculty ranked by a quant-relevance × citation score, filtered to clean name matches. Each card shows research areas, top papers, free PDFs, and ＋Add-to-queue.
- **Graph** — D3 force-directed network (lazy-loaded). Toggle `Papers / Faculty / Schools` as nodes, color-coded by field.

## Favorites model

Two distinct layers:

- **★ User favorites** — you click the star; stored per-browser.
- **🤖 Machine favorites** — 2,379 papers algorithmically scored as quant-finance relevant based on field, subfield, program, title keywords, and venue. Curated by `openalex/curate_quant_finance.py`.

Filter the list by either, both (union), or neither.

## Data pipeline

```
prof_parsing/{school}/scraper.py         # ~80 per-school faculty scrapers
        │   (BeautifulSoup + requests)
        ▼
  quant_programs.db · faculty table      (~3,556 unique faculty rows)
        │
        │   openalex/fetch_papers.py     (OpenAlex API, 8-worker polite pool)
        │     ↕ 429-limited → switches to snapshot path
        │
        │   openalex/snapshot_authors.py (S3 + DuckDB httpfs; all authors
        │                                 at our 35 institutions, 3.1M)
        │   openalex/reconcile_authors.py (fuzzy name match → author ids)
        │   openalex/snapshot_works.py    (S3 stream, explicit schema,
        │                                  inner-join against target authors)
        │   openalex/enrich_papers.py    (Semantic Scholar /paper/batch
        │                                 by DOI → abstract + fields_of_study)
        ▼
  quant_programs.db · papers table       (52K papers + abstracts + fields)
        │
        │   openalex/graph_builder_papers.py
        │   openalex/build_roadmap.py
        │   openalex/build_professors.py
        │   openalex/curate_quant_finance.py
        ▼
  infographic/public/data/*.json         (source of truth for the Svelte app)
```

The app never talks to the DB directly — it reads the pre-built JSONs. Regenerate them after new data lands and reload the page.

## Running the app

```bash
cd infographic
npm install
npm run dev
# → http://localhost:5180
```

## Regenerating data

```bash
# After new papers land in quant_programs.db:
uv run python3 openalex/graph_builder_papers.py
uv run python3 openalex/curate_quant_finance.py
uv run python3 openalex/build_roadmap.py
uv run python3 openalex/build_professors.py
cp openalex/graph_data/*.json infographic/public/data/
```

Each of the scripts above is independently idempotent. Re-running doesn't duplicate rows.

## DB schema

```sql
CREATE TABLE faculty (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  school TEXT, program TEXT, name TEXT, title TEXT,
  research TEXT, profile_url TEXT, email TEXT, source_url TEXT
);

CREATE TABLE faculty_openalex (
  faculty_name TEXT, school TEXT,
  openalex_author_id TEXT, openalex_display_name TEXT,
  works_count INTEGER, cited_by_count INTEGER,
  status TEXT,            -- 'ok' | 'ok_snapshot' | 'no_match'
  last_tried TEXT,
  PRIMARY KEY (faculty_name, school)
);

CREATE TABLE papers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  faculty_name TEXT, school TEXT,
  openalex_author_id TEXT, openalex_work_id TEXT,
  doi TEXT, title TEXT,
  publication_year INTEGER, venue TEXT,
  cited_by_count INTEGER,
  oa_url TEXT, landing_page_url TEXT,
  source_url TEXT,
  abstract TEXT,
  primary_field TEXT, primary_subfield TEXT, primary_topic TEXT,
  topics_json TEXT,
  UNIQUE(faculty_name, school, openalex_work_id)
);
```

## Tech stack

- **Backend data:** Python 3.12, `uv` for package management, `requests` + `BeautifulSoup/lxml` for scraping, `duckdb` for snapshot streaming over S3, SQLite for the catalog, Semantic Scholar + OpenAlex APIs.
- **Frontend:** Svelte 4 + Vite, `d3-force` for the graph, canvas rendering for the 20K-node layer (SVG was too heavy).

## Schools & programs covered (35)

Baruch MFE · Berkeley CS + Haas MFE · Boston University CS + MSMF · Brown CS · CMU CS + MSCF · Cambridge Mathematics of Information · Columbia CS + MAFN · Cornell CS + CFEM · Duke Statistics · ETH Zürich D-MATH · École Polytechnique / Sorbonne (El Karoui) · Georgia Tech CS + QCF · Harvard SEAS · Imperial College Math & Finance · LSE Financial Mathematics · MIT CS + MFin Sloan · NYU Courant MFE · NYU Tandon CS + FRE · Northwestern CS · Oxford Math & Computational Finance · Penn CS + Wharton Finance · Princeton BCF/MFin · Rutgers MQF · Stanford Statistics · Stony Brook AMS · Toronto MMF · UC Irvine CS · UC Santa Barbara CS · UCLA CS + Anderson MFE · UCSD CS · UChicago Financial Mathematics · UNC Charlotte Math & Stats · UT Austin CS + IROM · University of Washington CS + CFRM · Yale Statistics.

## License

Source code: MIT. Paper metadata (titles, abstracts, citations) is sourced from [OpenAlex](https://openalex.org) and [Semantic Scholar](https://www.semanticscholar.org) under their respective terms — this project just indexes and presents it.

## Acknowledgements

Built with Claude Code on an interactive session; scrapers, pipelines, and UI are all LLM-assisted. OpenAlex for the free bulk academic graph, Semantic Scholar for the paper-batch enrichment, NotebookLM for making the study flow tractable.
