<script>
  import { onDestroy, onMount } from 'svelte';
  import { zoom as d3zoom } from 'd3-zoom';
  import { select } from 'd3-selection';
  import {
    buildSim, buildPapersGraph, buildFacultyGraph, buildSchoolsGraph,
    nodeRadius, nodeColor,
  } from './simulation.js';
  import {
    mode, paperFilters, facultyFilters, fieldFilter,
    selection, selectionStrength, pinned, hovered,
  } from './store.js';

  export let data;

  let svg, canvas, ctx;
  let width = 1200, height = 800;
  let transform = { x: 0, y: 0, k: 1 };
  let activeNodes = [];
  let activeLinks = [];
  let sim = null;
  let tick = 0;

  let m, pf, ff, fif, sel, selStr;
  $: m = $mode;
  $: pf = $paperFilters;
  $: ff = $facultyFilters;
  $: fif = $fieldFilter;
  $: sel = $selection;
  $: selStr = $selectionStrength;

  let rebuildTimer;
  $: if (data) {
    clearTimeout(rebuildTimer);
    rebuildTimer = setTimeout(() => rebuild(m, data, pf, ff, fif, sel, selStr), 50);
  }

  function rebuild(m, data, pf, ff, fif, sel, selStr) {
    if (sim) sim.stop();
    let built;
    if (m === 'papers') {
      built = buildPapersGraph({ data, filters: pf, fieldFilter: fif });
    } else if (m === 'faculty') {
      built = buildFacultyGraph({ data, filters: ff, fieldFilter: fif });
    } else {
      built = buildSchoolsGraph({ data, fieldFilter: fif });
    }
    activeNodes = built.activeNodes;
    activeLinks = built.activeLinks;

    sim = buildSim({
      activeNodes, activeLinks,
      selection: sel, selectionStrength: selStr,
      width, height,
    });
    for (const [id, pos] of $pinned.entries()) {
      const n = activeNodes.find(x => x.id === id);
      if (n) { n.fx = pos.x; n.fy = pos.y; }
    }
    sim.on('tick', () => { tick++; render(); });
    sim.alpha(0.8).restart();
  }

  // ---------- canvas renderer ----------
  function render() {
    if (!ctx) return;
    const dpr = window.devicePixelRatio || 1;
    ctx.save();
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.scale(dpr, dpr);
    ctx.translate(transform.x, transform.y);
    ctx.scale(transform.k, transform.k);

    // Links
    ctx.strokeStyle = 'rgba(120,140,170,0.12)';
    ctx.lineWidth = 0.5 / transform.k;
    ctx.beginPath();
    for (const l of activeLinks) {
      if (l.source.x == null || l.target.x == null) continue;
      ctx.moveTo(l.source.x, l.source.y);
      ctx.lineTo(l.target.x, l.target.y);
    }
    ctx.stroke();

    // Nodes
    for (const n of activeNodes) {
      if (n.x == null) continue;
      const r = nodeRadius(n);
      ctx.fillStyle = nodeColor(n);
      ctx.beginPath();
      ctx.arc(n.x, n.y, r, 0, Math.PI * 2);
      ctx.fill();
      if ($pinned.has(n.id) || $selection.has(n.id) || $hovered?.id === n.id) {
        ctx.strokeStyle = '#fff';
        ctx.lineWidth = 1.5 / transform.k;
        ctx.stroke();
      }
    }

    // Labels — only for schools + hovered + selected (everything else would
    // be unreadable at any reasonable zoom).
    ctx.fillStyle = '#e6edf3';
    ctx.strokeStyle = '#0b0f1a';
    ctx.lineWidth = 3 / transform.k;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'bottom';
    ctx.font = `${11 / transform.k}px -apple-system, sans-serif`;
    for (const n of activeNodes) {
      if (n.x == null) continue;
      const show =
        n.type === 'school' ||
        ($hovered?.id === n.id) ||
        $selection.has(n.id);
      if (!show || !n.label) continue;
      const y = n.y - nodeRadius(n) - 4;
      ctx.strokeText(n.label, n.x, y);
      ctx.fillText(n.label, n.x, y);
    }

    ctx.restore();
  }

  // ---------- hit testing ----------
  function hitTest(sx, sy) {
    const dpr = window.devicePixelRatio || 1;
    const r = canvas.getBoundingClientRect();
    const x = (sx - r.left - transform.x) / transform.k;
    const y = (sy - r.top  - transform.y) / transform.k;
    // Iterate backwards so we hit top-painted nodes first.
    for (let i = activeNodes.length - 1; i >= 0; i--) {
      const n = activeNodes[i];
      if (n.x == null) continue;
      const dx = n.x - x, dy = n.y - y;
      const rr = nodeRadius(n) + 2;
      if (dx*dx + dy*dy <= rr*rr) return n;
    }
    return null;
  }

  // ---------- events ----------
  function onWheel(e) {
    e.preventDefault();
    const factor = Math.exp(-e.deltaY * 0.001);
    const r = canvas.getBoundingClientRect();
    const mx = e.clientX - r.left, my = e.clientY - r.top;
    const k = Math.min(6, Math.max(0.1, transform.k * factor));
    transform = {
      x: mx - (mx - transform.x) * (k / transform.k),
      y: my - (my - transform.y) * (k / transform.k),
      k,
    };
    render();
  }

  let dragging = null;
  let panning = null;
  let mouseDown = false;
  let mouseMoved = false;

  function onPointerDown(e) {
    const hit = hitTest(e.clientX, e.clientY);
    mouseDown = true; mouseMoved = false;
    if (hit) {
      dragging = hit;
      hit.fx = hit.x; hit.fy = hit.y;
      sim?.alphaTarget(0.3).restart();
    } else {
      panning = { sx: e.clientX - transform.x, sy: e.clientY - transform.y };
    }
  }
  function onPointerMove(e) {
    if (!mouseDown) {
      const hit = hitTest(e.clientX, e.clientY);
      hovered.set(hit);
      return;
    }
    mouseMoved = true;
    if (dragging) {
      const r = canvas.getBoundingClientRect();
      const gx = (e.clientX - r.left - transform.x) / transform.k;
      const gy = (e.clientY - r.top  - transform.y) / transform.k;
      dragging.fx = gx; dragging.fy = gy;
    } else if (panning) {
      transform = { ...transform,
        x: e.clientX - panning.sx, y: e.clientY - panning.sy };
      render();
    }
  }
  function onPointerUp(e) {
    const wasDrag = mouseMoved && !!dragging;
    const wasPan  = mouseMoved && !!panning;
    if (dragging) {
      if (!$pinned.has(dragging.id) && !wasDrag) {
        delete dragging.fx; delete dragging.fy;
      } else if (wasDrag) {
        // drop here — keep pinned briefly, release
        if (!$pinned.has(dragging.id)) { delete dragging.fx; delete dragging.fy; }
      }
      sim?.alphaTarget(0);
    }
    if (!mouseMoved && dragging) onNodeClick(e, dragging);
    if (!mouseMoved && !dragging) selection.set(new Set());  // bg click
    dragging = null; panning = null; mouseDown = false;
  }

  function onNodeClick(e, node) {
    if (e.shiftKey) {
      if (node.fx != null && $pinned.has(node.id)) {
        delete node.fx; delete node.fy;
        pinned.update(m => { m.delete(node.id); return new Map(m); });
      } else {
        node.fx = node.x; node.fy = node.y;
        pinned.update(m => { m.set(node.id, { x: node.x, y: node.y }); return new Map(m); });
      }
      sim?.alpha(0.2).restart();
      return;
    }
    selection.update(s => {
      const n = new Set(s);
      if (n.has(node.id)) n.delete(node.id); else n.add(node.id);
      return n;
    });
    sim?.alpha(0.2).restart();
  }

  function resizeCanvas() {
    const dpr = window.devicePixelRatio || 1;
    const r = canvas.getBoundingClientRect();
    width = r.width; height = r.height;
    canvas.width  = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    render();
  }

  onMount(() => {
    ctx = canvas.getContext('2d');
    resizeCanvas();
    const ro = new ResizeObserver(resizeCanvas);
    ro.observe(canvas);
    return () => ro.disconnect();
  });

  onDestroy(() => sim?.stop());
</script>

<canvas bind:this={canvas}
        on:wheel={onWheel}
        on:pointerdown={onPointerDown}
        on:pointermove={onPointerMove}
        on:pointerup={onPointerUp}
        on:pointerleave={() => { mouseDown = false; dragging = null; panning = null; }} />

<style>
  canvas { display: block; width: 100%; height: 100%;
           cursor: grab; touch-action: none; }
  canvas:active { cursor: grabbing; }
</style>
