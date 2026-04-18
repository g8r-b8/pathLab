<script>
  import {
    mode, paperFilters, facultyFilters, fieldFilter,
    selection, selectionStrength, pinned, hovered,
  } from './store.js';

  export let summary = {};
  export let fieldsMeta = {};   // { field_name: { color, papers, rank } }

  function toggleField(f) {
    fieldFilter.update(ff => {
      const s = new Set(ff.enabled);
      s.has(f) ? s.delete(f) : s.add(f);
      return { enabled: s };
    });
  }
  function clearFieldFilter() { fieldFilter.set({ enabled: new Set() }); }

  $: sortedFields = Object.entries(fieldsMeta)
       .filter(([k]) => !k.startsWith('_'))
       .sort((a, b) => b[1].papers - a[1].papers);
</script>

<aside>
  <header>
    <h1>pathLab research graph</h1>
    <p class="meta">
      {summary.schools ?? 0} schools · {summary.faculty ?? 0} faculty ·
      {(summary.papers ?? 0).toLocaleString()} papers
    </p>
  </header>

  <section>
    <h3>Node = </h3>
    <div class="modes">
      <label><input type="radio" bind:group={$mode} value="papers" /> Papers</label>
      <label><input type="radio" bind:group={$mode} value="faculty" /> Faculty</label>
      <label><input type="radio" bind:group={$mode} value="schools" /> Schools</label>
    </div>
  </section>

  {#if $mode === 'papers'}
  <section>
    <h3>Papers mode</h3>
    <label>min citations: {$paperFilters.minCites}</label>
    <input type="range" min="0" max="500" step="5"
           value={$paperFilters.minCites}
           on:input={e => paperFilters.update(f => ({ ...f, minCites: +e.target.value }))} />
    <label>max papers / faculty: {$paperFilters.topPerFaculty}</label>
    <input type="range" min="1" max="25" step="1"
           value={$paperFilters.topPerFaculty}
           on:input={e => paperFilters.update(f => ({ ...f, topPerFaculty: +e.target.value }))} />
    <label>
      <input type="checkbox" bind:checked={$paperFilters.showFacultyLayer} />
      show faculty nodes
    </label>
    <label>
      <input type="checkbox" bind:checked={$paperFilters.showSchoolLayer} />
      show school nodes
    </label>
  </section>
  {:else if $mode === 'faculty'}
  <section>
    <h3>Faculty mode</h3>
    <label>min papers: {$facultyFilters.minPapers}</label>
    <input type="range" min="0" max="20" step="1"
           value={$facultyFilters.minPapers}
           on:input={e => facultyFilters.update(f => ({ ...f, minPapers: +e.target.value }))} />
    <label>
      <input type="checkbox" bind:checked={$facultyFilters.showSchoolLayer} />
      show school nodes
    </label>
  </section>
  {:else}
  <section>
    <h3>Schools mode</h3>
    <p class="meta">Bubbles sized uniformly; colored by dominant field.</p>
  </section>
  {/if}

  <section>
    <h3>
      Field legend
      {#if $fieldFilter.enabled.size > 0}
        <button class="inline" on:click={clearFieldFilter}>clear</button>
      {/if}
    </h3>
    <p class="meta">Click to isolate; click again to deselect.</p>
    <div class="legend">
      {#each sortedFields as [name, meta]}
        <button class="field-chip"
                class:active={$fieldFilter.enabled.has(name) || $fieldFilter.enabled.size === 0}
                class:dim={$fieldFilter.enabled.size > 0 && !$fieldFilter.enabled.has(name)}
                style="--c: {meta.color}"
                on:click={() => toggleField(name)}
                title={`${meta.papers.toLocaleString()} papers`}>
          <span class="sw"></span>{name}
        </button>
      {/each}
    </div>
  </section>

  <section>
    <h3>Selection</h3>
    <p class="meta">Click nodes to add · shift-click to pin · drag to move</p>
    <p class="meta">{$selection.size} selected · {$pinned.size} pinned</p>
    <label>pull strength: {$selectionStrength.toFixed(2)}</label>
    <input type="range" min="0" max="1" step="0.02"
           value={$selectionStrength}
           on:input={e => selectionStrength.set(+e.target.value)} />
    <button on:click={() => selection.set(new Set())}>Clear selection</button>
    <button on:click={() => pinned.set(new Map())}>Unpin all</button>
  </section>

  {#if $hovered}
    <section class="hover">
      <h3>{$hovered.label || $hovered.id}</h3>
      <p class="meta">
        type: {$hovered.type}<br/>
        {#if $hovered.school}school: {$hovered.school}<br/>{/if}
        {#if $hovered.faculty}author: {$hovered.faculty}<br/>{/if}
        {#if $hovered.field}field: <span style="color: {$hovered.color}">{$hovered.field}</span><br/>{/if}
        {#if $hovered.dominant_field}dominant: <span style="color: {$hovered.color}">{$hovered.dominant_field}</span><br/>{/if}
        {#if $hovered.cites != null}cites: {$hovered.cites}<br/>{/if}
        {#if $hovered.year}year: {$hovered.year}<br/>{/if}
        {#if $hovered.papers != null}papers: {$hovered.papers}<br/>{/if}
        {#if $hovered.venue}venue: {$hovered.venue}<br/>{/if}
      </p>
      {#if $hovered.oa_url}
        <a href={$hovered.oa_url} target="_blank" rel="noopener">open PDF ↗</a>
      {:else if $hovered.landing_page_url}
        <a href={$hovered.landing_page_url} target="_blank" rel="noopener">publisher page ↗</a>
      {/if}
    </section>
  {/if}
</aside>

<style>
  aside {
    position: absolute; top: 0; left: 0; bottom: 0; width: 320px;
    padding: 1rem 1.2rem; overflow-y: auto;
    background: rgba(10, 14, 24, 0.9);
    backdrop-filter: blur(6px);
    border-right: 1px solid #222838;
  }
  h1 { font-size: 16px; }
  h3 { font-size: 12px; text-transform: uppercase; letter-spacing: .08em;
       opacity: .7; margin-top: 1.2rem; border-top: 1px solid #1e2535;
       padding-top: .6rem; }
  header h1 + .meta { font-size: 11px; opacity: .6; margin: 0; }
  section { margin-bottom: .3rem; }
  section.hover { background: #161c2a; padding: .8rem; border-radius: 6px;
                  margin-top: 1rem; border-top: none; }
  label { display: block; margin: .25rem 0; cursor: pointer; font-size: 11px; }
  input[type=checkbox], input[type=radio] { margin-right: .4rem; }
  .modes label { display: inline-block; margin-right: .8rem; }
  button { margin: .2rem .3rem .2rem 0; padding: .3rem .6rem;
           background: #1a2132; border: 1px solid #2a3350; border-radius: 4px;
           color: inherit; cursor: pointer; font-size: 11px; }
  button:hover { background: #222b42; }
  button.inline { margin: 0 0 0 .4rem; padding: .1rem .4rem; font-size: 10px;
                  opacity: .8; vertical-align: baseline; }
  .legend { display: flex; flex-wrap: wrap; gap: 3px; margin-top: .4rem; }
  .field-chip { display: inline-flex; align-items: center; gap: 4px;
                padding: 3px 7px; font-size: 10px; border-radius: 10px;
                background: #10141f; border: 1px solid #20273a; }
  .field-chip:hover { background: #192031; }
  .field-chip.dim { opacity: .35; }
  .sw { width: 8px; height: 8px; border-radius: 50%; background: var(--c); }
  .meta { font-size: 11px; opacity: .65; }
  a { color: #7cc; font-size: 11px; }
</style>
