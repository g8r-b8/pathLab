import {
  forceSimulation, forceManyBody, forceLink, forceCenter,
  forceX, forceY, forceCollide,
} from 'd3-force';

// School + faculty get distinctive non-paper colors so they read as
// structure, not data. Papers get their field color from the data.
export const SCHOOL_COLOR  = '#ffffff';
export const FACULTY_COLOR = '#7a819a';
export const UNKNOWN_COLOR = '#555c6a';

export const RADIUS = { paper: 3, faculty: 6, school: 11 };

export function nodeColor(n) {
  if (n.type === 'school')  return SCHOOL_COLOR;
  if (n.type === 'faculty') return n.color || FACULTY_COLOR;
  /* paper */                return n.color || UNKNOWN_COLOR;
}
export function nodeRadius(n) { return RADIUS[n.type] ?? 4; }

// --------------------------------------------------------------------------
// Mode-specific graph builders — return { activeNodes, activeLinks }.

export function buildPapersGraph({ data, filters, fieldFilter }) {
  const { papers, faculty, schools, paper_faculty, faculty_school } = data;

  // First, filter papers by citation + (maybe) field-filter.
  const fieldSet = fieldFilter.enabled;
  const keptPapers = papers.filter(p =>
    (p.cites || 0) >= filters.minCites &&
    (fieldSet.size === 0 || fieldSet.has(p.field)));

  // Enforce top-N per faculty.
  const byFac = new Map();
  for (const p of keptPapers) {
    const k = `${p.school}::${p.faculty}`;
    if (!byFac.has(k)) byFac.set(k, []);
    byFac.get(k).push(p);
  }
  const finalPapers = [];
  for (const arr of byFac.values()) {
    arr.sort((a, b) => (b.cites || 0) - (a.cites || 0));
    finalPapers.push(...arr.slice(0, filters.topPerFaculty));
  }

  const paperIds = new Set(finalPapers.map(p => p.id));
  const facultyKeys = new Set(finalPapers.map(p => `${p.school}::${p.faculty}`));
  const activeFaculty = filters.showFacultyLayer
    ? faculty.filter(f => facultyKeys.has(`${f.school}::${f.label}`))
    : [];
  const schoolIds = new Set(activeFaculty.map(f => `school::${f.school}`));
  const activeSchools = filters.showSchoolLayer
    ? schools.filter(s => schoolIds.has(s.id))
    : [];

  const activeNodes = [...finalPapers, ...activeFaculty, ...activeSchools];
  const ids = new Set(activeNodes.map(n => n.id));

  const activeLinks = [];
  for (const e of paper_faculty) {
    if (ids.has(e.source) && ids.has(e.target))
      activeLinks.push({ ...e, kind: 'paper_faculty' });
  }
  if (filters.showSchoolLayer) {
    for (const e of faculty_school) {
      if (ids.has(e.source) && ids.has(e.target))
        activeLinks.push({ ...e, kind: 'faculty_school' });
    }
  }
  return { activeNodes, activeLinks };
}

export function buildFacultyGraph({ data, filters, fieldFilter }) {
  const { faculty, schools, faculty_school } = data;
  const fieldSet = fieldFilter.enabled;

  const activeFaculty = faculty.filter(f =>
    (f.papers || 0) >= filters.minPapers &&
    (fieldSet.size === 0 || fieldSet.has(f.dominant_field)));

  const schoolIds = new Set(activeFaculty.map(f => `school::${f.school}`));
  const activeSchools = filters.showSchoolLayer
    ? schools.filter(s => schoolIds.has(s.id)) : [];

  const activeNodes = [...activeFaculty, ...activeSchools];
  const ids = new Set(activeNodes.map(n => n.id));

  const activeLinks = [];
  if (filters.showSchoolLayer) {
    for (const e of faculty_school) {
      if (ids.has(e.source) && ids.has(e.target))
        activeLinks.push({ ...e, kind: 'faculty_school' });
    }
  }
  return { activeNodes, activeLinks };
}

export function buildSchoolsGraph({ data, fieldFilter }) {
  const { schools } = data;
  const fieldSet = fieldFilter.enabled;
  const activeSchools = schools.filter(s =>
    fieldSet.size === 0 || fieldSet.has(s.dominant_field));
  // No edges in pure schools view — just bubbles
  return { activeNodes: activeSchools, activeLinks: [] };
}

// --------------------------------------------------------------------------
export function buildSim({ activeNodes, activeLinks,
                           selection, selectionStrength,
                           width, height }) {
  const sim = forceSimulation(activeNodes)
    .force('charge', forceManyBody().strength(-40).distanceMax(400))
    .force('center', forceCenter(width / 2, height / 2).strength(0.02))
    .force('collide', forceCollide().radius(n => nodeRadius(n) + 1.5).iterations(2))
    .force('link', forceLink(activeLinks)
      .id(n => n.id)
      .distance(l => l.kind === 'faculty_school' ? 180 : 40)
      .strength(l => l.kind === 'faculty_school' ? 0.2 : 0.7));

  if (selection.size > 1) {
    const sel = activeNodes.filter(n => selection.has(n.id));
    if (sel.length > 1) {
      const cx = sel.reduce((s, n) => s + (n.x || width/2), 0) / sel.length;
      const cy = sel.reduce((s, n) => s + (n.y || height/2), 0) / sel.length;
      sim
        .force('pullX', forceX(cx).strength(n => selection.has(n.id) ? selectionStrength : 0))
        .force('pullY', forceY(cy).strength(n => selection.has(n.id) ? selectionStrength : 0));
    }
  }
  sim.alphaDecay(0.03); // settle a touch faster for big graphs
  return sim;
}
