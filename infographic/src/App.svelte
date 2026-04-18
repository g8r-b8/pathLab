<script>
  import { onMount } from 'svelte';
  import { loadAll } from './lib/data.js';
  import { loadMachineFavorites, userFavorites, machineFavorites } from './lib/store.js';
  import PaperList from './lib/PaperList.svelte';
  import Roadmap   from './lib/Roadmap.svelte';
  import Tracker    from './lib/Tracker.svelte';
  import Professors from './lib/Professors.svelte';

  let data = null;
  let err = null;
  let status = 'mounting…';
  let view = 'tracker';   // default homepage: reading/watching queue
  let graphModule = null;
  let graphLoading = false;

  onMount(async () => {
    try {
      status = 'fetching data…';
      loadMachineFavorites();  // fire-and-forget
      const loaded = await loadAll();
      status = `parsed ${loaded.papers.length} papers; normalizing…`;
      // Coerce year/cites to numbers — JSON has them as strings from SQLite.
      for (const p of loaded.papers) {
        if (typeof p.year  === 'string') p.year  = +p.year  || null;
        if (typeof p.cites === 'string') p.cites = +p.cites || 0;
      }
      data = loaded;
      status = 'ready';
    } catch (e) {
      err = e.message + '\n' + (e.stack || '');
      console.error(e);
    }
  });

  async function openGraph() {
    view = 'graph';
    if (graphModule || graphLoading) return;
    graphLoading = true;
    const [g, c] = await Promise.all([
      import('./lib/Graph.svelte'),
      import('./lib/ControlPanel.svelte'),
    ]);
    graphModule = { Graph: g.default, ControlPanel: c.default };
    graphLoading = false;
  }
</script>

<main>
  <nav>
    <div class="brand">pathLab <span class="divider">/</span> research</div>
    <div class="tabs">
      <button class:active={view === 'tracker'}    on:click={() => view = 'tracker'}>Home</button>
      <button class:active={view === 'list'}       on:click={() => view = 'list'}>List</button>
      <button class:active={view === 'roadmap'}    on:click={() => view = 'roadmap'}>Roadmap</button>
      <button class:active={view === 'professors'} on:click={() => view = 'professors'}>Professors</button>
      <button class:active={view === 'graph'}      on:click={openGraph}>Graph</button>
    </div>
    {#if data}
      <div class="counts">
        {data.papers.length.toLocaleString()} papers · {data.faculty.length.toLocaleString()} faculty · {data.schools.length} schools
      </div>
    {/if}
  </nav>

  <div class="body">
    {#if err}
      <pre class="err">ERROR:
{err}</pre>
    {:else if !data}
      <div class="loading">{status}</div>
    {:else if view === 'tracker'}
      <Tracker />
    {:else if view === 'list'}
      <PaperList papers={data.papers} schools={data.schools} fieldsMeta={data.fields_meta} />
    {:else if view === 'roadmap'}
      <Roadmap />
    {:else if view === 'professors'}
      <Professors />
    {:else if view === 'graph'}
      {#if graphLoading || !graphModule}
        <div class="loading">loading graph…</div>
      {:else}
        <div class="graph-wrap">
          <svelte:component this={graphModule.ControlPanel}
              summary={{ schools: data.schools.length, faculty: data.faculty.length, papers: data.papers.length }}
              fieldsMeta={data.fields_meta} />
          <div class="graph-canvas">
            <svelte:component this={graphModule.Graph} {data} />
          </div>
        </div>
      {/if}
    {/if}
  </div>
</main>

<style>
  main { height: 100vh; display: flex; flex-direction: column; overflow: hidden; }

  nav { flex: 0 0 auto; display: flex; align-items: center; gap: 1.5rem;
        padding: .6rem 1rem; background: #0d111b;
        border-bottom: 1px solid #222838; }
  .brand { font-weight: 600; }
  .brand .divider { opacity: .3; margin: 0 .3rem; }
  .tabs { display: flex; gap: .2rem; }
  .tabs button { padding: .35rem .9rem; background: transparent;
                 border: 1px solid transparent; border-radius: 4px;
                 color: inherit; cursor: pointer; font-size: 12px; }
  .tabs button:hover { background: #141a28; }
  .tabs button.active { background: #1a2132; border-color: #2a3350; }
  .counts { margin-left: auto; font-size: 11px; opacity: .55; }

  .body { flex: 1; position: relative; overflow: hidden; }
  .loading, .err { position: absolute; inset: 0;
                   display: grid; place-items: center;
                   opacity: .8; font-size: 14px; padding: 2rem; }
  .err { color: #f88; white-space: pre-wrap; font-family: monospace;
         text-align: left; align-items: start; }

  .graph-wrap { position: absolute; inset: 0; }
  .graph-canvas { position: absolute; top: 0; left: 320px; right: 0; bottom: 0; }
</style>
