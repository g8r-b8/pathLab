const base = '/data';

async function j(path) {
  const r = await fetch(`${base}/${path}`);
  if (!r.ok) throw new Error(`failed to load ${path}`);
  return r.json();
}

export async function loadAll() {
  const [schools, faculty, papers, fields_meta,
         paper_faculty, faculty_school] = await Promise.all([
    j('schools.json'), j('faculty.json'), j('papers.json'),
    j('fields_meta.json'),
    j('paper_faculty.json'), j('faculty_school.json'),
  ]);
  return { schools, faculty, papers, fields_meta, paper_faculty, faculty_school };
}
