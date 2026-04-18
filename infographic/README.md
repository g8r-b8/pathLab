# pathLab infographic

Interactive force-directed graph over the faculty/paper dataset in `../quant_programs.db`.

## Run

```bash
cd infographic
npm install
npm run dev
# opens at http://localhost:5180
```

## Regenerate data

Data in `public/data/` comes from `openalex/graph_builder.py`. Re-run it after
new papers land in the SQLite DB:

```bash
cd ..
uv run python3 openalex/graph_builder.py
cp openalex/graph_data/*.json infographic/public/data/
```

## Interaction

- **Sidebar toggles** — turn node classes (schools, fields, programs, faculty) on/off.
- **Force sliders** — each factor (school↔field, faculty↔field, school↔school
  similarity, etc.) has an on/off + a weight slider. Mix forces live.
- **Click** a node — adds to selection; the "pull together" force draws the
  selection into a cluster (strength slider controls how hard).
- **Shift-click** a node — pins it in place. Shift-click again to release.
- **Drag** — repositions a node; becomes pinned if already pinned.
- **Mouse wheel** — zoom. Drag the background to pan.

## Dropping into an existing Svelte project

The interesting files are in `src/lib/`:

- `store.js` — Svelte stores for all interactive state
- `data.js` — JSON loader
- `simulation.js` — D3 force config + color/size helpers
- `Graph.svelte` — SVG + force loop
- `ControlPanel.svelte` — sidebar UI

Copy them into your project and adjust paths (Vite's `/data/*.json` convention;
in SvelteKit, put JSONs under `static/data/` — same URL).
