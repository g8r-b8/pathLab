<script>
  import { onMount } from 'svelte';
  import { trackerItems, setTrackerStatus, removeFromTracker,
           updateTrackerNotes, addToTracker } from './store.js';

  // The Home tab is driven by the roadmap: it walks through chapters in
  // order and recommends the next item to consume. The user marks items
  // 'reading' or 'done' and the cursor advances automatically.

  let chapters = [];
  let resources = {};
  let err = null;

  onMount(async () => {
    try {
      const [a, b] = await Promise.all([
        fetch('/data/roadmap.json'),
        fetch('/data/chapter_resources.json'),
      ]);
      if (!a.ok) throw new Error(`roadmap ${a.status}`);
      chapters = await a.json();
      if (b.ok) resources = await b.json();
    } catch (e) { err = e.message; }
  });

  function iconFor(type) {
    return { paper: '📄', textbook: '📘', course: '🎓',
             lecture: '🎥', notes: '📝', video: '🎥',
             article: '📰' }[type] || '🔗';
  }
  function levelTint(level) {
    return { intro: '#6ec36a', intermediate: '#ffa24a', advanced: '#e26868' }[level] || '#aaa';
  }

  // Canonical item builders. Resources (books, courses, lectures) come
  // first in reading order; papers are a second stage you unlock once
  // every resource in the chapter is at least started.
  function chapterResourceItems(ch) {
    return (resources[ch.key] || []).map(r => ({
      id:     `res::${ch.key}::${r.url}`,
      title:  r.title,
      author: r.author,
      type:   r.type,
      url:    r.url,
      source: ch.title,
      chapterKey: ch.key,
      note:   r.note,
      free:   r.free,
      stage:  'resource',
    }));
  }
  function chapterPaperItems(ch) {
    return (ch.papers || []).map(p => ({
      id:     p.id,
      work_id: p.work_id,
      title:  p.title,
      author: p.faculty,
      type:   'paper',
      url:    p.oa_url || p.landing_page_url || '',
      source: `${p.school}${p.venue ? ' · ' + p.venue : ''}${p.cites != null ? ' · ' + p.cites.toLocaleString() + ' cites' : ''}`,
      chapterKey: ch.key,
      cites:  p.cites,
      year:   p.year,
      stage:  'paper',
    }));
  }
  function chapterItems(ch) {
    return [...chapterResourceItems(ch), ...chapterPaperItems(ch)];
  }

  // Reactive: merge tracker state into chapter items.
  $: tracked = $trackerItems;
  // Force Svelte to track `resources` as a dependency of `decorated` —
  // otherwise the reactive block never re-runs when the fetch resolves.
  $: decorated = (resources, chapters).map(ch => {
    const items = chapterItems(ch).map(it => {
      const t = tracked.get(it.id);
      return { ...it, status: t?.status, tracked: !!t, notes: t?.notes };
    });
    const done = items.filter(i => i.status === 'done').length;
    const total = items.length;
    const pct = total === 0 ? 0 : Math.round(100 * done / total);
    return { ...ch, items, done, total, pct };
  });

  // "Current chapter" = first chapter that isn't 100% done.
  $: currentChapterIdx = (() => {
    const i = decorated.findIndex(c => c.pct < 100);
    return i === -1 ? decorated.length - 1 : i;
  })();

  $: current = decorated[currentChapterIdx] ?? null;

  // Items actively being read across all chapters (user marked 'reading').
  $: inProgress = decorated.flatMap(c => c.items
      .filter(i => i.status === 'reading')
      .map(i => ({ ...i, chapterTitle: c.title, chapterLevel: c.level })));

  // Next-up in the current chapter, with resources gating papers.
  // Rule: papers only unlock once every book / lecture in the chapter is
  // marked done (or skipped). Books first, papers second — always.
  $: nextUp = (() => {
    if (!current) return { resources: [], papers: [], gatePending: false, resRemaining: 0 };
    const res = current.items.filter(i => i.stage === 'resource');
    const pap = current.items.filter(i => i.stage === 'paper');
    const resUndone = res.filter(i => i.status !== 'done');
    const allResDone = res.every(i => i.status === 'done');
    const papersShown = allResDone
      ? pap.filter(i => !i.status || i.status === 'next').slice(0, 3)
      : [];
    return {
      resources: resUndone,            // surface every undone resource
      papers:    papersShown,          // gated until all resources done
      gatePending: !allResDone && pap.length > 0,
      resRemaining: resUndone.length,
    };
  })();

  // Ad-hoc items (user added from other places with ids not in any chapter).
  $: chapterIds = new Set(decorated.flatMap(c => c.items.map(i => i.id)));
  $: adhocReading = [...tracked.values()].filter(
      i => i.status === 'reading' && !chapterIds.has(i.id));
  $: adhocNext = [...tracked.values()].filter(
      i => i.status === 'next' && !chapterIds.has(i.id));

  // NotebookLM has no URL-based import, but we can detect the right source
  // tab so the user knows where to paste after the page opens.
  function detectNotebookLMTab(url) {
    if (!url) return { tab: 'Paste text', hint: 'no URL for this item' };
    const u = url.toLowerCase();
    if (u.includes('youtube.com/watch') || u.includes('youtu.be/'))
      return { tab: 'YouTube', hint: 'Pick the YouTube tab → paste URL' };
    if (u.includes('drive.google.com') || u.includes('docs.google.com'))
      return { tab: 'Google Drive', hint: 'Pick the Google Drive tab → select file' };
    // Anything else (PDFs, publisher pages, arXiv, SSRN) = Website.
    return { tab: 'Website', hint: 'Pick the Website tab → paste URL' };
  }

  let notebookToast = null;
  async function openInNotebookLM(item) {
    if (item.url) {
      try { await navigator.clipboard.writeText(item.url); } catch {}
    }
    const { tab, hint } = detectNotebookLMTab(item.url);
    notebookToast = { title: item.title, url: item.url, tab, hint };
    setTimeout(() => { notebookToast = null; }, 9000);
    window.open('https://notebooklm.google.com/', '_blank');
  }
  function dismissToast() { notebookToast = null; }

  function start(item) {
    if (!tracked.has(item.id)) addToTracker({ ...item, status: 'reading' });
    setTrackerStatus(item.id, 'reading');
  }
  function finish(item) {
    if (!tracked.has(item.id)) addToTracker({ ...item });
    setTrackerStatus(item.id, 'done');
  }
  function skip(item) {
    // 'skip' = mark done without reading
    if (!tracked.has(item.id)) addToTracker({ ...item });
    setTrackerStatus(item.id, 'done');
  }
  function unfinish(item) {
    if (tracked.has(item.id)) setTrackerStatus(item.id, 'reading');
  }
  function requeue(item) {
    if (tracked.has(item.id)) setTrackerStatus(item.id, 'next');
  }

  let expandedChapter = null;
  function toggleExpand(key) {
    expandedChapter = expandedChapter === key ? null : key;
  }

  // Per-chapter resource/paper counters (for the current-chapter header).
  $: currentCounts = (() => {
    if (!current) return null;
    const res = current.items.filter(i => i.stage === 'resource');
    const pap = current.items.filter(i => i.stage === 'paper');
    return {
      res:       res.length,
      resDone:   res.filter(i => i.status === 'done').length,
      resRead:   res.filter(i => i.status === 'reading').length,
      pap:       pap.length,
      papDone:   pap.filter(i => i.status === 'done').length,
      papRead:   pap.filter(i => i.status === 'reading').length,
    };
  })();

  function resetChapter() {
    if (!current) return;
    if (!confirm(`Clear tracker state for "${current.title}"? Any notes in that chapter will be lost.`)) return;
    const ids = current.items.map(i => i.id);
    for (const id of ids) removeFromTracker(id);
  }

  function resetAll() {
    if (!confirm('Clear ALL tracker state for every chapter and every custom item? Notes will be lost.')) return;
    for (const id of [...tracked.keys()]) removeFromTracker(id);
  }

  $: totalItems = decorated.reduce((s, c) => s + c.total, 0);
  $: totalDone  = decorated.reduce((s, c) => s + c.done,  0);
  $: overallPct = totalItems ? Math.round(100 * totalDone / totalItems) : 0;
</script>

<div class="tracker-root">
  {#if err}
    <div class="err">error: {err}</div>
  {:else if !chapters.length}
    <div class="loading">building roadmap…</div>
  {:else}
    <header>
      <div class="hdr-row">
        <div>
          <h1>Your roadmap</h1>
          <p class="meta">
            {totalDone} / {totalItems} items complete · {overallPct}% of the curated curriculum
          </p>
        </div>
        <button class="ghost small" on:click={resetAll}
                title="Clear every item's status (and notes)">
          reset all progress
        </button>
      </div>
      <div class="overall-bar"><div class="fill" style="width: {overallPct}%"></div></div>
    </header>

    <!-- CURRENT CHAPTER -->
    {#if current && current.pct < 100}
      <section class="card current">
        <div class="card-head">
          <div>
            <div class="kicker" style="color: {levelTint(current.level)}">
              {current.level} · chapter {currentChapterIdx + 1} of {chapters.length}
            </div>
            <h2>{current.title}</h2>
            <p class="sub">{current.summary}</p>
            {#if currentCounts}
              <p class="counts-row">
                📚 books / lectures
                <b class:gate-closed={currentCounts.resDone < currentCounts.res}>
                  {currentCounts.resDone}/{currentCounts.res}
                </b>
                done
                {#if currentCounts.resRead > 0} · {currentCounts.resRead} reading{/if}
                  · 📄 papers
                <b>{currentCounts.papDone}/{currentCounts.pap}</b> done
                {#if currentCounts.papRead > 0} · {currentCounts.papRead} reading{/if}
              </p>
            {/if}
          </div>
          <div class="chapter-progress">
            <div class="pct">{current.pct}%</div>
            <div class="done">{current.done} / {current.total}</div>
            <div class="mini-bar"><div class="fill" style="width: {current.pct}%"></div></div>
            <button class="ghost small reset-chapter"
                    on:click={resetChapter}
                    title="Clear this chapter's status (useful if you accidentally marked books done)">
              reset chapter
            </button>
          </div>
        </div>

        {#if nextUp.resources.length > 0}
          <h3 class="section-hdr stage-hdr">📚 Start here — books &amp; lectures</h3>
          {#each nextUp.resources as item (item.id)}
            <article class="item">
              <span class="icon">{iconFor(item.type)}</span>
              <div class="body">
                <div class="title-row">
                  {#if item.url}
                    <a href={item.url} target="_blank" rel="noopener" class="title">{item.title}</a>
                  {:else}
                    <span class="title">{item.title}</span>
                  {/if}
                  {#if item.free === true}<span class="free-tag">free</span>{/if}
                </div>
                <div class="meta-row">
                  {item.author || ''}{#if item.author && item.source} · {/if}{item.source || ''}
                </div>
                {#if item.note}<div class="note-row">{item.note}</div>{/if}
                <div class="actions">
                  <button class="primary" on:click={() => start(item)}>▶ Start</button>
                  <button on:click={() => finish(item)}>✓ Mark done</button>
                  <button class="ghost" on:click={() => skip(item)}>skip</button>
                  {#if item.url}
                    <button class="ghost" on:click={() => openInNotebookLM(item)}
                            title="Opens NotebookLM and copies the source URL to your clipboard — paste into '+ Add source'.">
                      🧠 NotebookLM
                    </button>
                    <a class="link-btn" href={item.url} target="_blank" rel="noopener">↗ source</a>
                  {/if}
                </div>
              </div>
            </article>
          {/each}
        {/if}

        {#if nextUp.gatePending}
          <div class="gate-hint">
            📄 <b>Papers unlock after the books &amp; lectures.</b>
            {nextUp.resRemaining} left — mark <b>✓ done</b> as you finish them,
            or <b>skip</b> the ones you already know. Papers appear automatically
            when the shelf is clear.
          </div>
        {/if}

        {#if nextUp.papers.length > 0}
          <h3 class="section-hdr stage-hdr">📄 Then — key papers</h3>
          {#each nextUp.papers as item (item.id)}
            <article class="item">
              <span class="icon">{iconFor(item.type)}</span>
              <div class="body">
                <div class="title-row">
                  {#if item.url}
                    <a href={item.url} target="_blank" rel="noopener" class="title">{item.title}</a>
                  {:else}
                    <span class="title">{item.title}</span>
                  {/if}
                </div>
                <div class="meta-row">
                  {item.author || ''}{#if item.author && item.source} · {/if}{item.source || ''}
                </div>
                <div class="actions">
                  <button class="primary" on:click={() => start(item)}>▶ Start</button>
                  <button on:click={() => finish(item)}>✓ Mark done</button>
                  <button class="ghost" on:click={() => skip(item)}>skip</button>
                  {#if item.url}
                    <button class="ghost" on:click={() => openInNotebookLM(item)}>🧠 NotebookLM</button>
                    <a class="link-btn" href={item.url} target="_blank" rel="noopener">↗ source</a>
                  {/if}
                </div>
              </div>
            </article>
          {/each}
        {/if}

        {#if nextUp.resources.length === 0 && nextUp.papers.length === 0 && !nextUp.gatePending}
          <p class="empty">All queued items in this chapter are done or reading. Check "In progress" below.</p>
        {/if}
      </section>
    {/if}

    <!-- IN PROGRESS -->
    {#if inProgress.length + adhocReading.length > 0}
      <section class="card">
        <h3 class="section-hdr">📖 In progress</h3>
        {#each inProgress as item (item.id)}
          <article class="item">
            <span class="icon">{iconFor(item.type)}</span>
            <div class="body">
              <div class="title-row">
                {#if item.url}
                  <a href={item.url} target="_blank" rel="noopener" class="title">{item.title}</a>
                {:else}
                  <span class="title">{item.title}</span>
                {/if}
                <span class="chapter-tag">{item.chapterTitle}</span>
              </div>
              <div class="meta-row">{item.author || ''}{#if item.author && item.source} · {/if}{item.source || ''}</div>
              <textarea class="notes" placeholder="your notes…"
                        value={item.notes || ''}
                        on:change={e => updateTrackerNotes(item.id, e.target.value)} />
              <div class="actions">
                <button class="primary" on:click={() => finish(item)}>✓ Mark done</button>
                <button class="ghost" on:click={() => requeue(item)}>↻ Back to queue</button>
                {#if item.url}
                  <button class="ghost" on:click={() => openInNotebookLM(item)}>🧠 NotebookLM</button>
                  <a class="link-btn" href={item.url} target="_blank" rel="noopener">↗ source</a>
                {/if}
                <button class="del" on:click={() => removeFromTracker(item.id)} title="Remove from tracker">✕</button>
              </div>
            </div>
          </article>
        {/each}
        {#each adhocReading as item (item.id)}
          <article class="item">
            <span class="icon">{iconFor(item.type)}</span>
            <div class="body">
              <div class="title-row">
                {#if item.url}
                  <a href={item.url} target="_blank" rel="noopener" class="title">{item.title}</a>
                {:else}
                  <span class="title">{item.title}</span>
                {/if}
                <span class="chapter-tag adhoc">custom</span>
              </div>
              <div class="meta-row">{item.author || ''}{#if item.author && item.source} · {/if}{item.source || ''}</div>
              <textarea class="notes" placeholder="your notes…"
                        value={item.notes || ''}
                        on:change={e => updateTrackerNotes(item.id, e.target.value)} />
              <div class="actions">
                <button class="primary" on:click={() => finish(item)}>✓ Mark done</button>
                <button class="ghost" on:click={() => requeue(item)}>↻ Back to queue</button>
                {#if item.url}
                  <button class="ghost" on:click={() => openInNotebookLM(item)}>🧠 NotebookLM</button>
                  <a class="link-btn" href={item.url} target="_blank" rel="noopener">↗ source</a>
                {/if}
                <button class="del" on:click={() => removeFromTracker(item.id)}>✕</button>
              </div>
            </div>
          </article>
        {/each}
      </section>
    {/if}

    <!-- CHAPTER INDEX -->
    <section class="card">
      <h3 class="section-hdr">Curriculum</h3>
      {#each decorated as ch, i (ch.key)}
        <div class="chapter-line"
             class:done={ch.pct === 100}
             class:active={i === currentChapterIdx}>
          <button class="chapter-toggle"
                  on:click={() => toggleExpand(ch.key)}>
            <span class="num">{String(i + 1).padStart(2, '0')}</span>
            <span class="label">{ch.title}</span>
            <span class="level" style="color: {levelTint(ch.level)}">{ch.level}</span>
            <span class="spacer"></span>
            <span class="count">{ch.done}/{ch.total}</span>
            <div class="mini-bar"><div class="fill" style="width: {ch.pct}%"></div></div>
            <span class="expand">{expandedChapter === ch.key ? '▾' : '▸'}</span>
          </button>
          {#if expandedChapter === ch.key}
            <ul class="chapter-items">
              {#each ch.items as item (item.id)}
                <li class:done={item.status === 'done'}
                    class:reading={item.status === 'reading'}>
                  <span class="icon">{iconFor(item.type)}</span>
                  <div class="body">
                    {#if item.url}
                      <a href={item.url} target="_blank" rel="noopener" class="title">{item.title}</a>
                    {:else}
                      <span class="title">{item.title}</span>
                    {/if}
                    <span class="meta-inline">
                      {#if item.author} — {item.author}{/if}
                    </span>
                  </div>
                  <div class="row-actions">
                    {#if item.status === 'done'}
                      <span class="state-tag done">✓ done</span>
                      <button class="ghost small" on:click={() => unfinish(item)}>undo</button>
                    {:else if item.status === 'reading'}
                      <span class="state-tag reading">📖 reading</span>
                      <button class="ghost small" on:click={() => finish(item)}>✓ done</button>
                    {:else}
                      <button class="small" on:click={() => start(item)}>▶ start</button>
                      <button class="ghost small" on:click={() => finish(item)}>✓ done</button>
                    {/if}
                  </div>
                </li>
              {/each}
            </ul>
          {/if}
        </div>
      {/each}
    </section>
  {/if}

  {#if notebookToast}
    <div class="toast" on:click={dismissToast}>
      <div class="toast-hdr">
        🧠 URL copied to clipboard
        <button class="toast-x" on:click|stopPropagation={dismissToast}>✕</button>
      </div>
      <div class="toast-body">
        <div class="toast-hint">{notebookToast.hint}</div>
        <div class="toast-title">{notebookToast.title}</div>
        <code class="toast-url">{notebookToast.url}</code>
      </div>
    </div>
  {/if}
</div>

<style>
  .tracker-root { height: 100%; overflow-y: auto;
                  padding: 1.2rem 1.5rem; max-width: 1000px; margin: 0 auto; }
  header { margin-bottom: 1.2rem; }
  header h1 { font-size: 22px; margin-bottom: .25rem; }
  .meta { font-size: 12px; opacity: .65; margin: 0; }

  .overall-bar { height: 4px; background: #161c2a; border-radius: 3px;
                 margin-top: .6rem; overflow: hidden; }
  .overall-bar .fill { height: 100%; background: linear-gradient(90deg, #6ec36a, #7cc); transition: width .3s; }

  .card { background: #10141f; border: 1px solid #1e2535;
          border-radius: 10px; padding: 1rem 1.2rem;
          margin-bottom: 1.2rem; }
  .card.current { border-color: #2a4a70; }

  .card-head { display: flex; justify-content: space-between;
               align-items: flex-start; gap: 1.5rem;
               border-bottom: 1px solid #1e2535; padding-bottom: .8rem;
               margin-bottom: .8rem; }
  .kicker { font-size: 10.5px; text-transform: uppercase;
            letter-spacing: .1em; margin-bottom: .3rem; }
  .card h2 { font-size: 17px; margin: 0; }
  .sub { font-size: 12px; opacity: .72; margin: .4rem 0 0;
         max-width: 65ch; line-height: 1.5; }

  .chapter-progress { text-align: right; flex: 0 0 120px; }
  .chapter-progress .pct { font-size: 22px; font-weight: 600; color: #7ec4ff; }
  .chapter-progress .done { font-size: 11px; opacity: .6; margin-bottom: .3rem; }
  .mini-bar { height: 3px; background: #161c2a; border-radius: 2px;
              overflow: hidden; }
  .mini-bar .fill { height: 100%; background: #7cc; transition: width .3s; }

  .section-hdr { font-size: 11px; text-transform: uppercase;
                 letter-spacing: .1em; opacity: .72;
                 margin: .3rem 0 .7rem; }
  .stage-hdr { margin-top: 1rem; padding-top: .5rem;
               border-top: 1px dashed #1e2535; }
  .stage-hdr:first-child { border-top: none; margin-top: .3rem; padding-top: 0; }

  .gate-hint { font-size: 11.5px; color: #8fa8c4;
               background: #0f1826; border: 1px dashed #2a3a55;
               border-radius: 6px; padding: .6rem .8rem; margin: 1rem 0 0;
               line-height: 1.5; }
  .gate-hint b { color: #cfeafd; }

  .hdr-row { display: flex; justify-content: space-between;
             align-items: flex-start; gap: 1rem; margin-bottom: .6rem; }
  .counts-row { font-size: 11.5px; opacity: .72; margin: .5rem 0 0;
                line-height: 1.55; }
  .counts-row b { color: #cfeafd; font-weight: 500; }
  .counts-row b.gate-closed { color: #ffb870; }
  .reset-chapter { margin-top: .5rem; }
  /* .small already defined below for curriculum index; reuse it. */

  .item { display: flex; gap: .7rem; padding: .6rem 0;
          border-bottom: 1px dashed #1a2132; }
  .item:last-child { border-bottom: none; }
  .icon { font-size: 18px; flex: 0 0 auto; line-height: 1.3; }
  .body { flex: 1; min-width: 0; }
  .title-row { display: flex; align-items: baseline; gap: .5rem;
               flex-wrap: wrap; }
  .title { color: #cfeafd; text-decoration: none; font-weight: 500;
           font-size: 13.5px; }
  a.title:hover { text-decoration: underline; }
  .free-tag { font-size: 10px; color: #9be38d;
              background: #1d3a24; padding: 1px 6px; border-radius: 8px; }
  .chapter-tag { font-size: 10px; color: #9cd6c0;
                 background: #1a2a2a; padding: 1px 7px; border-radius: 10px; }
  .chapter-tag.adhoc { color: #d4c84a; background: #2a2818; }
  .meta-row { font-size: 11.5px; opacity: .65; margin-top: 2px; }
  .note-row { font-size: 11px; opacity: .55; margin-top: 3px;
              font-style: italic; }

  .notes { display: block; width: 100%; box-sizing: border-box;
           background: #0b0f1a; color: inherit; border: 1px solid #1e2535;
           border-radius: 4px; padding: .35rem .5rem;
           font: inherit; font-size: 11.5px; min-height: 36px;
           resize: vertical; margin-top: .4rem; }

  .actions { display: flex; flex-wrap: wrap; gap: .3rem; align-items: center;
             margin-top: .5rem; }
  .actions button, .actions .link-btn {
    padding: .3rem .7rem; font-size: 11.5px;
    background: #1a2132; border: 1px solid #2a3350; border-radius: 4px;
    color: inherit; cursor: pointer; text-decoration: none; }
  .actions button:hover, .actions .link-btn:hover { background: #222b42; }
  .actions .primary { background: #1a3a5a; border-color: #2c5280; }
  .actions .primary:hover { background: #204570; }
  .actions .ghost { opacity: .75; }
  .actions .del { color: #c88; border-color: #4a2a2a;
                  margin-left: auto; padding: .2rem .55rem; }
  .actions .del:hover { background: #3a1a1a; }

  .empty { text-align: center; font-size: 12px; opacity: .6; padding: 1rem; font-style: italic; }
  .loading, .err { display: grid; place-items: center; height: 100%;
                   opacity: .6; font-size: 14px; }
  .err { color: #f88; }

  /* Curriculum index */
  .chapter-line { border-bottom: 1px solid #141a28; }
  .chapter-line:last-child { border-bottom: none; }
  .chapter-line.done { opacity: .55; }
  .chapter-line.active .chapter-toggle { background: #141d2e; }
  .chapter-toggle { width: 100%; display: flex; align-items: center;
                    gap: .6rem; padding: .55rem .3rem;
                    background: transparent; border: none;
                    color: inherit; cursor: pointer; text-align: left;
                    font-size: 12.5px; }
  .chapter-toggle:hover { background: #141a28; }
  .num { font-size: 10.5px; opacity: .55; font-variant-numeric: tabular-nums; width: 20px; }
  .label { flex: 0 0 auto; }
  .level { font-size: 10px; text-transform: uppercase;
           letter-spacing: .07em; }
  .spacer { flex: 1; }
  .count { font-size: 10.5px; opacity: .7; font-variant-numeric: tabular-nums; }
  .chapter-toggle .mini-bar { width: 60px; flex: 0 0 auto; }
  .expand { opacity: .5; font-size: 10px; width: 10px; }

  .chapter-items { list-style: none; padding: .3rem 0 .6rem 1.8rem;
                   margin: 0; }
  .chapter-items li { display: flex; align-items: center; gap: .5rem;
                      padding: .3rem 0; }
  .chapter-items li.done .title { text-decoration: line-through; opacity: .5; }
  .chapter-items li.reading .title { color: #ffb870; }
  .meta-inline { font-size: 11px; opacity: .55; }
  .row-actions { display: flex; gap: .25rem; align-items: center; margin-left: auto; }
  .state-tag { font-size: 10px; padding: 1px 6px; border-radius: 8px; }
  .state-tag.done { color: #9be38d; background: #1d3a24; }
  .state-tag.reading { color: #ffc38a; background: #3a2c18; }
  .small { font-size: 10.5px; padding: 2px 7px;
           background: #1a2132; border: 1px solid #2a3350; border-radius: 3px;
           color: inherit; cursor: pointer; }
  .small:hover { background: #222b42; }
  .small.ghost { opacity: .75; }

  .toast { position: fixed; right: 1.5rem; bottom: 1.5rem;
           max-width: 380px; background: #18213a;
           border: 1px solid #2c5280; border-radius: 8px;
           padding: .8rem 1rem; box-shadow: 0 8px 24px rgba(0,0,0,.4);
           cursor: pointer; z-index: 100; }
  .toast-hdr { display: flex; align-items: center;
               justify-content: space-between;
               font-size: 13px; font-weight: 500; }
  .toast-x { background: transparent; border: none; color: #aaa;
             cursor: pointer; padding: 0 4px; }
  .toast-hint { font-size: 11.5px; color: #7ec4ff; margin: .4rem 0 .3rem; }
  .toast-title { font-size: 11.5px; opacity: .8; margin-bottom: .35rem;
                 white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .toast-url { display: block; font-size: 10.5px; opacity: .65;
               font-family: monospace; word-break: break-all; }
</style>
