<script>
  import { onMount } from 'svelte';
  import { userFavorites, machineFavorites, toggleUserFavorite,
           trackerItems, addToTracker } from './store.js';

  let profs = [];
  let err = null;
  let q = '';
  let schoolFilter = '';
  let sort = 'score';

  onMount(async () => {
    try {
      const r = await fetch('/data/professors.json');
      if (!r.ok) throw new Error(`professors ${r.status}`);
      profs = await r.json();
    } catch (e) { err = e.message; }
  });

  $: schools = [...new Set(profs.map(p => p.school))].sort();

  $: filtered = (() => {
    const needle = q.trim().toLowerCase();
    let out = profs.filter(p => {
      if (schoolFilter && p.school !== schoolFilter) return false;
      if (needle) {
        const hay = (p.name + ' ' + (p.program || '') + ' ' +
                     p.top_fields.map(f => f.name).join(' ')).toLowerCase();
        if (!hay.includes(needle)) return false;
      }
      return true;
    });
    const cmp = {
      score:  (a, b) => b.score - a.score,
      cites:  (a, b) => b.cites - a.cites,
      quant:  (a, b) => b.quant_papers - a.quant_papers,
      works:  (a, b) => b.works - a.works,
      name:   (a, b) => a.name.localeCompare(b.name),
    }[sort];
    out.sort(cmp);
    return out;
  })();

  $: userFav    = $userFavorites;
  $: machineFav = $machineFavorites;
  $: tracked    = $trackerItems;

  function queuePaper(p, profName, profSchool) {
    addToTracker({
      id: p.id,
      title: p.title,
      author: profName,
      type: 'paper',
      url: p.oa_url || p.landing_page_url || '',
      source: profSchool + (p.venue ? ' · ' + p.venue : ''),
    });
  }
</script>

<div class="profs-root">
  {#if err}
    <div class="err">error: {err}</div>
  {:else if !profs.length}
    <div class="loading">loading professors…</div>
  {:else}
    <header>
      <div class="hdr-top">
        <h1>Notable faculty · quant-finance pipeline</h1>
        <p class="meta">
          {profs.length} professors, ranked by quant-relevance × citation impact ·
          filtered to real OpenAlex name matches · top papers per prof linked
        </p>
      </div>

      <div class="filters">
        <input class="search" bind:value={q} placeholder="search by name / program / field…" />
        <select bind:value={schoolFilter}>
          <option value="">all schools</option>
          {#each schools as s}<option value={s}>{s}</option>{/each}
        </select>
        <select bind:value={sort}>
          <option value="score">sort: quant-relevance score</option>
          <option value="cites">sort: total citations</option>
          <option value="quant">sort: quant-favorited papers</option>
          <option value="works">sort: works count</option>
          <option value="name">sort: name A→Z</option>
        </select>
      </div>
      <p class="count">{filtered.length} shown</p>
    </header>

    <div class="cards">
      {#each filtered as prof (prof.name + prof.school)}
        <article class="prof-card">
          <div class="prof-head">
            <div class="prof-id">
              <h2>{prof.name}</h2>
              <div class="aff">
                <span class="school">{prof.school}</span>
                {#if prof.program} · <span class="prog">{prof.program}</span>{/if}
              </div>
            </div>
            <div class="prof-stats">
              <div class="stat">
                <div class="v">{prof.cites.toLocaleString()}</div>
                <div class="l">citations</div>
              </div>
              <div class="stat">
                <div class="v">{prof.works.toLocaleString()}</div>
                <div class="l">works</div>
              </div>
              <div class="stat highlight">
                <div class="v">{prof.quant_papers}</div>
                <div class="l">🤖 quant-relevant</div>
              </div>
            </div>
          </div>

          <div class="fields">
            <span class="sub-hdr">Research areas</span>
            {#each prof.top_fields as f}
              <span class="field-chip">{f.name} <b>{f.papers}</b></span>
            {/each}
          </div>

          <div class="papers">
            <span class="sub-hdr">Top papers</span>
            <ol>
              {#each prof.top_papers as p (p.id)}
                <li>
                  <div class="p-title">
                    {#if p.landing_page_url}
                      <a href={p.landing_page_url} target="_blank" rel="noopener">{p.title}</a>
                    {:else}
                      <span>{p.title}</span>
                    {/if}
                    {#if p.machine_fav}
                      <span class="mf" title="machine-curated as quant finance relevant">🤖</span>
                    {/if}
                    <button class="star" class:on={userFav.has(p.id)}
                            on:click={() => toggleUserFavorite(p.id)}
                            title={userFav.has(p.id) ? 'remove favorite' : 'add to your favorites'}>★</button>
                  </div>
                  <div class="p-meta">
                    {#if p.year}{p.year} · {/if}
                    <b>{(p.cites || 0).toLocaleString()}</b> cites
                    {#if p.venue} · <i>{p.venue}</i>{/if}
                    {#if p.field} · <span class="f">{p.field}</span>{/if}
                  </div>
                  <div class="p-actions">
                    {#if p.oa_url}
                      <a class="pdf" href={p.oa_url} target="_blank" rel="noopener">open PDF ↗</a>
                    {/if}
                    <button class="add" disabled={tracked.has(p.id)}
                            on:click={() => queuePaper(p, prof.name, prof.school)}>
                      {tracked.has(p.id) ? '✓ tracked' : '＋ Add to queue'}
                    </button>
                  </div>
                </li>
              {/each}
            </ol>
          </div>
        </article>
      {/each}
    </div>
  {/if}
</div>

<style>
  .profs-root { height: 100%; overflow-y: auto; padding: 1.2rem 1.5rem; }
  header { margin-bottom: 1.2rem; }
  .hdr-top h1 { font-size: 20px; margin-bottom: .2rem; }
  .meta { font-size: 12px; opacity: .6; margin: 0 0 1rem; max-width: 78ch;
          line-height: 1.5; }

  .filters { display: flex; gap: .6rem; flex-wrap: wrap; align-items: center; }
  .search { flex: 1; min-width: 240px;
            padding: .5rem .7rem; background: #10141f;
            border: 1px solid #2a3350; border-radius: 6px;
            color: inherit; font-size: 13px; }
  select { padding: .35rem .5rem; background: #10141f;
           border: 1px solid #2a3350; border-radius: 4px;
           color: inherit; font-size: 12px; }
  .count { font-size: 11px; opacity: .6; margin: .5rem 0 0; }

  .cards { display: grid; gap: 1rem;
           grid-template-columns: repeat(auto-fill, minmax(520px, 1fr)); }
  .prof-card { background: #10141f; border: 1px solid #1e2535;
               border-radius: 10px; padding: 1rem 1.2rem; }
  .prof-head { display: flex; justify-content: space-between;
               gap: 1rem; margin-bottom: .8rem;
               border-bottom: 1px solid #1e2535; padding-bottom: .8rem; }
  .prof-id h2 { font-size: 16px; margin: 0 0 .2rem; }
  .aff { font-size: 11.5px; opacity: .72; line-height: 1.4; }
  .aff .school { color: #cfeafd; font-weight: 500; }
  .aff .prog { opacity: .75; }

  .prof-stats { display: flex; gap: .9rem; text-align: right;
                flex: 0 0 auto; }
  .stat .v { font-size: 17px; font-weight: 600;
             font-variant-numeric: tabular-nums; color: #cfeafd; }
  .stat .l { font-size: 9.5px; opacity: .6; text-transform: uppercase;
             letter-spacing: .07em; }
  .stat.highlight .v { color: #7ec4ff; }

  .sub-hdr { font-size: 10px; text-transform: uppercase;
             letter-spacing: .1em; opacity: .5; margin-right: .4rem; }

  .fields { margin: .5rem 0 .8rem; font-size: 11.5px; }
  .field-chip { display: inline-block; background: #161c2a;
                border: 1px solid #20273a; padding: 2px 8px;
                margin: 0 4px 4px 0; border-radius: 10px; font-size: 11px; }
  .field-chip b { color: #cfeafd; font-weight: 500; margin-left: 3px; }

  .papers ol { list-style: none; padding: 0; margin: .3rem 0 0; counter-reset: p; }
  .papers li { padding: .5rem 0; border-bottom: 1px dashed #141a28;
               counter-increment: p; position: relative;
               padding-left: 1.8rem; }
  .papers li:last-child { border-bottom: none; }
  .papers li::before { content: counter(p); position: absolute; left: 0;
                       top: 6px; font-size: 20px; font-weight: 600; opacity: .2; }
  .p-title { display: flex; align-items: baseline; gap: .4rem; }
  .p-title a, .p-title span:first-child {
    color: #cfeafd; font-size: 13px; font-weight: 500;
    text-decoration: none; flex: 1; }
  .p-title a:hover { text-decoration: underline; }
  .mf { font-size: 12px; opacity: .9; }
  .star { background: transparent; border: none; color: #555c6a;
          font-size: 14px; cursor: pointer; padding: 0 2px; line-height: 1; }
  .star:hover { color: #c8b060; }
  .star.on { color: #ffc94a; }
  .p-meta { font-size: 11px; opacity: .7; margin-top: 3px; }
  .p-meta b { color: #cfeafd; font-weight: 500; }
  .p-meta .f { color: #9cd6c0; }
  .p-meta i { color: #a7bcd4; font-style: normal; }
  .p-actions { display: flex; gap: .4rem; margin-top: 5px; }
  .pdf, .add { font-size: 10.5px; padding: 2px 7px;
               background: #1a2132; border: 1px solid #2a3350;
               border-radius: 3px; color: inherit; text-decoration: none;
               cursor: pointer; }
  .pdf:hover, .add:hover:not(:disabled) { background: #222b42; }
  .pdf { color: #7cc; }
  .add:disabled { opacity: .5; cursor: default;
                  color: #8ee0a4; border-color: #2a4a30; }

  .loading, .err { display: grid; place-items: center; height: 100%;
                   opacity: .6; font-size: 14px; }
  .err { color: #f88; }
</style>
