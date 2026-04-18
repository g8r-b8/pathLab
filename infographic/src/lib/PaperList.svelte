<script>
  import { hovered, userFavorites, machineFavorites,
           filterUserFav, filterMachineFav,
           toggleUserFavorite,
           trackerItems, addToTracker } from './store.js';

  export let papers = [];
  export let schools = [];
  export let fieldsMeta = {};

  // Filter state (all simple reactive values — no reactive-assignment chains).
  let q = '';
  let field = '';
  let school = '';
  let minCites = 0;
  let onlyOA = false;
  let sort = 'cites_desc';
  let shown = 100;
  const PAGE = 100;

  $: userFav    = $userFavorites;
  $: machineFav = $machineFavorites;
  $: wantUser   = $filterUserFav;
  $: wantMach   = $filterMachineFav;
  $: tracked    = $trackerItems;

  function queueRow(p) {
    addToTracker({
      id: p.id,
      title: p.label,
      author: p.faculty,
      type: 'paper',
      url: p.oa_url || p.landing_page_url || '',
      source: p.school ? `${p.school}${p.venue ? ' · ' + p.venue : ''}` : p.venue || '',
    });
  }

  $: fields = Object.entries(fieldsMeta || {})
       .filter(([k]) => !k.startsWith('_'))
       .sort((a, b) => (b[1].papers || 0) - (a[1].papers || 0))
       .map(([name, meta]) => ({ name, color: meta.color, papers: meta.papers || 0 }));

  $: schoolsList = [...new Set((schools || []).map(s => s.label))].sort();

  $: filtered = filterSort(papers, q, field, school, minCites, onlyOA, sort,
                           wantUser, wantMach, userFav, machineFav);

  function filterSort(ps, q, field, school, minCites, onlyOA, sort,
                      wantUser, wantMach, userFav, machineFav) {
    if (!ps || !ps.length) return [];
    const needle = q.trim().toLowerCase();
    const anyFav = wantUser || wantMach;
    let out = [];
    for (const p of ps) {
      if (field  && p.field  !== field)  continue;
      if (school && p.school !== school) continue;
      if ((p.cites || 0) < minCites) continue;
      if (onlyOA && !p.oa_url) continue;
      if (anyFav) {
        const uMatch = wantUser && userFav.has(p.id);
        const mMatch = wantMach && (machineFav.has(p.id) || machineFav.has(p.work_id));
        if (!uMatch && !mMatch) continue;   // union: pass if either requested set matches
      }
      if (needle) {
        const hay = (p.label + ' ' + (p.faculty || '') + ' ' + (p.venue || '')).toLowerCase();
        if (!hay.includes(needle)) continue;
      }
      out.push(p);
    }
    const cmp = {
      cites_desc: (a, b) => (b.cites || 0) - (a.cites || 0),
      year_desc:  (a, b) => (b.year  || 0) - (a.year  || 0),
      year_asc:   (a, b) => (a.year  || 0) - (b.year  || 0),
      title_asc:  (a, b) => (a.label || '').localeCompare(b.label || ''),
      author_asc: (a, b) => (a.faculty || '').localeCompare(b.faculty || ''),
    }[sort];
    if (cmp) out.sort(cmp);
    return out;
  }

  // Reset shown count whenever filters change.
  $: q, field, school, minCites, onlyOA, sort, wantUser, wantMach, shown = PAGE;

  function loadMore() { shown = Math.min(shown + PAGE, filtered.length); }
  function clearFilters() {
    q = ''; field = ''; school = ''; minCites = 0; onlyOA = false;
  }

  function onScroll(e) {
    const t = e.target;
    if (t.scrollTop + t.clientHeight >= t.scrollHeight - 400) loadMore();
  }
</script>

<div class="list-root">
  <div class="filters">
    <input class="search" bind:value={q} placeholder="search by title, author, venue…" />
    <select bind:value={field}>
      <option value="">all fields</option>
      {#each fields as f}
        <option value={f.name}>{f.name} ({f.papers.toLocaleString()})</option>
      {/each}
    </select>
    <select bind:value={school}>
      <option value="">all schools</option>
      {#each schoolsList as s}
        <option value={s}>{s}</option>
      {/each}
    </select>
    <label>
      min cites
      <input type="number" min="0" bind:value={minCites} class="narrow" />
    </label>
    <label>
      <input type="checkbox" bind:checked={onlyOA} /> open access only
    </label>
    <select bind:value={sort}>
      <option value="cites_desc">most cited</option>
      <option value="year_desc">newest</option>
      <option value="year_asc">oldest</option>
      <option value="title_asc">title A→Z</option>
      <option value="author_asc">author A→Z</option>
    </select>
    <button class="toggle" class:on={$filterUserFav}
            on:click={() => filterUserFav.update(v => !v)}
            title="filter to your favorites">
      ★ Mine ({userFav.size})
    </button>
    <button class="toggle" class:on={$filterMachineFav}
            on:click={() => filterMachineFav.update(v => !v)}
            title="filter to machine-curated (quant finance relevant)">
      🤖 Curated ({machineFav.size})
    </button>
    <button on:click={clearFilters}>clear</button>
  </div>

  <p class="meta">
    showing {Math.min(shown, filtered.length).toLocaleString()} of {filtered.length.toLocaleString()} papers
    {filtered.length !== papers.length ? ` (filtered from ${papers.length.toLocaleString()})` : ''}
    <span class="fav-summary">
      · <span class="user-tag">★ {userFav.size.toLocaleString()} yours</span>
      · <span class="bot-tag">🤖 {machineFav.size.toLocaleString()} curated</span>
    </span>
  </p>

  <div class="scroller" on:scroll={onScroll}>
    <table>
      <thead>
        <tr>
          <th class="col-fav" title="your favorite">★</th>
          <th class="col-fav" title="machine-curated (quant finance)">🤖</th>
          <th class="col-title">title</th>
          <th class="col-author">author</th>
          <th class="col-school">school</th>
          <th class="col-field">field</th>
          <th class="n col-year">year</th>
          <th class="n col-cites">cites</th>
          <th class="col-actions"></th>
        </tr>
      </thead>
      <tbody>
        {#each filtered.slice(0, shown) as p (p.id)}
          <tr on:mouseenter={() => hovered.set(p)}
              on:mouseleave={() => hovered.set(null)}>
            <td class="fav">
              <button class="star"
                      class:on={userFav.has(p.id)}
                      on:click={() => toggleUserFavorite(p.id)}
                      title={userFav.has(p.id) ? 'remove from your favorites' : 'add to your favorites'}>★</button>
            </td>
            <td class="fav bot-col">
              {#if machineFav.has(p.id) || machineFav.has(p.work_id)}
                <span class="bot" title="machine-curated as quant-finance relevant">🤖</span>
              {/if}
            </td>
            <td class="title">
              {#if p.landing_page_url}
                <a href={p.landing_page_url} target="_blank" rel="noopener">{p.label || '(untitled)'}</a>
              {:else}
                {p.label || '(untitled)'}
              {/if}
              {#if p.venue}<span class="venue">{p.venue}</span>{/if}
            </td>
            <td>{p.faculty || ''}</td>
            <td>{p.school || ''}</td>
            <td>
              <span class="chip" style="--c: {p.color || '#555'}">
                <span class="sw"></span>{p.field || ''}
              </span>
            </td>
            <td class="n">{p.year || ''}</td>
            <td class="n">{(p.cites || 0).toLocaleString()}</td>
            <td class="actions">
              {#if p.oa_url}
                <a href={p.oa_url} target="_blank" rel="noopener">PDF</a>
              {/if}
              <button class="queue" disabled={tracked.has(p.id)}
                      on:click={() => queueRow(p)}
                      title="Add to your Home queue">
                {tracked.has(p.id) ? '✓' : '＋'}
              </button>
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
    {#if filtered.length === 0}
      <p class="empty">no papers match those filters</p>
    {/if}
  </div>
</div>

<style>
  .list-root { height: 100%; display: flex; flex-direction: column;
               padding: .8rem 1rem; box-sizing: border-box; }
  .filters { display: flex; flex-wrap: wrap; gap: .6rem .8rem;
             align-items: center; padding-bottom: .5rem; }
  .search { flex: 1; min-width: 240px;
            padding: .5rem .7rem; background: #10141f;
            border: 1px solid #2a3350; border-radius: 6px;
            color: inherit; font-size: 13px; }
  select, input[type=number] {
    padding: .35rem .5rem; background: #10141f;
    border: 1px solid #2a3350; border-radius: 4px;
    color: inherit; font-size: 12px;
  }
  input[type=number].narrow { width: 5em; }
  label { font-size: 12px; display: inline-flex; align-items: center; gap: .3rem;
          opacity: .85; }
  button { padding: .35rem .7rem; background: #1a2132;
           border: 1px solid #2a3350; border-radius: 4px;
           color: inherit; cursor: pointer; font-size: 12px; }
  button:hover { background: #222b42; }
  .meta { font-size: 11px; opacity: .6; margin: 0 0 .4rem; }

  .scroller { flex: 1; overflow-y: auto; border-top: 1px solid #222838;
              min-height: 0; }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th { text-align: left; padding: .55rem .6rem; background: #0e1320;
       border-bottom: 1px solid #222838; position: sticky; top: 0;
       font-weight: 500; text-transform: uppercase; letter-spacing: .06em;
       font-size: 10.5px; opacity: .75; z-index: 1; }
  th.n, td.n { text-align: right; }
  td { padding: .5rem .6rem; border-bottom: 1px solid #141a28; vertical-align: top; }
  tr:hover td { background: #121a2a; }
  td.title { max-width: 38vw; overflow: hidden; text-overflow: ellipsis;
             white-space: nowrap; }
  td.title a { color: #aee; text-decoration: none; }
  td.title a:hover { text-decoration: underline; }
  .venue { display: block; font-size: 10.5px; opacity: .55;
           white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .chip { display: inline-flex; align-items: center; gap: 4px;
          padding: 2px 6px; font-size: 10.5px; border-radius: 10px;
          background: #10141f; border: 1px solid #20273a; white-space: nowrap; }
  .sw { width: 8px; height: 8px; border-radius: 50%; background: var(--c, #555); }
  td.actions { white-space: nowrap; }
  td.actions a { color: #7cc; text-decoration: none; font-size: 11px;
                 padding: 2px 6px; border: 1px solid #2a3350; border-radius: 3px;
                 margin-right: 3px; }
  td.actions a:hover { background: #1a2132; }
  .queue { background: #1a2132; border: 1px solid #2a3350;
           color: inherit; cursor: pointer; font-size: 11px;
           padding: 2px 7px; border-radius: 3px; }
  .queue:hover:not(:disabled) { background: #222b42; }
  .queue:disabled { opacity: .6; cursor: default; color: #8ee0a4; border-color: #2a4a30; }
  .empty { text-align: center; opacity: .5; padding: 3rem; }

  td.fav { white-space: nowrap; padding-right: .3rem; width: 1%; }
  td.bot-col { text-align: center; padding-left: 0; padding-right: .5rem; }
  .star { background: transparent; border: none; padding: 2px 4px;
          color: #555c6a; font-size: 15px; cursor: pointer; line-height: 1; }
  .star:hover { color: #c8b060; }
  .star.on { color: #ffc94a; text-shadow: 0 0 6px rgba(255,201,74,.4); }
  .bot { font-size: 13px; opacity: .9; }
  th.col-fav { width: 1%; text-align: center; padding: .55rem .3rem;
               font-size: 13px; opacity: .8; }

  .toggle { padding: .35rem .7rem; background: #10141f;
            border: 1px solid #2a3350; border-radius: 14px;
            color: inherit; cursor: pointer; font-size: 12px; }
  .toggle:hover { background: #1a2132; }
  .toggle.on { background: #2a3350; border-color: #4a5a80;
               color: #fff; box-shadow: 0 0 0 1px rgba(255,255,255,.08); }

  .fav-summary { opacity: .75; }
  .user-tag { color: #ffc94a; }
  .bot-tag  { color: #7ec4ff; }
</style>
