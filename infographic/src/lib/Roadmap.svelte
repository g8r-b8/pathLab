<script>
  import { onMount } from 'svelte';
  import { userFavorites, machineFavorites, toggleUserFavorite,
           trackerItems, addToTracker } from './store.js';

  let chapters = [];
  let resources = {};   // { chapter_key: [ { type, title, author, url, note, free } ] }
  let err = null;
  let active = 0;  // selected chapter index

  onMount(async () => {
    try {
      const [rChapters, rRes] = await Promise.all([
        fetch('/data/roadmap.json'),
        fetch('/data/chapter_resources.json'),
      ]);
      if (!rChapters.ok) throw new Error(`roadmap ${rChapters.status}`);
      chapters = await rChapters.json();
      if (rRes.ok) resources = await rRes.json();
    } catch (e) { err = e.message; }
  });

  function resIcon(type) {
    return {
      textbook: '📘',
      course:   '🎓',
      lecture:  '🎥',
      notes:    '📝',
    }[type] || '🔗';
  }

  $: userFav    = $userFavorites;
  $: machineFav = $machineFavorites;
  $: tracked    = $trackerItems;

  function addPaper(p) {
    addToTracker({
      id: p.id,
      title: p.title,
      author: p.faculty,
      type: 'paper',
      url: p.oa_url || p.landing_page_url || '',
      source: p.school ? `${p.school}${p.venue ? ' · ' + p.venue : ''}` : p.venue || '',
    });
  }

  function addResource(ch, r) {
    addToTracker({
      id: `res::${ch.key}::${r.url}`,
      title: r.title,
      author: r.author,
      type: r.type,
      url: r.url,
      source: ch.title,
    });
  }

  function levelTint(level) {
    return {
      intro: '#6ec36a',
      intermediate: '#ffa24a',
      advanced: '#e26868',
    }[level] || '#aaa';
  }
</script>

<div class="roadmap">
  {#if err}
    <div class="err">error: {err}</div>
  {:else if !chapters.length}
    <div class="loading">building roadmap…</div>
  {:else}
    <nav class="chapters">
      <h2>quant finance roadmap</h2>
      <p class="meta">
        {chapters.length} chapters · {chapters.reduce((s, c) => s + c.papers.length, 0)} papers ·
        seed selection by the curator
      </p>
      {#each chapters as ch, i}
        <button class="chapter-tab" class:on={active === i}
                on:click={() => active = i}>
          <div class="num">{String(i + 1).padStart(2, '0')}</div>
          <div class="info">
            <div class="t">{ch.title}</div>
            <div class="level" style="color: {levelTint(ch.level)}">{ch.level}</div>
          </div>
        </button>
      {/each}
    </nav>

    <section class="chapter-body">
      <header>
        <div class="header-top">
          <span class="chip" style="color: {levelTint(chapters[active].level)};
                                     border-color: {levelTint(chapters[active].level)}">
            {chapters[active].level}
          </span>
          <h1>{chapters[active].title}</h1>
        </div>
        <p class="summary">{chapters[active].summary}</p>
      </header>

      {#if resources[chapters[active].key]?.length}
        <section class="resources">
          <h3>Textbooks &amp; Lectures</h3>
          <ul>
            {#each resources[chapters[active].key] as r}
              {@const rid = `res::${chapters[active].key}::${r.url}`}
              <li>
                <span class="rtype">{resIcon(r.type)}</span>
                <div class="rbody">
                  <a href={r.url} target="_blank" rel="noopener" class="rtitle">{r.title}</a>
                  <span class="rauthor"> — {r.author}</span>
                  <span class="rtag" class:free={r.free}>{r.free ? 'free' : 'paid'}</span>
                  <button class="add" disabled={tracked.has(rid)}
                          on:click={() => addResource(chapters[active], r)}
                          title="Add to your Home queue">
                    {tracked.has(rid) ? '✓ tracked' : '＋ Add'}
                  </button>
                  {#if r.note}<div class="rnote">{r.note}</div>{/if}
                </div>
              </li>
            {/each}
          </ul>
        </section>
        <h3 class="papers-hdr">Key papers</h3>
      {/if}

      <ol class="papers">
        {#each chapters[active].papers as p, i (p.id)}
          <li>
            <div class="rank">{i + 1}</div>
            <div class="paper">
              <div class="paper-head">
                {#if p.landing_page_url}
                  <a class="title" href={p.landing_page_url} target="_blank" rel="noopener">{p.title}</a>
                {:else}
                  <span class="title">{p.title}</span>
                {/if}
                <button class="star" class:on={userFav.has(p.id)}
                        on:click={() => toggleUserFavorite(p.id)}
                        title={userFav.has(p.id) ? 'remove favorite' : 'add to your favorites'}>★</button>
                {#if machineFav.has(p.id) || machineFav.has(p.work_id)}
                  <span class="bot" title="machine-curated">🤖</span>
                {/if}
              </div>
              <div class="paper-meta">
                {p.faculty} · {p.school}
                {#if p.year} · {p.year}{/if}
                {#if p.cites != null} · <b>{p.cites.toLocaleString()}</b> cites{/if}
                {#if p.venue} · <i class="v">{p.venue}</i>{/if}
              </div>
              <div class="paper-actions">
                {#if p.oa_url}
                  <a class="pdf" href={p.oa_url} target="_blank" rel="noopener">open PDF ↗</a>
                {/if}
                <button class="add" disabled={tracked.has(p.id)}
                        on:click={() => addPaper(p)}
                        title="Add to your Home queue">
                  {tracked.has(p.id) ? '✓ tracked' : '＋ Add to queue'}
                </button>
              </div>
            </div>
          </li>
        {/each}
      </ol>
    </section>
  {/if}
</div>

<style>
  .roadmap { display: flex; height: 100%; overflow: hidden; }

  nav.chapters { flex: 0 0 280px;
                 border-right: 1px solid #222838;
                 overflow-y: auto; padding: 1rem .6rem; }
  nav.chapters h2 { font-size: 14px; text-transform: uppercase;
                    letter-spacing: .08em; opacity: .8;
                    margin: .2rem .6rem .3rem; }
  nav.chapters .meta { font-size: 11px; opacity: .55;
                       margin: 0 .6rem 1rem; }

  .chapter-tab { width: 100%; display: flex; gap: .5rem;
                 align-items: flex-start;
                 padding: .55rem .6rem; margin-bottom: 2px;
                 background: transparent; border: 1px solid transparent;
                 border-radius: 6px; cursor: pointer; text-align: left;
                 color: inherit; }
  .chapter-tab:hover { background: #141a28; }
  .chapter-tab.on { background: #1a2132; border-color: #2a3350; }
  .num { font-size: 11px; opacity: .55; margin-top: 2px;
         font-variant-numeric: tabular-nums; }
  .info .t { font-size: 12.5px; line-height: 1.3; }
  .info .level { font-size: 10px; text-transform: uppercase;
                 letter-spacing: .06em; margin-top: 2px; }

  .chapter-body { flex: 1; overflow-y: auto; padding: 1.5rem 2rem; max-width: 900px; }
  .chapter-body header { margin-bottom: 1.5rem;
                         border-bottom: 1px solid #1e2535;
                         padding-bottom: 1rem; }
  .header-top { display: flex; align-items: center; gap: .8rem;
                margin-bottom: .4rem; }
  .chip { font-size: 10px; text-transform: uppercase; letter-spacing: .08em;
          padding: 2px 8px; border: 1px solid; border-radius: 10px; }
  .chapter-body h1 { font-size: 20px; font-weight: 600; margin: 0; }
  .summary { font-size: 13px; opacity: .75; margin: 0;
             max-width: 65ch; }

  ol.papers { list-style: none; margin: 0; padding: 0; }
  ol.papers li { display: flex; gap: 1rem; padding: .9rem 0;
                 border-bottom: 1px solid #141a28; }
  .rank { flex: 0 0 2.2rem; font-variant-numeric: tabular-nums;
          font-size: 28px; font-weight: 600; opacity: .25;
          line-height: 1; padding-top: 2px; }
  .paper { flex: 1; min-width: 0; }
  .paper-head { display: flex; align-items: flex-start; gap: .5rem; }
  .title { font-size: 14px; font-weight: 500; flex: 1;
           color: #cfeafd; text-decoration: none; }
  a.title:hover { text-decoration: underline; }
  .star { background: transparent; border: none; color: #555c6a;
          font-size: 16px; cursor: pointer; padding: 0 3px; line-height: 1; }
  .star:hover { color: #c8b060; }
  .star.on { color: #ffc94a; text-shadow: 0 0 6px rgba(255,201,74,.4); }
  .bot { font-size: 13px; opacity: .9; }
  .paper-meta { font-size: 11.5px; opacity: .7; margin-top: 4px;
                line-height: 1.45; }
  .paper-meta b { color: #cfeafd; font-weight: 500; }
  .v { color: #9cd6c0; font-style: normal; }
  a.pdf { color: #7cc; font-size: 11px; text-decoration: none;
          padding: 2px 7px; border: 1px solid #2a3350; border-radius: 3px; }
  a.pdf:hover { background: #1a2132; }
  .paper-actions { display: flex; gap: .4rem; margin-top: 5px; align-items: center; }
  .add { background: #1a2132; border: 1px solid #2a3350;
         color: inherit; cursor: pointer;
         font-size: 11px; padding: 2px 8px; border-radius: 3px; }
  .add:hover:not(:disabled) { background: #222b42; }
  .add:disabled { opacity: .5; cursor: default; color: #8ee0a4; border-color: #2a4a30; }
  .resources .add { margin-left: .4rem; padding: 1px 7px; font-size: 10.5px; }

  .loading, .err { display: grid; place-items: center; height: 100%;
                   opacity: .6; font-size: 14px; }
  .err { color: #f88; }

  .resources { margin-bottom: 1.8rem; padding: .8rem 1rem;
               background: #10141f; border: 1px solid #1e2535;
               border-radius: 8px; }
  .resources h3 { font-size: 11px; text-transform: uppercase;
                  letter-spacing: .1em; opacity: .65;
                  margin: 0 0 .6rem; }
  .resources ul { list-style: none; margin: 0; padding: 0; }
  .resources li { display: flex; gap: .7rem; padding: .5rem 0;
                  border-bottom: 1px dashed #1a2132; }
  .resources li:last-child { border-bottom: none; }
  .rtype { flex: 0 0 1.4rem; font-size: 16px; line-height: 1.2; }
  .rbody { flex: 1; min-width: 0; font-size: 13px; line-height: 1.45; }
  .rtitle { color: #cfeafd; text-decoration: none; font-weight: 500; }
  .rtitle:hover { text-decoration: underline; }
  .rauthor { opacity: .7; }
  .rtag { font-size: 10px; margin-left: .4rem; padding: 1px 6px;
          border-radius: 8px; background: #20273a; color: #9aa2b1; }
  .rtag.free { background: #1d3a24; color: #9be38d; }
  .rnote { font-size: 11.5px; opacity: .62; margin-top: 2px; }

  .papers-hdr { font-size: 11px; text-transform: uppercase;
                letter-spacing: .1em; opacity: .65;
                margin: 1.4rem 0 .6rem; }
</style>
