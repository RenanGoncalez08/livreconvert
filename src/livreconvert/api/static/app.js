// LivreConvert - frontend genérico. Monta a grade e os formulários a partir de /api/tools.
// Todo texto vindo da API ou de nomes de arquivo entra no DOM via textContent.

const SVGNS = 'http://www.w3.org/2000/svg';

// Ícones (viewBox 24x24, traço). Cada valor: lista de "d" de paths separados por "|".
const ICONS = {
  file: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z|M14 3v5h5',
  merge: 'M5 4v4a4 4 0 0 0 4 4h6a4 4 0 0 1 4 4v4|M19 4v4a4 4 0 0 1-4 4|M5 4v0|M16 17l3 3 3-3',
  split: 'M12 3v8|M12 11L5 20|M12 11l7 9|M3 20h4|M17 20h4',
  extract: 'M5 3h9l5 5v13H5z|M9 14h6|M12 11v6|M14 3v5h5',
  delete: 'M4 7h16|M10 11v6|M14 11v6|M6 7l1 13h10l1-13|M9 7V4h6v3',
  rotate: 'M20 11a8 8 0 1 0-2.3 5.7|M20 4v7h-7',
  reorder: 'M8 4v16|M8 4L4 8|M8 4l4 4|M16 20V4|M16 20l-4-4|M16 20l4-4',
  compress: 'M4 14h6v6|M20 10h-6V4|M10 14l-7 7|M14 10l7-7',
  repair: 'M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.4 2.4-2.6-.6-.6-2.6z',
  protect: 'M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z|M9 12l2 2 4-4',
  unlock: 'M6 11h12v10H6z|M8 11V7a4 4 0 0 1 7.5-2',
  lock: 'M6 11h12v10H6z|M8 11V7a4 4 0 0 1 8 0v4',
  watermark: 'M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z',
  'page-numbers': 'M5 3h14v18H5z|M9 17h6|M11 8l2-1v6',
  numbers: 'M5 3h14v18H5z|M9 17h6|M11 8l2-1v6',
  image: 'M4 5h16v14H4z|M4 16l5-5 4 4 3-3 4 4|M15 9h.01',
  images: 'M4 5h16v14H4z|M4 16l5-5 4 4 3-3 4 4|M15 9h.01',
  'to-images': 'M4 5h16v14H4z|M4 16l5-5 4 4 3-3 4 4|M15 9h.01',
  'images-to-pdf': 'M4 5h16v14H4z|M4 16l5-5 4 4 3-3 4 4|M15 9h.01',
  text: 'M5 5h14|M12 5v14|M9 19h6',
  'to-text': 'M5 5h14|M12 5v14|M9 19h6',
  docx: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z|M14 3v5h5|M9 13h6|M9 17h6',
  word: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z|M14 3v5h5|M9 13h6|M9 17h6',
  office: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z|M14 3v5h5|M9 13h6|M9 17h6',
  info: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z|M12 11v5|M12 8h.01',
  convert: 'M4 8h14l-3-3|M20 16H6l3 3',
  resize: 'M4 9V4h5|M20 15v5h-5|M4 4l6 6|M20 20l-6-6',
  crop: 'M6 2v16h16|M2 6h16v16',
  grip: 'M9 6h.01|M9 12h.01|M9 18h.01|M15 6h.01|M15 12h.01|M15 18h.01',
  up: 'M6 15l6-6 6 6',
  down: 'M6 9l6 6 6-6',
  close: 'M6 6l12 12|M18 6L6 18',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14z|M20 20l-4-4',
  upload: 'M12 16V4|M7 9l5-5 5 5|M4 16v4h16v-4',
  check: 'M5 12l5 5 9-10',
  sun: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z|M12 2v2|M12 20v2|M2 12h2|M20 12h2|M5 5l1.5 1.5|M17.5 17.5L19 19|M5 19l1.5-1.5|M17.5 6.5L19 5',
  moon: 'M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z',
  back: 'M15 6l-6 6 6 6',
};

function icon(name) {
  const svg = document.createElementNS(SVGNS, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '1.8');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', 'true');
  const defn = Object.prototype.hasOwnProperty.call(ICONS, name) ? ICONS[name] : ICONS.file;
  for (const d of defn.split('|')) {
    const p = document.createElementNS(SVGNS, 'path');
    p.setAttribute('d', d);
    svg.appendChild(p);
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

// ---------- tema ----------
const THEME_KEY = 'livreconvert-theme';
const $theme = document.getElementById('theme-toggle');
function currentTheme() {
  const saved = localStorage.getItem(THEME_KEY);
  if (saved === 'light' || saved === 'dark') return saved;
  return matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}
function applyTheme() {
  const t = currentTheme();
  document.documentElement.dataset.theme = t;
  $theme.replaceChildren(icon(t === 'dark' ? 'sun' : 'moon'));
  const label = t === 'dark' ? 'Mudar para tema claro' : 'Mudar para tema escuro';
  $theme.setAttribute('aria-label', label);
  $theme.title = label;
}
try {
  $theme.addEventListener('click', () => {
    localStorage.setItem(THEME_KEY, currentTheme() === 'dark' ? 'light' : 'dark');
    applyTheme();
  });
} catch { /* ignore */ }
applyTheme();

// ---------- estado ----------
const state = { tools: [], health: null, filter: '', group: 'all', loaded: false };
const GROUPS = [
  ['all', 'Todos'], ['pdf', 'PDF'], ['convert', 'Converter'], ['image', 'Imagem'], ['security', 'Segurança'],
];
let cleanup = null; // revoga object URLs / aborta XHR da tela atual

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

// ---------- roteamento ----------
async function route() {
  if (cleanup) { cleanup(); cleanup = null; }
  if (!state.loaded) {
    mount(h('p', { class: 'empty', text: 'Carregando ferramentas…' }));
    try { await loadData(); } catch (e) { renderLoadError(); return; }
  }
  const m = /^#\/tool\/([^/?]+)/.exec(location.hash);
  const tool = m ? state.tools.find((t) => t.id === decodeURIComponent(m[1])) : null;
  if (tool) renderTool(tool); else renderHome(m ? 'Ferramenta não encontrada.' : null);
  window.scrollTo(0, 0);
}

function renderLoadError() {
  mount(h('div', { class: 'error-box', role: 'alert' },
    h('strong', { text: 'Não foi possível carregar as ferramentas.' }),
    h('span', { text: 'Verifique se o servidor do LivreConvert está em execução e tente novamente.' }),
    h('div', {}, h('button', { class: 'btn', type: 'button', text: 'Tentar novamente', onclick: () => { state.loaded = false; route(); } }))));
}

// ---------- home ----------
function renderHome(warning) {
  document.title = 'LivreConvert';
  const grid = h('ul', { class: 'grid' });
  const empty = h('p', { class: 'empty', text: 'Nenhuma ferramenta encontrada.', hidden: true });
  const chipsBox = h('div', { class: 'chips', role: 'group', 'aria-label': 'Filtrar por grupo' });

  const present = new Set(state.tools.map((t) => t.group));
  const groups = GROUPS.filter(([id]) => id === 'all' || present.has(id));
  for (const g of present) if (!GROUPS.some(([id]) => id === g)) groups.push([g, g.charAt(0).toUpperCase() + g.slice(1)]);

  function paintChips() {
    chipsBox.replaceChildren(...groups.map(([id, label]) => h('button', {
      class: 'chip', type: 'button', text: label, 'aria-pressed': String(state.group === id),
      onclick: () => { state.group = id; paintChips(); paintGrid(); },
    })));
  }
  function paintGrid() {
    const q = norm(state.filter).trim();
    const shown = state.tools.filter((t) =>
      (state.group === 'all' || t.group === state.group) &&
      (!q || norm(`${t.name} ${t.description}`).includes(q)));
    grid.replaceChildren(...shown.map(card));
    empty.hidden = shown.length > 0;
    announce(`${shown.length} ferramenta${shown.length === 1 ? '' : 's'}`);
  }
  function card(t) {
    const disabled = toolDisabled(t);
    const body = [
      h('span', { class: 'ico' }, icon(t.icon)),
      h('h2', { text: t.name }),
      h('p', { text: t.description || '' }),
      disabled ? h('span', { class: 'badge', text: 'Indisponível' }) : null,
    ];
    const li = h('li');
    if (disabled) {
      li.appendChild(h('div', { class: 'card', 'aria-disabled': 'true', title: 'Requer LibreOffice no servidor', tabindex: '0', role: 'link' }, ...body,
        h('span', { class: 'sr-only', text: 'Requer LibreOffice no servidor' })));
    } else {
      li.appendChild(h('a', { class: 'card', href: `#/tool/${encodeURIComponent(t.id)}` }, ...body));
    }
    return li;
  }

  const search = h('input', {
    type: 'search', id: 'q', placeholder: 'Buscar ferramenta…', autocomplete: 'off', 'aria-label': 'Buscar ferramenta', value: state.filter,
    oninput: (e) => { state.filter = e.target.value; paintGrid(); },
  });
  mount(
    h('section', { class: 'hero' },
      h('h1', { text: 'Ferramentas de PDF e imagem livres, privadas e no seu computador' }),
      h('p', { text: 'Junte, divida, comprima, converta e proteja arquivos sem enviar nada para a internet.' })),
    warning ? h('p', { class: 'notice', role: 'alert', text: warning }) : null,
    h('div', { class: 'controls' }, h('div', { class: 'search' }, icon('search'), search), chipsBox),
    grid, empty);
  paintChips();
  paintGrid();
}

// ---------- tela da ferramenta ----------
function renderTool(tool) {
  document.title = `${tool.name} · LivreConvert`;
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
    type: 'file', id: 'file-input', accept: accept.join(','), multiple: multiple || null,
    onchange: (e) => { addFiles([...e.target.files]); e.target.value = ''; },
  });
  const acceptLabel = accept.length ? `Formatos: ${accept.join(', ')}` : 'Qualquer formato';
  const dropText = multiple ? 'Arraste os arquivos aqui' : 'Arraste o arquivo aqui';
  const drop = h('label', { class: 'drop', for: 'file-input' },
    icon('upload'),
    h('strong', { text: dropText }),
    h('span', { text: 'ou clique para escolher' }),
    h('small', { text: acceptLabel + (multiple ? ' · vários arquivos' : '') }),
    fileInput);
  for (const ev of ['dragenter', 'dragover']) drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('over'); });
  for (const ev of ['dragleave', 'drop']) drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('over'); });
  drop.addEventListener('drop', (e) => {
    if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) addFiles([...e.dataTransfer.files]);
  });

  const fileList = h('ul', { class: 'files', 'aria-label': 'Arquivos selecionados' });
  const fileNote = h('div', { 'aria-live': 'polite' });
  const fileSection = h('section', { class: 'panel-plain' }, drop, fileNote, fileList);

  // opções
  const optInputs = {};
  const options = Array.isArray(tool.options) ? tool.options : [];
  const optForm = h('form', { class: 'fields', novalidate: null, onsubmit: (e) => e.preventDefault() });
  for (const o of options) optForm.appendChild(buildField(o, optInputs));
  const optPanel = options.length
    ? h('section', { class: 'panel' }, h('h2', { text: 'Opções' }), optForm) : null;

  const submit = h('button', { class: 'btn', type: 'button', text: 'Processar', onclick: start });
  const status = h('span', { class: 'status', 'aria-live': 'polite' });
  const actions = h('div', { class: 'actions' }, submit, status);
  const out = h('div', { 'aria-live': 'polite' });

  mount(
    h('a', { class: 'back', href: '#/' }, icon('back'), 'Todas as ferramentas'),
    h('header', { class: 'tool-head' },
      h('span', { class: 'ico' }, icon(tool.icon)),
      h('div', {}, h('h1', { tabindex: '-1', id: 'tool-title', text: tool.name }), h('p', { text: tool.description || '' }))),
    disabledTool ? h('p', { class: 'notice', role: 'alert', text: 'Requer LibreOffice no servidor. Esta ferramenta está indisponível neste computador.' }) : null,
    fileSection, optPanel, actions, out);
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
    if (rejected) fileNote.appendChild(h('p', { class: 'notice', role: 'alert', text: `${rejected} arquivo(s) ignorado(s): formato não aceito (${accept.join(', ')}).` }));
    if (!ok.length) return;
    files = multiple ? files.concat(ok) : [ok[0]];
    refresh();
  }

  function clearOutput() { out.replaceChildren(); status.textContent = ''; }

  function refresh() {
    fileList.replaceChildren(...files.map((f, i) => fileItem(f, i)));
    const ready = files.length >= minFiles && !disabledTool && !busy;
    submit.disabled = !ready;
    if (files.length < minFiles && !busy) {
      status.textContent = minFiles > 1 ? `Selecione pelo menos ${minFiles} arquivos.` : 'Selecione um arquivo para começar.';
    } else if (status.textContent.startsWith('Selecione')) status.textContent = '';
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
        h('button', { class: 'mini', type: 'button', 'data-dir': 'up', 'aria-label': `Mover ${f.name} para cima`, title: 'Mover para cima', disabled: i === 0 || busy || null, onclick: () => move(i, i - 1) }, icon('up')),
        h('button', { class: 'mini', type: 'button', 'data-dir': 'down', 'aria-label': `Mover ${f.name} para baixo`, title: 'Mover para baixo', disabled: i === files.length - 1 || busy || null, onclick: () => move(i, i + 1) }, icon('down')));
    }
    btns.append(h('button', {
      class: 'mini', type: 'button', 'aria-label': `Remover ${f.name}`, title: 'Remover', disabled: busy || null,
      onclick: () => { files.splice(i, 1); clearOutput(); refresh(); announce(`${f.name} removido`); },
    }, icon('close')));
    li.append(...[
      multiple && files.length > 1 ? h('span', { class: 'grip', 'aria-hidden': 'true' }, icon('grip')) : null,
      multiple ? h('span', { class: 'idx', text: `${i + 1}.` }) : null,
      h('span', { class: 'meta' }, h('span', { class: 'name', title: f.name, text: f.name }), h('span', { class: 'size', text: fmtSize(f.size) })),
      btns].filter(Boolean));
    return li;
  }
  function clearMarks() { for (const el of fileList.children) el.classList.remove('drop-before', 'drop-after'); }

  function setBusy(b) {
    busy = b;
    fileInput.disabled = b;
    for (const el of Object.values(optInputs)) el.disabled = b;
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

    const bar = h('div', { class: 'progress-fill' });
    const barWrap = h('div', { class: 'progress', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': '0', 'aria-label': 'Progresso do envio' }, bar);
    barWrap.firstChild.style.cssText = '';
    const label = h('span', { text: 'Enviando… 0%' });
    const spinner = h('span', { class: 'spinner', hidden: true, 'aria-hidden': 'true' });
    const cancel = h('button', { class: 'btn ghost', type: 'button', text: 'Cancelar', onclick: () => { if (xhr) xhr.abort(); } });
    out.replaceChildren(h('section', { class: 'panel' },
      h('div', { class: 'working' }, spinner, label), barWrap, cancel));
    bar.style.cssText = 'height:100%;width:0;background:var(--accent);transition:width .15s';
    spinner.hidden = false;
    setBusy(true);

    xhr = new XMLHttpRequest();
    const req = xhr;
    req.open('POST', tool.endpoint);
    req.responseType = 'blob';
    req.upload.onprogress = (e) => {
      if (!e.lengthComputable) return;
      const pct = Math.round((e.loaded / e.total) * 100);
      bar.style.width = `${pct}%`;
      barWrap.setAttribute('aria-valuenow', String(pct));
      label.textContent = pct >= 100 ? 'Processando…' : `Enviando… ${pct}%`;
    };
    req.upload.onload = () => { bar.style.width = '100%'; label.textContent = 'Processando…'; announce('Processando'); };
    const finish = () => { xhr = null; setBusy(false); };
    req.onerror = () => { finish(); showError('Não foi possível falar com o servidor. Verifique se o LivreConvert está em execução e a conexão está ativa.'); };
    req.ontimeout = req.onerror;
    req.onabort = () => { finish(); out.replaceChildren(); status.textContent = 'Operação cancelada.'; };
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
        showError(msg);
        return;
      }
      if (ctype.includes('application/json') && !disp) {
        try { showJson(JSON.parse(await blob.text())); } catch { showError('Resposta inválida do servidor.'); }
        return;
      }
      showFile(blob, parseFilename(disp), sizeBefore, ctype);
    };
    req.send(fd);
  }

  function resetResultUrl() { if (resultUrl) { URL.revokeObjectURL(resultUrl); resultUrl = null; } }

  function showError(msg) {
    out.replaceChildren(h('div', { class: 'error-box', role: 'alert' },
      h('strong', { text: 'Não foi possível concluir' }), h('span', { text: msg })));
    announce(`Erro: ${msg}`);
  }

  function reset() {
    resetResultUrl();
    files = [];
    fileNote.replaceChildren();
    clearOutput();
    refresh();
    fileInput.focus();
  }

  function showFile(blob, name, before, ctype) {
    resetResultUrl();
    resultUrl = URL.createObjectURL(blob);
    const fname = name || (tool.id || 'resultado') + extFromType(ctype);
    const after = blob.size;
    const stats = [
      h('div', { class: 'stat' }, h('span', { text: files.length > 1 ? 'Tamanho enviado' : 'Antes' }), h('b', { text: fmtSize(before) })),
      h('div', { class: 'stat' }, h('span', { text: 'Depois' }), h('b', { text: fmtSize(after) })),
    ];
    // "Redução" só faz sentido quando a saída tem o mesmo tipo da entrada (comprimir etc.);
    // PDF -> texto/zip ou juntar vários arquivos não é compressão.
    const extOf = (n) => (/\.([^.]+)$/.exec(n || '') || [, ''])[1].toLowerCase();
    const sameKind = files.length === 1 && extOf(files[0].name) === extOf(fname);
    if (sameKind && before > 0 && after < before) {
      const pct = Math.round((1 - after / before) * 100);
      stats.push(h('div', { class: 'stat good' }, h('span', { text: 'Redução' }), h('b', { text: `${pct}%` })));
    }
    const saveMsg = h('p', { class: 'savemsg', role: 'status' });
    let dl;
    if (isDesktop()) {
      dl = h('button', { class: 'btn', type: 'button', text: 'Baixar arquivo' });
      dl.addEventListener('click', async () => {
        dl.disabled = true;
        saveMsg.textContent = 'Salvando…';
        try {
          const r = await saveBlob(fname, blob, (pct) => { saveMsg.textContent = `Salvando… ${pct}%`; });
          if (r && r.saved) saveMsg.textContent = `Salvo em ${r.path}`;
          else if (r && r.error) saveMsg.textContent = `Erro ao salvar: ${r.error}`;
          else saveMsg.textContent = 'Salvamento cancelado.';
        } catch (e) {
          saveMsg.textContent = `Erro ao salvar: ${e && e.message ? e.message : e}`;
        } finally { dl.disabled = false; }
      });
    } else {
      dl = h('a', { class: 'btn', href: resultUrl, download: fname, text: 'Baixar arquivo' });
    }
    out.replaceChildren(h('section', { class: 'panel result' },
      h('h2', {}, icon('check'), 'Pronto!'),
      h('p', { class: 'resname', text: fname }),
      h('div', { class: 'stats' }, ...stats),
      h('div', { class: 'actions' }, dl, h('button', { class: 'btn ghost', type: 'button', text: 'Processar outro', onclick: reset })),
      saveMsg));
    out.querySelector('.result svg').style.cssText = 'width:22px;height:22px';
    announce('Processamento concluído. Arquivo pronto para baixar.');
    dl.focus();
  }

  function showJson(data) {
    out.replaceChildren(h('section', { class: 'panel result' },
      h('h2', {}, icon('check'), 'Resultado'),
      renderValue(data, 0),
      h('div', { class: 'actions' }, h('button', { class: 'btn ghost', type: 'button', text: 'Processar outro', onclick: reset }))));
    out.querySelector('.result svg').style.cssText = 'width:22px;height:22px';
    announce('Processamento concluído.');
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
      return document.createTextNode(shown.join(' · ') + (v.length > 50 ? ` … (+${v.length - 50})` : ''));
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
