// LivreConvert - frontend genérico. Monta lista, barra lateral e formulários a partir de /api/tools.
// Todo texto vindo da API ou de nomes de arquivo entra no DOM via textContent.

const SVGNS = 'http://www.w3.org/2000/svg';

// Ícones: Lucide (https://lucide.dev, licença ISC), viewBox 24x24, traço 1.75.
// Cada valor é uma lista separada por "|". Item sem prefixo = path "d"; "c:cx,cy,r" = circle;
// "r:x,y,w,h,rx" = rect; "l:x1,y1,x2,y2" = line.
const FILE_BODY = 'M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z|M14 2v4a2 2 0 0 0 2 2h4';
const IMG = 'r:3,3,18,18,2|c:9,9,2|m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21';
const ICONS = {
  files: 'M20 7h-3a2 2 0 0 1-2-2V2|M9 18a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h7l4 4v10a2 2 0 0 1-2 2Z|M3 7.6v12.8A1.6 1.6 0 0 0 4.6 22h9.8',
  scissors: 'c:6,6,3|M8.12 8.12 12 12|M20 4 8.12 15.88|c:6,18,3|M14.8 14.8 20 20',
  'file-minus': `${FILE_BODY}|M9 15h6`,
  'file-output': 'M4 22h14a2 2 0 0 0 2-2V7l-5-5H6a2 2 0 0 0-2 2v4|M14 2v4a2 2 0 0 0 2 2h4|M2 15h10|m9 18 3-3-3-3',
  trash: 'M3 6h18|M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6|M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2|l:10,11,10,17|l:14,11,14,17',
  'rotate-cw': 'M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8|M21 3v5h-5',
  'arrow-up-down': 'm21 16-4 4-4-4|M17 20V4|m3 8 4-4 4 4|M7 4v16',
  minimize: 'm14 10 7-7|M20 10h-6V4|m3 21 7-7|M4 14h6v6',
  wrench: 'M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z',
  lock: 'r:3,11,18,11,2|M7 11V7a5 5 0 0 1 10 0v4',
  unlock: 'r:3,11,18,11,2|M7 11V7a5 5 0 0 1 9.9-1',
  droplet: 'M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z',
  'list-ordered': 'M10 12h11|M10 18h11|M10 6h11|M4 10h2|M4 6h1v4|M6 18H4c0-1 2-2 2-3s-1-1.5-2-1',
  image: IMG,
  images: 'M18 22H4a2 2 0 0 1-2-2V6|m22 13-1.296-1.296a2.41 2.41 0 0 0-3.408 0L11 18|c:12,8,2|r:6,2,16,16,2',
  'file-text': `${FILE_BODY}|M10 9H8|M16 13H8|M16 17H8`,
  'file-type': `${FILE_BODY}|M9 13v-1h6v1|M12 12v6|M11 18h2`,
  'file-spreadsheet': `${FILE_BODY}|M8 13h2|M14 13h2|M8 17h2|M14 17h2`,
  file: FILE_BODY,
  info: 'c:12,12,10|M12 16v-4|M12 8h.01',
  'refresh-cw': 'M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8|M21 3v5h-5|M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16|M8 16H3v5',
  scaling: 'M21 3 9 15|M12 3H3v18h18v-9|M16 3h5v5|M14 15H9v-5',
  search: 'c:11,11,8|m21 21-4.3-4.3',
  upload: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4|m17 8-5-5-5 5|M12 3v12',
  download: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4|m7 10 5 5 5-5|M12 15V3',
  check: 'M20 6 9 17l-5-5',
  x: 'M18 6 6 18|m6 6 12 12',
  'chevron-up': 'm18 15-6-6-6 6',
  'chevron-down': 'm6 9 6 6 6-6',
  'grip-vertical': 'c:9,12,1|c:9,5,1|c:9,19,1|c:15,12,1|c:15,5,1|c:15,19,1',
  sun: 'c:12,12,4|M12 2v2|M12 20v2|m4.93 4.93 1.41 1.41|m17.66 17.66 1.41 1.41|M2 12h2|M20 12h2|m6.34 17.66-1.41 1.41|m19.07 4.93-1.41 1.41',
  moon: 'M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z',
  monitor: 'r:2,3,20,14,2|l:8,21,16,21|l:12,17,12,21',
  'arrow-left': 'm12 19-7-7 7-7|M19 12H5',
  menu: 'l:4,12,20,12|l:4,6,20,6|l:4,18,20,18',
  'folder-open': 'm6 14 1.5-2.9A2 2 0 0 1 9.3 10H20a2 2 0 0 1 1.9 2.6l-1.6 6.4a2 2 0 0 1-1.9 1.5H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.7.9l.8 1.2a2 2 0 0 0 1.7.9H18a2 2 0 0 1 2 2v2',
  'triangle-alert': 'm21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3|M12 9v4|M12 17h.01',
  'circle-alert': 'c:12,12,10|l:12,8,12,12|l:12,16,12.01,16',
  'layout-grid': 'r:3,3,7,7,1|r:14,3,7,7,1|r:14,14,7,7,1|r:3,14,7,7,1',
};
// Nomes usados pelo catálogo (campo "icon") -> ícone Lucide.
const ICON_ALIAS = {
  merge: 'files', split: 'scissors', extract: 'file-output', delete: 'file-minus', rotate: 'rotate-cw',
  reorder: 'arrow-up-down', compress: 'minimize', repair: 'wrench', protect: 'lock', watermark: 'droplet',
  'page-numbers': 'list-ordered', numbers: 'list-ordered', 'to-images': 'images', 'images-to-pdf': 'image',
  text: 'file-text', 'to-text': 'file-text', docx: 'file-type', word: 'file-type', office: 'file-spreadsheet',
  convert: 'refresh-cw', resize: 'scaling', up: 'chevron-up', down: 'chevron-down', close: 'x',
  grip: 'grip-vertical', back: 'arrow-left',
};

function icon(name) {
  const svg = document.createElementNS(SVGNS, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '1.75');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', 'true');
  const has = (k) => Object.prototype.hasOwnProperty.call(ICONS, k);
  const key = has(name) ? name : (Object.prototype.hasOwnProperty.call(ICON_ALIAS, name) ? ICON_ALIAS[name] : 'file');
  for (const part of ICONS[key].split('|')) {
    let el;
    const tag = part.slice(0, 2);
    if (tag === 'c:') {
      const [cx, cy, r] = part.slice(2).split(',');
      el = document.createElementNS(SVGNS, 'circle');
      el.setAttribute('cx', cx); el.setAttribute('cy', cy); el.setAttribute('r', r);
    } else if (tag === 'r:') {
      const [x, y, w, hh, rx] = part.slice(2).split(',');
      el = document.createElementNS(SVGNS, 'rect');
      el.setAttribute('x', x); el.setAttribute('y', y); el.setAttribute('width', w); el.setAttribute('height', hh); el.setAttribute('rx', rx);
    } else if (tag === 'l:') {
      const [x1, y1, x2, y2] = part.slice(2).split(',');
      el = document.createElementNS(SVGNS, 'line');
      el.setAttribute('x1', x1); el.setAttribute('y1', y1); el.setAttribute('x2', x2); el.setAttribute('y2', y2);
    } else {
      el = document.createElementNS(SVGNS, 'path');
      el.setAttribute('d', part);
    }
    svg.appendChild(el);
  }
  return svg;
}

// ---------- utilidades ----------
function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'text') el.textContent = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
  }
  return el;
}

const $app = document.getElementById('app');
function mount(...kids) { $app.replaceChildren(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false)); }
const $live = document.getElementById('live');
const announce = (msg) => { $live.textContent = ''; setTimeout(() => { $live.textContent = msg; }, 30); };

function fmtSize(n) {
  if (!Number.isFinite(n)) return '-';
  if (n < 1024) return `${n} B`;
  const units = ['KB', 'MB', 'GB'];
  let v = n / 1024, i = 0;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(v < 10 ? 2 : 1).replace('.', ',')} ${units[i]}`;
}

const norm = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

function parseFilename(header) {
  if (!header) return null;
  let m = /filename\*\s*=\s*([^']*)'[^']*'([^;]+)/i.exec(header);
  if (m) {
    try { return decodeURIComponent(m[2].trim().replace(/^"|"$/g, '')); } catch { /* cai para filename= */ }
  }
  m = /filename\s*=\s*"((?:[^"\\]|\\.)*)"/i.exec(header);
  if (m) return m[1].replace(/\\(.)/g, '$1');
  m = /filename\s*=\s*([^;]+)/i.exec(header);
  return m ? m[1].trim() : null;
}

// ---------- tema (claro / escuro / sistema) ----------
const THEME_KEY = 'livreconvert-theme';
const $theme = document.getElementById('theme-toggle');
const THEME_ORDER = ['system', 'light', 'dark'];
const THEME_INFO = {
  system: ['monitor', 'Tema do sistema'],
  light: ['sun', 'Tema claro'],
  dark: ['moon', 'Tema escuro'],
};
function themePref() {
  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === 'light' || saved === 'dark') return saved;
  } catch { /* ignore */ }
  return 'system';
}
function applyTheme() {
  const pref = themePref();
  const dark = pref === 'dark' || (pref === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  const [ico, name] = THEME_INFO[pref];
  const next = THEME_INFO[THEME_ORDER[(THEME_ORDER.indexOf(pref) + 1) % 3]][1].toLowerCase();
  $theme.replaceChildren(icon(ico));
  const label = `${name}. Mudar para ${next}`;
  $theme.setAttribute('aria-label', label);
  $theme.title = label;
}
$theme.addEventListener('click', () => {
  const next = THEME_ORDER[(THEME_ORDER.indexOf(themePref()) + 1) % 3];
  try {
    if (next === 'system') localStorage.removeItem(THEME_KEY); else localStorage.setItem(THEME_KEY, next);
  } catch { /* ignore */ }
  applyTheme();
  announce(THEME_INFO[next][1]);
});
try { matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyTheme); } catch { /* ignore */ }
applyTheme();

// ---------- estado ----------
const state = { tools: [], health: null, filter: '', loaded: false, current: null };
const GROUPS = [['pdf', 'PDF'], ['convert', 'Converter'], ['image', 'Imagem'], ['security', 'Segurança']];
let cleanup = null; // revoga object URLs / aborta XHR da tela atual
let onFilter = null; // repinta a lista da tela atual quando a busca muda

async function loadData() {
  const [tools, health] = await Promise.all([
    fetch('/api/tools').then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); }),
    fetch('/api/health').then((r) => (r.ok ? r.json() : null)).catch(() => null),
  ]);
  if (!Array.isArray(tools)) throw new Error('Resposta inválida');
  state.tools = tools;
  state.health = health;
  state.loaded = true;
}

function toolDisabled(tool) {
  return tool.requires === 'libreoffice' && state.health && state.health.libreoffice === false;
}

function groupList() {
  const present = new Set(state.tools.map((t) => t.group));
  const list = GROUPS.filter(([id]) => present.has(id));
  for (const g of present) if (!GROUPS.some(([id]) => id === g)) list.push([g, String(g).charAt(0).toUpperCase() + String(g).slice(1)]);
  return list;
}
function matches(t) {
  const q = norm(state.filter).trim();
  return !q || norm(`${t.name} ${t.description}`).includes(q);
}
const toolHref = (t) => `#/tool/${encodeURIComponent(t.id)}`;

// ---------- barra lateral ----------
const $sidebar = document.getElementById('sidebar');
const $search = document.getElementById('q');

function paintSidebar() {
  const home = h('a', { class: 'side-item side-home', href: '#/', 'aria-current': state.current === null ? 'page' : null },
    icon('layout-grid'), h('span', { text: 'Todas as ferramentas' }));
  const scroll = h('div', { class: 'side-scroll' }, home);
  let any = false;
  for (const [gid, glabel] of groupList()) {
    const items = state.tools.filter((t) => t.group === gid && matches(t));
    if (!items.length) continue;
    any = true;
    const gh = h('h2', { class: 'side-group', id: `sg-${gid}`, text: glabel });
    const ul = h('ul', { class: 'side-list', 'aria-labelledby': `sg-${gid}` });
    for (const t of items) {
      const li = h('li');
      if (toolDisabled(t)) {
        li.appendChild(h('span', { class: 'side-item is-disabled', 'aria-disabled': 'true', title: 'Requer LibreOffice' },
          icon(t.icon), h('span', { text: t.name }), h('span', { class: 'sr-only', text: '. Requer LibreOffice' })));
      } else {
        li.appendChild(h('a', { class: 'side-item', href: toolHref(t), 'aria-current': state.current === t.id ? 'page' : null },
          icon(t.icon), h('span', { text: t.name })));
      }
      ul.appendChild(li);
    }
    scroll.append(gh, ul);
  }
  if (!any && state.loaded) scroll.appendChild(h('p', { class: 'side-empty', text: 'Nenhuma ferramenta encontrada.' }));
  const version = state.health && state.health.version ? ` ${state.health.version}` : '';
  const about = h('div', { class: 'side-about' },
    h('span', { text: `LivreConvert${version}, código aberto (MIT)` }),
    h('a', { href: 'https://github.com/RenanGoncalez08/livreconvert', target: '_blank', rel: 'noopener noreferrer', text: 'GitHub' }));
  $sidebar.replaceChildren(scroll, about);
}

// gaveta (telas estreitas)
const $drawerBtn = document.getElementById('drawer-toggle');
const $backdrop = document.getElementById('backdrop');
document.getElementById('drawer-icon').appendChild(icon('menu'));
document.getElementById('search-icon').appendChild(icon('search'));
const narrow = matchMedia('(max-width: 899px)');
function drawerOpen() { return document.body.classList.contains('drawer-open'); }
function setDrawer(open, restoreFocus = true) {
  document.body.classList.toggle('drawer-open', open);
  $drawerBtn.setAttribute('aria-expanded', String(open));
  $backdrop.hidden = !open;
  if (open) {
    const first = $sidebar.querySelector('a[href]');
    if (first) first.focus();
  } else if (restoreFocus && narrow.matches && $sidebar.contains(document.activeElement)) {
    $drawerBtn.focus();
  }
}
$drawerBtn.addEventListener('click', () => setDrawer(!drawerOpen()));
$backdrop.addEventListener('click', () => setDrawer(false));
$sidebar.addEventListener('click', (e) => { if (e.target.closest && e.target.closest('a[href^="#/"]')) setDrawer(false, false); });
narrow.addEventListener('change', () => { if (!narrow.matches) setDrawer(false, false); });
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && drawerOpen()) { e.preventDefault(); setDrawer(false); return; }
  if (e.key === 'Tab' && drawerOpen()) {
    const nodes = [$drawerBtn, ...$sidebar.querySelectorAll('a[href]')];
    const first = nodes[0], last = nodes[nodes.length - 1];
    if (!nodes.includes(document.activeElement)) { e.preventDefault(); first.focus(); }
    else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
});

// busca
function setFilter(v) {
  state.filter = v;
  paintSidebar();
  if (onFilter) onFilter();
}
$search.addEventListener('input', () => setFilter($search.value));
$search.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && $search.value) { e.preventDefault(); e.stopPropagation(); $search.value = ''; setFilter(''); }
  else if (e.key === 'Enter') {
    const first = state.tools.find((t) => matches(t) && !toolDisabled(t));
    if (first && state.filter.trim()) { location.hash = toolHref(first); }
  }
});
document.addEventListener('keydown', (e) => {
  const tag = (e.target && e.target.tagName) || '';
  const typing = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (e.target && e.target.isContentEditable);
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === 'k') { e.preventDefault(); $search.focus(); $search.select(); }
  else if (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); $search.focus(); $search.select(); }
});

// ---------- roteamento ----------
async function route() {
  if (cleanup) { cleanup(); cleanup = null; }
  onFilter = null;
  setDrawer(false, false);
  if (!state.loaded) {
    mount(h('div', { class: 'ws-inner' }, h('p', { class: 'muted', text: 'Carregando ferramentas…' })));
    try { await loadData(); } catch (e) { renderLoadError(); return; }
  }
  const m = /^#\/tool\/([^/?]+)/.exec(location.hash);
  let tool = null;
  if (m) {
    let id = m[1];
    try { id = decodeURIComponent(id); } catch { /* usa como veio */ }
    tool = state.tools.find((t) => t.id === id) || null;
  }
  state.current = tool ? tool.id : null;
  paintSidebar();
  if (tool) renderTool(tool); else renderHome(m ? 'Ferramenta não encontrada.' : null);
  $app.scrollTop = 0;
}

function errorStrip(title, message, fix) {
  return h('div', { class: 'strip strip-error', role: 'alert' },
    h('span', { class: 'strip-ico' }, icon('circle-alert')),
    h('div', { class: 'strip-body' },
      h('strong', { text: title }),
      message ? h('p', { text: message }) : null,
      fix ? h('p', { class: 'fix', text: fix }) : null));
}

function renderLoadError() {
  paintSidebar();
  mount(h('div', { class: 'ws-inner' },
    errorStrip('Não foi possível carregar as ferramentas', 'O servidor do LivreConvert não respondeu.',
      'Verifique se o LivreConvert está em execução e tente de novo.'),
    h('div', { class: 'row-actions' }, h('button', { class: 'btn', type: 'button', text: 'Tentar de novo', onclick: () => { state.loaded = false; route(); } }))));
}

// ---------- início ----------
function renderHome(warning) {
  document.title = 'LivreConvert';
  const list = h('div', { class: 'tool-groups' });
  const empty = h('p', { class: 'muted', text: 'Nenhuma ferramenta encontrada.', hidden: true });

  function paint(announceCount) {
    const kids = [];
    let total = 0;
    for (const [gid, glabel] of groupList()) {
      const items = state.tools.filter((t) => t.group === gid && matches(t));
      if (!items.length) continue;
      total += items.length;
      kids.push(h('section', { class: 'tool-group', 'aria-labelledby': `hg-${gid}` },
        h('h2', { id: `hg-${gid}`, text: glabel }),
        h('ul', { class: 'tool-rows' }, ...items.map(row))));
    }
    list.replaceChildren(...kids);
    empty.hidden = total > 0;
    if (announceCount) announce(`${plural(total, 'ferramenta', 'ferramentas')}`);
  }
  function row(t) {
    const disabled = toolDisabled(t);
    const body = [
      h('span', { class: 'row-ico' }, icon(t.icon)),
      h('span', { class: 'row-name', text: t.name }),
      h('span', { class: 'row-desc', text: t.description || '' }),
      disabled ? h('span', { class: 'badge', text: 'Requer LibreOffice' }) : null,
    ];
    if (disabled) return h('li', {}, h('div', { class: 'tool-row is-disabled', 'aria-disabled': 'true' }, ...body));
    return h('li', {}, h('a', { class: 'tool-row', href: toolHref(t) }, ...body));
  }

  onFilter = () => paint(true);
  mount(
    h('div', { class: 'ws-inner' },
      h('header', { class: 'page-head' },
        h('h1', { tabindex: '-1', id: 'page-title', text: 'Ferramentas' }),
        h('p', { text: 'Tudo roda neste computador. Nenhum arquivo sai dele.' })),
      warning ? errorStrip(warning, null, 'Escolha uma ferramenta na lista.') : null,
      list, empty));
  paint(false);
  document.getElementById('page-title').focus({ preventScroll: true });
}

// ---------- tela da ferramenta ----------
function renderTool(tool) {
  document.title = `${tool.name} - LivreConvert`;
  const multiple = !!tool.multiple;
  const minFiles = Math.max(1, Number.isFinite(tool.min_files) ? tool.min_files : 1);
  const accept = Array.isArray(tool.accept) ? tool.accept : [];
  const disabledTool = toolDisabled(tool);

  let files = [];
  let xhr = null;
  let resultUrl = null;
  let busy = false;

  cleanup = () => {
    if (xhr) { xhr.abort(); xhr = null; }
    if (resultUrl) { URL.revokeObjectURL(resultUrl); resultUrl = null; }
  };

  const fileInput = h('input', {
    type: 'file', id: 'file-input', accept: accept.join(','), multiple: multiple || null, hidden: true,
    onchange: (e) => { addFiles([...e.target.files]); e.target.value = ''; },
  });
  const formats = accept.length ? accept.map((a) => String(a).replace(/^\./, '').toUpperCase()).join(', ') : 'qualquer formato';
  const acceptLabel = `Formatos aceitos: ${formats}.${multiple ? ' Aceita vários arquivos.' : ''}`;
  const pick = h('button', { class: 'btn btn-secondary', type: 'button', text: multiple ? 'Escolher arquivos' : 'Escolher arquivo', onclick: () => fileInput.click() });
  const drop = h('div', { class: 'drop' },
    h('div', { class: 'drop-line' }, h('span', { class: 'drop-ico' }, icon('upload')),
      h('span', { text: multiple ? 'Solte arquivos aqui ou' : 'Solte o arquivo aqui ou' }), pick),
    h('p', { class: 'drop-formats', text: acceptLabel }),
    fileInput);
  for (const ev of ['dragenter', 'dragover']) drop.addEventListener(ev, (e) => { if (busy) return; e.preventDefault(); drop.classList.add('over'); });
  for (const ev of ['dragleave', 'drop']) drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('over'); });
  drop.addEventListener('drop', (e) => {
    if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) addFiles([...e.dataTransfer.files]);
  });

  const fileList = h('ul', { class: 'files', 'aria-label': 'Arquivos selecionados' });
  const emptyList = h('p', { class: 'files-empty', text: 'Nenhum arquivo selecionado.' });
  const fileNote = h('div', { 'aria-live': 'polite' });
  const fileSection = h('section', { class: 'section', 'aria-labelledby': 'sec-files' },
    h('h2', { id: 'sec-files', text: 'Arquivos' }), drop, fileNote, fileList, emptyList);

  // opções
  const optInputs = {};
  const options = Array.isArray(tool.options) ? tool.options : [];
  const optForm = h('form', { class: 'fields', novalidate: null, onsubmit: (e) => e.preventDefault() });
  for (const o of options) optForm.appendChild(buildField(o, optInputs));
  const optSection = options.length
    ? h('section', { class: 'section', 'aria-labelledby': 'sec-opts' }, h('h2', { id: 'sec-opts', text: 'Opções' }), optForm) : null;

  // barra de ações / resultado
  const spinner = h('span', { class: 'spinner', 'aria-hidden': 'true', hidden: true });
  const submitLabel = h('span', { text: tool.name });
  const submit = h('button', { class: 'btn btn-primary', type: 'button', onclick: start }, spinner, submitLabel);
  const clearBtn = h('button', { class: 'btn btn-secondary', type: 'button', text: 'Limpar', onclick: () => clearAll() });
  const cancelBtn = h('button', { class: 'btn btn-secondary', type: 'button', text: 'Cancelar', hidden: true, onclick: () => { if (xhr) xhr.abort(); } });
  const status = h('span', { class: 'status', 'aria-live': 'polite' });
  const progressFill = h('div', { class: 'progress-fill' });
  const progress = h('div', { class: 'progress', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': '0', 'aria-label': 'Progresso', hidden: true }, progressFill);
  const errorBox = h('div', { class: 'bar-error' });
  const barIn = h('div', { class: 'bar-in' }, submit, clearBtn, cancelBtn, status);
  const barArea = h('div', { class: 'bar-area' }, progress, errorBox, barIn);

  mount(
    h('div', { class: 'ws-inner' },
      h('header', { class: 'page-head' },
        h('h1', { tabindex: '-1', id: 'tool-title', text: tool.name }),
        h('p', { text: tool.description || '' })),
      disabledTool ? h('div', { class: 'strip strip-warn', role: 'status' },
        h('span', { class: 'strip-ico' }, icon('triangle-alert')),
        h('div', { class: 'strip-body' }, h('strong', { text: 'Requer LibreOffice' }),
          h('p', { text: 'Instale o LibreOffice neste computador para usar esta ferramenta.' }))) : null,
      fileSection, optSection),
    barArea);
  document.getElementById('tool-title').focus({ preventScroll: true });
  refresh();

  function acceptsFile(f) {
    if (!accept.length) return true;
    const name = f.name.toLowerCase();
    return accept.some((a) => {
      a = String(a).toLowerCase();
      if (a.startsWith('.')) return name.endsWith(a);
      if (a.endsWith('/*')) return (f.type || '').startsWith(a.slice(0, -1));
      return f.type === a;
    });
  }

  function addFiles(list) {
    if (busy) return;
    clearOutput();
    const ok = list.filter(acceptsFile);
    const rejected = list.length - ok.length;
    fileNote.replaceChildren();
    if (rejected) {
      fileNote.appendChild(errorStrip(`${plural(rejected, 'arquivo ignorado', 'arquivos ignorados')}`,
        `Formato não aceito. Use: ${formats}.`, null));
    }
    if (!ok.length) return;
    files = multiple ? files.concat(ok) : [ok[0]];
    refresh();
  }

  function clearOutput() { errorBox.replaceChildren(); }

  function clearAll() {
    if (busy) return;
    files = [];
    fileNote.replaceChildren();
    clearOutput();
    refresh();
  }

  function idleStatus() {
    if (files.length < minFiles) {
      return minFiles > 1 ? `Selecione pelo menos ${minFiles} arquivos.` : 'Selecione um arquivo para começar.';
    }
    const total = files.reduce((s, f) => s + f.size, 0);
    return `${plural(files.length, 'arquivo', 'arquivos')}, ${fmtSize(total)}`;
  }

  function refresh() {
    fileList.replaceChildren(...files.map((f, i) => fileItem(f, i)));
    emptyList.hidden = files.length > 0;
    fileList.hidden = files.length === 0;
    const ready = files.length >= minFiles && !disabledTool && !busy;
    submit.disabled = !ready;
    clearBtn.disabled = busy || files.length === 0;
    if (!busy) status.textContent = idleStatus();
  }

  function move(i, j) {
    if (j < 0 || j >= files.length || i === j) return;
    const [f] = files.splice(i, 1);
    files.splice(j, 0, f);
    refresh();
    announce(`${f.name} movido para a posição ${j + 1}`);
    const btn = fileList.children[j] && fileList.children[j].querySelector(`[data-dir="${j > i ? 'down' : 'up'}"]:not(:disabled)`);
    if (btn) btn.focus();
  }

  let dragIdx = null;
  function fileItem(f, i) {
    const li = h('li', { class: 'file', draggable: multiple && files.length > 1 ? 'true' : null });
    if (multiple && files.length > 1) {
      li.addEventListener('dragstart', (e) => { dragIdx = i; li.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', String(i)); });
      li.addEventListener('dragend', () => { dragIdx = null; li.classList.remove('dragging'); clearMarks(); });
      li.addEventListener('dragover', (e) => {
        if (dragIdx === null) return;
        e.preventDefault(); e.stopPropagation();
        const after = e.clientY > li.getBoundingClientRect().top + li.offsetHeight / 2;
        clearMarks(); li.classList.add(after ? 'drop-after' : 'drop-before');
      });
      li.addEventListener('drop', (e) => {
        if (dragIdx === null) return;
        e.preventDefault(); e.stopPropagation();
        const after = e.clientY > li.getBoundingClientRect().top + li.offsetHeight / 2;
        let to = i + (after ? 1 : 0);
        const from = dragIdx; dragIdx = null; clearMarks();
        if (from < to) to -= 1;
        move(from, to);
      });
    }
    const btns = h('div', { class: 'btns' });
    if (multiple && files.length > 1) {
      btns.append(
        h('button', { class: 'mini', type: 'button', 'data-dir': 'up', 'aria-label': `Mover ${f.name} para cima`, title: 'Mover para cima', disabled: i === 0 || busy || null, onclick: () => move(i, i - 1) }, icon('chevron-up')),
        h('button', { class: 'mini', type: 'button', 'data-dir': 'down', 'aria-label': `Mover ${f.name} para baixo`, title: 'Mover para baixo', disabled: i === files.length - 1 || busy || null, onclick: () => move(i, i + 1) }, icon('chevron-down')));
    }
    btns.append(h('button', {
      class: 'mini', type: 'button', 'aria-label': `Remover ${f.name}`, title: 'Remover', disabled: busy || null,
      onclick: () => { files.splice(i, 1); clearOutput(); refresh(); announce(`${f.name} removido`); },
    }, icon('x')));
    li.append(...[
      multiple && files.length > 1 ? h('span', { class: 'grip', 'aria-hidden': 'true' }, icon('grip-vertical')) : null,
      multiple ? h('span', { class: 'idx', text: `${i + 1}.` }) : null,
      h('span', { class: 'name', title: f.name, text: f.name }),
      h('span', { class: 'size', text: fmtSize(f.size) }),
      btns].filter(Boolean));
    return li;
  }
  function clearMarks() { for (const el of fileList.children) el.classList.remove('drop-before', 'drop-after'); }

  function setBusy(b) {
    busy = b;
    fileInput.disabled = b;
    pick.disabled = b;
    for (const el of Object.values(optInputs)) el.disabled = b;
    spinner.hidden = !b;
    cancelBtn.hidden = !b;
    clearBtn.hidden = b;
    submitLabel.textContent = b ? 'Processando…' : tool.name;
    refresh();
  }

  function start() {
    if (busy || files.length < minFiles) return;
    if (!optForm.checkValidity()) { optForm.reportValidity(); return; }
    clearOutput();
    resetResultUrl();

    const fd = new FormData();
    const field = tool.file_field || 'file';
    for (const f of files) fd.append(field, f, f.name);
    for (const o of options) {
      const el = optInputs[o.name];
      if (!el) continue;
      if (o.type === 'checkbox') fd.append(o.name, el.checked ? 'true' : 'false');
      else if (el.value !== '') fd.append(o.name, el.value);
    }
    const sizeBefore = files.reduce((s, f) => s + f.size, 0);

    progressFill.style.width = '0%';
    progress.setAttribute('aria-valuenow', '0');
    progress.hidden = false;
    setBusy(true);
    status.textContent = 'Enviando… 0%';

    xhr = new XMLHttpRequest();
    const req = xhr;
    req.open('POST', tool.endpoint);
    req.responseType = 'blob';
    req.upload.onprogress = (e) => {
      if (!e.lengthComputable) return;
      const pct = Math.round((e.loaded / e.total) * 100);
      progressFill.style.width = `${pct}%`;
      progress.setAttribute('aria-valuenow', String(pct));
      status.textContent = pct >= 100 ? 'Processando…' : `Enviando… ${pct}%`;
    };
    req.upload.onload = () => { progressFill.style.width = '100%'; status.textContent = 'Processando…'; announce('Processando'); };
    const finish = () => { xhr = null; progress.hidden = true; setBusy(false); };
    req.onerror = () => { finish(); showError('Não foi possível falar com o servidor', 'A conexão com o LivreConvert falhou.', 'Verifique se o aplicativo está em execução e tente de novo.'); };
    req.ontimeout = req.onerror;
    req.onabort = () => { finish(); status.textContent = 'Operação cancelada.'; };
    req.onload = async () => {
      const blob = req.response;
      const ctype = (req.getResponseHeader('Content-Type') || '').toLowerCase();
      const disp = req.getResponseHeader('Content-Disposition');
      const code = req.status;
      finish();
      if (code < 200 || code >= 300) {
        let msg = `O servidor respondeu com erro ${code}.`;
        try {
          const j = JSON.parse(await blob.text());
          if (j && typeof j.error === 'string') msg = j.error;
          else if (j && typeof j.detail === 'string') msg = j.detail;
        } catch { /* mantém mensagem genérica */ }
        showError('Não foi possível concluir', msg, 'Confira os arquivos e as opções e tente de novo.');
        return;
      }
      if (ctype.includes('application/json') && !disp) {
        try { showJson(JSON.parse(await blob.text())); } catch { showError('Não foi possível concluir', 'A resposta do servidor é inválida.', 'Tente de novo.'); }
        return;
      }
      showFile(blob, parseFilename(disp), sizeBefore, ctype);
    };
    req.send(fd);
  }

  function resetResultUrl() { if (resultUrl) { URL.revokeObjectURL(resultUrl); resultUrl = null; } }

  function showError(title, msg, fix) {
    errorBox.replaceChildren(errorStrip(title, msg, fix));
    announce(`Erro: ${msg}`);
  }

  // Mostra o resultado em fluxo normal, logo abaixo do cabeçalho; a barra de ações some até "Começar de novo".
  let resultBox = null;
  function showResult(section) {
    if (resultBox) resultBox.remove();
    resultBox = h('div', { class: 'result-wrap' }, section);
    fileSection.before(resultBox);
    barArea.hidden = true;
    fileSection.hidden = true;
    if (optSection) optSection.hidden = true;
    $app.scrollTop = 0;
  }

  function restart() {
    resetResultUrl();
    files = [];
    fileNote.replaceChildren();
    clearOutput();
    if (resultBox) { resultBox.remove(); resultBox = null; }
    barArea.hidden = false;
    fileSection.hidden = false;
    if (optSection) optSection.hidden = false;
    refresh();
    pick.focus();
  }

  function showFile(blob, name, before, ctype) {
    resetResultUrl();
    resultUrl = URL.createObjectURL(blob);
    const fname = name || (tool.id || 'resultado') + extFromType(ctype);
    const after = blob.size;
    // "Redução" só faz sentido quando a saída tem o mesmo tipo da entrada (comprimir etc.);
    // PDF -> texto/zip ou juntar vários arquivos não é compressão (bug 103).
    const extOf = (n) => (/\.([^.]+)$/.exec(n || '') || [, ''])[1].toLowerCase();
    const sameKind = files.length === 1 && extOf(files[0].name) === extOf(fname);

    const parts = [];
    if (sameKind && before > 0) {
      if (after < before) {
        const pct = Math.max(1, Math.round((1 - after / before) * 100));
        const fill = h('div', { class: 'ruler-fill' });
        fill.style.width = '0px';
        const frac = Math.min(1, Math.max(0, after / before));
        // largura final é aplicada no próximo quadro para a transição de 120 ms preencher a régua
        requestAnimationFrame(() => requestAnimationFrame(() => { fill.style.width = `max(2px, ${(frac * 100).toFixed(2)}%)`; }));
        parts.push(h('div', { class: 'ruler', role: 'img', 'aria-label': `Antes ${fmtSize(before)}, depois ${fmtSize(after)}, redução de ${pct}%` },
          h('div', { class: 'ruler-track' }, fill)));
        parts.push(h('div', { class: 'ruler-nums' },
          h('span', {}, h('small', { text: 'Antes' }), h('b', { text: fmtSize(before) })),
          h('span', {}, h('small', { text: 'Depois' }), h('b', { text: fmtSize(after) })),
          h('span', { class: 'good' }, h('small', { text: 'Redução' }), h('b', { text: `−${pct}%` }))));
      } else {
        parts.push(h('p', { class: 'resnote', text: `O arquivo já estava otimizado. Antes ${fmtSize(before)}, depois ${fmtSize(after)}.` }));
      }
    } else {
      parts.push(h('p', { class: 'resnote', text: `Tamanho: ${fmtSize(after)}` }));
    }

    const saveMsg = h('p', { class: 'savemsg', role: 'status' });
    const folderBtn = h('button', { class: 'btn btn-secondary', type: 'button', hidden: true }, icon('folder-open'), 'Abrir pasta');
    let dl;
    if (isDesktop()) {
      dl = h('button', { class: 'btn btn-primary', type: 'button' }, icon('download'), 'Salvar');
      dl.addEventListener('click', async () => {
        dl.disabled = true;
        saveMsg.classList.remove('is-error');
        saveMsg.textContent = 'Salvando…';
        try {
          const r = await saveBlob(fname, blob, (pct) => { saveMsg.textContent = `Salvando… ${pct}%`; });
          if (r && r.saved) {
            saveMsg.textContent = `Salvo em ${r.path}`;
            const api = window.pywebview && window.pywebview.api;
            if (r.path && api && api.open_folder) {
              folderBtn.hidden = false;
              folderBtn.onclick = async () => {
                try {
                  const o = await api.open_folder(r.path);
                  if (o && o.ok === false) { saveMsg.classList.add('is-error'); saveMsg.textContent = `Não foi possível abrir a pasta: ${o.error || 'erro desconhecido'}`; }
                } catch (e) { saveMsg.classList.add('is-error'); saveMsg.textContent = `Não foi possível abrir a pasta: ${e && e.message ? e.message : e}`; }
              };
            }
          } else if (r && r.error) { saveMsg.classList.add('is-error'); saveMsg.textContent = `Erro ao salvar: ${r.error}`; }
          else saveMsg.textContent = 'Salvamento cancelado.';
        } catch (e) {
          saveMsg.classList.add('is-error');
          saveMsg.textContent = `Erro ao salvar: ${e && e.message ? e.message : e}`;
        } finally { dl.disabled = false; }
      });
    } else {
      dl = h('a', { class: 'btn btn-primary', href: resultUrl, download: fname }, icon('download'), 'Salvar');
    }
    showResult(h('section', { class: 'result', 'aria-labelledby': 'res-title' },
      h('div', { class: 'result-head' },
        h('span', { class: 'result-ico' }, icon('check')),
        h('div', {}, h('h2', { id: 'res-title', text: 'Pronto' }), h('p', { class: 'resname', text: fname }))),
      ...parts,
      h('div', { class: 'bar-in' }, dl, folderBtn, h('button', { class: 'btn btn-secondary', type: 'button', text: 'Começar de novo', onclick: restart })),
      saveMsg));
    announce('Pronto. Arquivo disponível para salvar.');
    dl.focus();
  }

  function showJson(data) {
    showResult(h('section', { class: 'result', 'aria-labelledby': 'res-title' },
      h('div', { class: 'result-head' },
        h('span', { class: 'result-ico' }, icon('check')),
        h('div', {}, h('h2', { id: 'res-title', text: 'Pronto' }))),
      h('div', { class: 'json-out' }, renderValue(data, 0)),
      h('div', { class: 'bar-in' }, h('button', { class: 'btn btn-secondary', type: 'button', text: 'Começar de novo', onclick: restart }))));
    announce('Pronto.');
  }
}

// --- integração desktop (pywebview) ---
function isDesktop() { return !!(window.pywebview && window.pywebview.api && window.pywebview.api.save_file); }
function markDesktop() { document.body.classList.toggle('is-desktop', isDesktop()); }
window.addEventListener('pywebviewready', markDesktop);
markDesktop();
// links externos abrem no navegador do sistema (não dentro da janela do app)
document.addEventListener('click', (e) => {
  const a = e.target.closest && e.target.closest('a[href^="http"]');
  if (a && isDesktop() && window.pywebview.api.open_url) {
    e.preventDefault();
    window.pywebview.api.open_url(a.href);
  }
});

// Salva em pedaços (base64 de ~1,5 MB por chamada) para não montar uma string gigante em memória.
const SAVE_CHUNK = 1536 * 1024;
async function saveBlob(name, blob, onProgress) {
  const api = window.pywebview.api;
  if (!api.save_begin) return api.save_file(name, await blobToBase64(blob));
  const begin = await api.save_begin(name);
  if (!begin || !begin.ok) return { saved: false, path: null, error: begin && begin.error };
  try {
    for (let off = 0; off < blob.size; off += SAVE_CHUNK) {
      const r = await api.save_chunk(begin.token, await blobToBase64(blob.slice(off, off + SAVE_CHUNK)));
      if (!r || !r.ok) return { saved: false, path: null, error: (r && r.error) || 'Falha ao gravar o arquivo.' };
      onProgress(Math.min(100, Math.round(((off + SAVE_CHUNK) / blob.size) * 100)));
    }
  } catch (e) {
    await api.save_end(begin.token, true).catch(() => {});
    throw e;
  }
  return api.save_end(begin.token);
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => { const u = String(fr.result); resolve(u.slice(u.indexOf(',') + 1)); };
    fr.onerror = () => reject(fr.error || new Error('Falha ao ler o arquivo'));
    fr.readAsDataURL(blob);
  });
}

function extFromType(t) {
  if (t.includes('pdf')) return '.pdf';
  if (t.includes('zip')) return '.zip';
  if (t.includes('png')) return '.png';
  if (t.includes('jpeg')) return '.jpg';
  if (t.includes('text/plain')) return '.txt';
  return '';
}

const KEY_LABELS = { pages: 'Páginas', encrypted: 'Protegido por senha', page_sizes: 'Tamanho das páginas (pt)', metadata: 'Metadados' };

function renderValue(v, depth) {
  if (v === null || v === undefined) return document.createTextNode('-');
  if (typeof v === 'boolean') return document.createTextNode(v ? 'Sim' : 'Não');
  if (typeof v !== 'object') return document.createTextNode(String(v));
  if (Array.isArray(v)) {
    if (v.every((x) => x === null || typeof x !== 'object')) return document.createTextNode(v.map((x) => String(x)).join(', ') || '-');
    if (v.every((x) => Array.isArray(x) && x.every((y) => typeof y !== 'object'))) {
      const shown = v.slice(0, 50).map((x) => x.map((n) => (typeof n === 'number' ? Math.round(n * 10) / 10 : n)).join(' × '));
      return document.createTextNode(shown.join(', ') + (v.length > 50 ? ` … (+${v.length - 50})` : ''));
    }
    const t = h('table', { class: 'kv' });
    v.forEach((x, i) => t.appendChild(h('tr', {}, h('th', { scope: 'row', text: String(i + 1) }), h('td', {}, renderValue(x, depth + 1)))));
    return t;
  }
  const entries = Object.entries(v);
  if (!entries.length) return document.createTextNode('-');
  const t = h('table', { class: 'kv' });
  for (const [k, val] of entries) {
    t.appendChild(h('tr', {}, h('th', { scope: 'row', text: KEY_LABELS[k] || k }), h('td', {}, depth > 4 ? document.createTextNode(JSON.stringify(val)) : renderValue(val, depth + 1))));
  }
  return t;
}

function buildField(o, registry) {
  const id = `opt-${o.name}`;
  const label = o.label || o.name;
  let input;
  const common = { id, name: o.name };
  switch (o.type) {
    case 'select':
      input = h('select', common, ...(o.choices || []).map((c) => h('option', { value: String(c.value), text: c.label ?? String(c.value) })));
      if (o.default !== undefined && o.default !== null) input.value = String(o.default);
      break;
    case 'checkbox':
      input = h('input', { ...common, type: 'checkbox' });
      input.checked = o.default === true || o.default === 'true';
      break;
    case 'number':
      input = h('input', { ...common, type: 'number', min: o.min ?? null, max: o.max ?? null, step: o.step ?? 'any', inputmode: 'decimal' });
      if (o.default !== undefined && o.default !== null) input.value = String(o.default);
      break;
    case 'password':
      input = h('input', { ...common, type: 'password', autocomplete: 'new-password' });
      if (o.default) input.value = String(o.default);
      break;
    case 'color':
      input = h('input', { ...common, type: 'color' });
      input.value = /^#[0-9a-f]{6}$/i.test(o.default || '') ? o.default : '#000000';
      break;
    default:
      input = h('input', { ...common, type: 'text', autocomplete: 'off' });
      if (o.default !== undefined && o.default !== null) input.value = String(o.default);
  }
  if (o.placeholder && 'placeholder' in input) input.placeholder = o.placeholder;
  if (o.required) input.required = true;
  registry[o.name] = input;
  const hintId = `${id}-hint`;
  const hint = o.help || o.description ? h('div', { class: 'hint', id: hintId, text: o.help || o.description }) : null;
  if (hint) input.setAttribute('aria-describedby', hintId);
  if (o.type === 'checkbox') return h('div', { class: 'field check' }, h('label', { for: id }, input, label), hint);
  return h('div', { class: 'field' }, h('label', { for: id, text: label }), input, hint);
}

window.addEventListener('hashchange', route);
route();

// Evita que soltar um arquivo fora da zona abra o arquivo no navegador.
for (const ev of ['dragover', 'drop']) window.addEventListener(ev, (e) => { if (e.dataTransfer && [...e.dataTransfer.types].includes('Files')) e.preventDefault(); });
