import { writable, derived } from 'svelte/store';

// Which node class is the "primary" in the current view.
// Papers mode: each node is a paper, colored by field.
// Faculty mode: each node is a faculty member, colored by dominant field.
// Schools mode: each node is a school, colored by dominant field.
export const mode = writable('papers');

// Papers mode filters
export const paperFilters = writable({
  minCites: 50,          // only render papers with ≥ this many citations
  topPerFaculty: 10,     // cap per faculty to keep the sim manageable
  showFacultyLayer: true,
  showSchoolLayer:  true,
});

// Faculty mode filters
export const facultyFilters = writable({
  minPapers: 3,
  showSchoolLayer: true,
});

// Selection (ids) — selected nodes get pulled together.
export const selection = writable(new Set());
export const selectionStrength = writable(0.3);

// Pinned nodes — fixed position
export const pinned = writable(new Map());

// Hover (for sidebar detail)
export const hovered = writable(null);

// Field visibility filter — toggle off an entire field's papers at once.
export const fieldFilter = writable({ enabled: new Set() });  // empty = all fields visible

// ---- Favorites ----
// Two distinct layers:
//   userFavorites    — writable, persisted to localStorage. User stars.
//   machineFavorites — readable, loaded from /data/machine_favorites.json.
//                       Algorithmically curated (e.g. quant-finance relevant).
// Filter mode controls which are visible in the list.

const USER_FAV_KEY = 'pathlab.favorites.user.v1';

function loadPersistedUserFavs() {
  try {
    const raw = localStorage.getItem(USER_FAV_KEY);
    if (raw) return new Set(JSON.parse(raw));
  } catch {}
  return new Set();
}

export const userFavorites    = writable(loadPersistedUserFavs());
export const machineFavorites = writable(new Set());

userFavorites.subscribe(s => {
  try { localStorage.setItem(USER_FAV_KEY, JSON.stringify([...s])); } catch {}
});

export async function loadMachineFavorites() {
  try {
    const r = await fetch('/data/machine_favorites.json');
    if (!r.ok) return 0;
    const ids = await r.json();
    if (!Array.isArray(ids)) return 0;
    machineFavorites.set(new Set(ids));
    return ids.length;
  } catch { return 0; }
}

export function toggleUserFavorite(id) {
  userFavorites.update(s => {
    const n = new Set(s);
    n.has(id) ? n.delete(id) : n.add(id);
    return n;
  });
}

// Two independent toggles. If both off → show all. Else show the union.
export const filterUserFav    = writable(false);
export const filterMachineFav = writable(false);

// ---- Reading / watching tracker ----
// Persisted to localStorage. Keyed by item id.
// Item shape:
//   { id, title, author, type, url, source, status, addedAt, notes }
//   status: 'next' | 'reading' | 'done'
const TRACKER_KEY = 'pathlab.tracker.v1';

function loadTracker() {
  try {
    const raw = localStorage.getItem(TRACKER_KEY);
    if (raw) {
      const arr = JSON.parse(raw);
      return new Map(arr.map(i => [i.id, i]));
    }
  } catch {}
  return new Map();
}

export const trackerItems = writable(loadTracker());
trackerItems.subscribe(m => {
  try { localStorage.setItem(TRACKER_KEY, JSON.stringify([...m.values()])); } catch {}
});

export function addToTracker(item) {
  if (!item || !item.id) return;
  trackerItems.update(m => {
    if (!m.has(item.id)) {
      const n = new Map(m);
      n.set(item.id, { status: 'next', addedAt: Date.now(), ...item });
      return n;
    }
    return m;
  });
}

export function setTrackerStatus(id, status) {
  trackerItems.update(m => {
    if (!m.has(id)) return m;
    const n = new Map(m);
    n.set(id, { ...n.get(id), status });
    return n;
  });
}

export function removeFromTracker(id) {
  trackerItems.update(m => {
    if (!m.has(id)) return m;
    const n = new Map(m);
    n.delete(id);
    return n;
  });
}

export function updateTrackerNotes(id, notes) {
  trackerItems.update(m => {
    if (!m.has(id)) return m;
    const n = new Map(m);
    n.set(id, { ...n.get(id), notes });
    return n;
  });
}
