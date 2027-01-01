// Fliega plugin showcase. Renders data/plugins.json; no dependencies.

const BRANCHES = ['4.5', '5.0', '5.1', '5.2', '5.3'];

const CATEGORIES = [
  { key: 'assessment', name: 'Assessment & Question Types', color: 'assessment' },
  { key: 'security', name: 'Exam Security & Proctoring', color: 'security' },
  { key: 'ai', name: 'AI & Study Tools', color: 'ai' },
  { key: 'formats', name: 'Course Formats & Blocks', color: 'formats' },
  { key: 'admin', name: 'Admin & Dev Utilities', color: 'admin' },
];
const BY_NAME = new Map(CATEGORIES.map((c) => [c.name, c]));
const BY_KEY = new Map(CATEGORIES.map((c) => [c.key, c]));

// Frankenstyle type -> install directory, relative to the Moodle code root.
const TYPE_DIRS = {
  mod: 'mod', block: 'blocks', local: 'local', tool: 'admin/tool', report: 'report', theme: 'theme',
  format: 'course/format', qtype: 'question/type', qbank: 'question/bank', qbehaviour: 'question/behaviour',
  quiz: 'mod/quiz/report', quizaccess: 'mod/quiz/accessrule', assignfeedback: 'mod/assign/feedback',
  assignsubmission: 'mod/assign/submission', filter: 'filter', auth: 'auth', enrol: 'enrol',
  availability: 'availability/condition', repository: 'repository', tiny: 'lib/editor/tiny/plugins',
  aiprovider: 'ai/provider', aiplacement: 'ai/placement', customfield: 'customfield/field',
  logstore: 'admin/tool/log/store', message: 'message/output', paygw: 'payment/gateway',
  gradereport: 'grade/report', gradepenalty: 'grade/penalty', dataformat: 'dataformat',
};

const MATURITY_RANK = { stable: 0, rc: 1, beta: 2, alpha: 3 };

const $ = (id) => document.getElementById(id);
const state = { category: 'all', q: '', sort: 'featured' };
let plugins = [];
let loaded = false;
let lastFocus = null;

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === 'class') node.className = v;
    else if (k === 'style') node.style.cssText = v;
    else if (k.startsWith('data-') || k.startsWith('aria-') || k === 'role') node.setAttribute(k, v);
    else node[k] = v;
  }
  for (const c of children.flat()) {
    if (c != null && c !== false) node.append(c);
  }
  return node;
}

export function moodleChips(range) {
  const m = /^(\d+\.\d+)(?:\s*[–-]\s*(\d+\.\d+)|(\+))?$/.exec((range || '').trim());
  if (!m) return range ? [range] : [];
  const lo = BRANCHES.indexOf(m[1]);
  if (lo < 0) return [range];
  if (m[3]) return BRANCHES.slice(lo);
  if (!m[2]) return [m[1]];
  const hi = BRANCHES.indexOf(m[2]);
  return hi < 0 ? [range] : BRANCHES.slice(lo, hi + 1);
}

export function installPath(component) {
  const i = component.indexOf('_');
  const type = component.slice(0, i);
  const name = component.slice(i + 1);
  return `${TYPE_DIRS[type] || type}/${name}`;
}

// A plugin of a suite repository lives in a folder: clone the suite, copy that folder.
export function installCommand(p) {
  const target = installPath(p.component);
  if (!p.path) return `git clone ${p.repo_url}.git ${target}`;
  const temp = `/tmp/${p.repo_url.split('/').pop()}`;
  return `git clone ${p.repo_url}.git ${temp} && cp -R ${temp}/${p.path} ${target}`;
}

export function matches(p, q) {
  if (!q) return true;
  const hay = [p.title, p.component, p.summary, p.category, ...(p.features || []), ...(p.topics || [])]
    .join(' ').toLowerCase();
  return q.toLowerCase().split(/\s+/).filter(Boolean).every((t) => hay.includes(t));
}

export function sortPlugins(list, mode) {
  const out = list.slice();
  if (mode === 'alpha') {
    out.sort((a, b) => a.title.localeCompare(b.title));
  } else if (mode === 'updated') {
    out.sort((a, b) => (b.updated || '').localeCompare(a.updated || '') || a.title.localeCompare(b.title));
  } else {
    // Featured: flagged in overrides first, then mature releases, then catalog order.
    out.sort((a, b) => (b.featured ? 1 : 0) - (a.featured ? 1 : 0)
      || (MATURITY_RANK[a.maturity] ?? 9) - (MATURITY_RANK[b.maturity] ?? 9)
      || a._i - b._i);
  }
  return out;
}

function catOf(p) {
  return BY_NAME.get(p.category) || CATEGORIES[CATEGORIES.length - 1];
}

function icon(p, cls) {
  return el('img', {
    class: `icon ${cls}${p.icon_tile ? ' tile' : ''}`, src: p.icon, alt: '', width: 48, height: 48,
    loading: 'lazy', decoding: 'async',
  });
}

function themed(drawing) {
  return drawing[document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'];
}

function versionChips(p) {
  const pre = p.release && /-|^v?0\./.test(p.release);
  return [
    p.release && el('span', { class: `chip rel${pre ? ' pre' : ''}`, title: 'Latest release' }, p.release),
    ...moodleChips(p.moodle).map((v) => el('span', { class: 'chip', title: `Moodle ${v}` }, v)),
  ];
}

// Drawings fill the top of the card. These few have text so near to an edge that filling would cut it.
const WHOLE = new Set(['moodle-qtype_annotate', 'moodle-local_quiztimersync', 'moodle-filter_lumina',
  'moodle-availability_icpro', 'moodle-enrol_seatvoucher', 'moodle-format_skilltree']);

// Cards are kept between searches: a new image would play the animation of its drawing again at every key.
const cards = new Map();

function cardAt(p, i) {
  if (!cards.has(p.slug)) cards.set(p.slug, card(p));
  const node = cards.get(p.slug);
  node.style.cssText = `--c: var(--c-${catOf(p).color}); animation-delay: ${Math.min(i, 12) * 25}ms`;
  return node;
}

function showCardDrawings() {
  for (const p of plugins) {
    const img = p.drawing && cards.get(p.slug)?.querySelector('.card-drawing');
    if (img) img.src = themed(p.drawing);
  }
}

function card(p) {
  const node = el('article', { class: 'card', 'data-slug': p.slug },
  p.drawing && el('img', {
    class: `card-drawing${WHOLE.has(p.slug) ? ' whole' : ''}`, alt: '', width: p.drawing.width, height: p.drawing.height,
    loading: 'lazy', decoding: 'async', src: themed(p.drawing),
  }),
  el('div', { class: 'card-head' },
    icon(p, ''),
    el('div', {},
      el('h2', {}, p.title),
      el('code', { class: 'code-pill' }, p.component))),
  el('div', {}, el('span', { class: 'badge' }, p.category)),
  el('p', { class: 'summary' }, p.summary),
  el('div', { class: 'chips', 'aria-label': 'Release and supported Moodle versions' }, versionChips(p)),
  el('div', { class: 'card-foot' },
    el('button', { class: 'btn sm', type: 'button', 'data-open': p.slug, 'aria-label': `Details for ${p.title}` }, 'Details'),
    el('a', { class: 'btn sm', href: p.source_url || p.repo_url, rel: 'noopener', 'aria-label': `${p.title} on GitHub` }, 'GitHub'),
    p.updated && el('span', { class: 'updated' }, `Updated ${p.updated}`)));
  return node;
}

function renderPills(searched) {
  const counts = new Map(CATEGORIES.map((c) => [c.key, 0]));
  for (const p of searched) counts.set(catOf(p).key, counts.get(catOf(p).key) + 1);
  const pills = [{ key: 'all', name: 'All', n: searched.length }]
    .concat(CATEGORIES.map((c) => ({ ...c, n: counts.get(c.key) })));
  $('pills').replaceChildren(...pills.map((c) => el('button', {
    class: 'pill', type: 'button', role: 'tab', 'data-cat': c.key, 'aria-controls': 'grid',
    'aria-selected': String(state.category === c.key),
    style: c.color ? `--c: var(--c-${c.color})` : '',
  }, c.color && el('span', { class: 'dot', 'aria-hidden': 'true' }), c.name, el('span', { class: 'n' }, String(c.n)))));
}

function render() {
  const searched = plugins.filter((p) => matches(p, state.q));
  const shown = sortPlugins(
    state.category === 'all' ? searched : searched.filter((p) => catOf(p).key === state.category),
    state.sort,
  );
  renderPills(searched);
  $('grid').replaceChildren(...shown.map(cardAt));
  $('empty').hidden = shown.length > 0;
  const where = state.category === 'all' ? '' : ` in ${BY_KEY.get(state.category).name}`;
  const what = state.q ? ` matching “${state.q}”` : '';
  $('result-line').textContent = `${shown.length} ${shown.length === 1 ? 'plugin' : 'plugins'}${where}${what}`;
}

function syncUrl() {
  const params = new URLSearchParams();
  if (state.category !== 'all') params.set('category', state.category);
  if (state.q) params.set('q', state.q);
  if (state.sort !== 'featured') params.set('sort', state.sort);
  const qs = params.toString();
  const hash = location.hash.startsWith('#plugin=') ? location.hash : '';
  history.replaceState(null, '', `${location.pathname}${qs ? `?${qs}` : ''}${hash}`);
}

function readUrl() {
  const params = new URLSearchParams(location.search);
  const cat = params.get('category');
  state.category = BY_KEY.has(cat) ? cat : 'all';
  state.q = (params.get('q') || '').slice(0, 100);
  state.sort = ['featured', 'updated', 'alpha'].includes(params.get('sort')) ? params.get('sort') : 'featured';
  $('q').value = state.q;
  $('sort').value = state.sort;
}

function update(patch) {
  Object.assign(state, patch);
  // Before the catalog is there, the choice is only kept: "no plugins match" would be wrong.
  if (loaded) render();
  syncUrl();
}

/* Drawer */

let drawing = null;

function showDrawing() {
  const img = $('d-drawing');
  img.hidden = !drawing;
  if (!drawing) {
    img.removeAttribute('src');
    return;
  }
  img.width = drawing.width;
  img.height = drawing.height;
  img.src = themed(drawing);
}

function featureItem(text) {
  const m = /^([^.:]{3,60})[.:]\s+(.+)$/.exec(text);
  return el('li', {}, m ? [el('strong', {}, m[1]), `. ${m[2]}`] : text);
}

// Counts an opened plugin as an event in GoatCounter. Its script loads on its own: a link with #plugin= can open the
// panel first, and a blocker may keep the script away. Counting must never disturb the page.
function countView(p) {
  const send = () => {
    try {
      window.goatcounter.count({ path: `plugin/${p.component}`, title: p.title, event: true });
    } catch { /* the script reads localStorage, which a browser can refuse */ }
  };
  if (window.goatcounter?.count) send();
  else document.querySelector('script[data-goatcounter]')?.addEventListener('load', send, { once: true });
}

function openDrawer(slug, { push = true } = {}) {
  const p = plugins.find((x) => x.slug === slug);
  if (!p) return;
  const c = catOf(p);
  const drawer = $('drawer');
  drawer.style.setProperty('--c', `var(--c-${c.color})`);
  const img = $('d-icon');
  img.src = p.icon;
  img.className = `icon lg${p.icon_tile ? ' tile' : ''}`;
  drawing = p.drawing || null;
  showDrawing();
  $('d-title').textContent = p.title;
  $('d-component').textContent = p.component;
  $('d-meta').replaceChildren(
    el('span', { class: 'badge', style: `--c: var(--c-${c.color})` }, p.category),
    p.maturity && el('span', { class: 'chip' }, p.maturity),
    ...versionChips(p),
  );
  $('d-summary').textContent = p.summary;
  const features = p.features || [];
  $('d-features').replaceChildren(...features.map(featureItem));
  $('d-features').previousElementSibling.hidden = features.length === 0;
  $('d-cmd').textContent = installCommand(p);
  $('d-copy').textContent = 'Copy';
  $('d-repo').href = p.source_url || p.repo_url;
  $('d-releases').hidden = !p.releases_url;
  $('d-releases').href = p.releases_url || '';
  $('d-issues').href = `${p.repo_url}/issues`;

  if (drawer.hidden) lastFocus = document.activeElement;
  drawer.hidden = false;
  $('scrim').hidden = false;
  document.body.classList.add('locked');
  drawer.querySelector('.drawer-body').scrollTop = 0;
  drawer.focus();
  if (push) history.replaceState(null, '', `${location.pathname}${location.search}#plugin=${p.slug}`);
  countView(p);
}

function closeDrawer() {
  if ($('drawer').hidden) return;
  $('drawer').hidden = true;
  $('scrim').hidden = true;
  document.body.classList.remove('locked');
  history.replaceState(null, '', `${location.pathname}${location.search}`);
  if (lastFocus && document.contains(lastFocus)) lastFocus.focus();
}

// Slug in an address of the form #plugin=<slug>, which other sites link to. A cut address opens nothing.
function slugFromHash() {
  const m = /^#plugin=(.+)$/.exec(location.hash);
  if (!m) return null;
  try {
    return decodeURIComponent(m[1]);
  } catch {
    return null;
  }
}

function trapFocus(e) {
  const items = [...$('drawer').querySelectorAll('button, a[href]')].filter((n) => !n.closest('[hidden]'));
  if (!items.length) return;
  const first = items[0];
  const last = items[items.length - 1];
  if (e.shiftKey && (document.activeElement === first || document.activeElement === $('drawer'))) {
    e.preventDefault();
    last.focus();
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault();
    first.focus();
  }
}

async function copyCommand() {
  const text = $('d-cmd').textContent;
  let done = true;
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    // Without the right to the clipboard the command stays selected, ready for the keyboard.
    const range = document.createRange();
    range.selectNodeContents($('d-cmd'));
    getSelection().removeAllRanges();
    getSelection().addRange(range);
    done = document.execCommand('copy');
  }
  $('d-copy').textContent = done ? 'Copied' : 'Selected';
  setTimeout(() => { $('d-copy').textContent = 'Copy'; }, 1600);
}

/* Theme */

function applyThemeLabel() {
  const dark = document.documentElement.dataset.theme === 'dark';
  $('theme').setAttribute('aria-label', dark ? 'Switch to light theme' : 'Switch to dark theme');
  document.querySelector('meta[name="theme-color"]').content = dark ? '#0B0F19' : '#F8FAFC';
}

function toggleTheme() {
  const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem('theme', next); } catch { /* private mode */ }
  applyThemeLabel();
  showDrawing();
  showCardDrawings();
}

/* Wiring */

function bind() {
  let timer;
  $('q').addEventListener('input', (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => update({ q: e.target.value.trim() }), 60);
  });
  $('sort').addEventListener('change', (e) => update({ sort: e.target.value }));
  $('pills').addEventListener('click', (e) => {
    const b = e.target.closest('[data-cat]');
    if (b) update({ category: b.dataset.cat });
  });
  $('pills').addEventListener('keydown', (e) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    const tabs = [...$('pills').children];
    const i = tabs.indexOf(document.activeElement);
    if (i < 0) return;
    const next = tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length];
    update({ category: next.dataset.cat });
    $('pills').querySelector(`[data-cat="${next.dataset.cat}"]`).focus();
  });
  $('clear').addEventListener('click', () => {
    $('q').value = '';
    update({ q: '', category: 'all' });
    $('q').focus();
  });

  const grid = $('grid');
  grid.addEventListener('click', (e) => {
    if (e.target.closest('a')) return;
    const c = e.target.closest('.card');
    if (c) openDrawer(c.dataset.slug);
  });
  grid.addEventListener('pointermove', (e) => {
    const c = e.target.closest('.card');
    if (!c) return;
    const r = c.getBoundingClientRect();
    c.style.setProperty('--mx', `${e.clientX - r.left}px`);
    c.style.setProperty('--my', `${e.clientY - r.top}px`);
  });

  $('d-close').addEventListener('click', closeDrawer);
  $('scrim').addEventListener('click', closeDrawer);
  $('d-copy').addEventListener('click', copyCommand);
  $('theme').addEventListener('click', toggleTheme);

  document.addEventListener('keydown', (e) => {
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName);
    if (!$('drawer').hidden) {
      if (e.key === 'Escape') closeDrawer();
      else if (e.key === 'Tab') trapFocus(e);
      return;
    }
    if ((e.key === 'k' && (e.metaKey || e.ctrlKey)) || (e.key === '/' && !typing)) {
      e.preventDefault();
      $('q').focus();
      $('q').select();
    } else if (e.key === 'Escape' && document.activeElement === $('q') && $('q').value) {
      $('q').value = '';
      update({ q: '' });
    }
  });
  window.addEventListener('hashchange', () => {
    const slug = slugFromHash();
    if (slug) openDrawer(slug, { push: false });
    else closeDrawer();
  });

  if (/Mac|iPhone|iPad/.test(navigator.platform)) $('kbd-hint').textContent = '⌘K';
}

async function init() {
  applyThemeLabel();
  bind();
  readUrl();
  $('result-line').textContent = 'Loading the catalog…';
  try {
    const res = await fetch('data/plugins.json', { cache: 'no-cache', signal: AbortSignal.timeout(20000) });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    plugins = data.plugins.map((p, i) => ({ ...p, _i: i }));
    $('total-count').textContent = String(plugins.length);
    $('stat-plugins').textContent = String(plugins.length);
    $('stat-stable').textContent = String(plugins.filter((p) => p.maturity === 'stable').length);
    if (data.generated) $('generated').textContent = `Catalog updated ${data.generated.slice(0, 10)}.`;
  } catch {
    $('result-line').textContent = 'The plugin catalog could not be loaded. Please reload the page.';
    return;
  }
  loaded = true;
  render();
  const pill = $('pills').querySelector('[aria-selected="true"]');
  if (pill) $('pills').scrollLeft = pill.offsetLeft - 14;
  const slug = slugFromHash();
  if (slug) openDrawer(slug, { push: false });
}

if (typeof document !== 'undefined') init();
