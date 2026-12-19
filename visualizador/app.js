const API = '';

const BOOK_DISPLAY = {
  alice: { name: 'Alice in Wonderland', icon: 'AL' },
  alice_original: { name: 'Alice (Original)', icon: 'AO' },
  doriangray: { name: 'The Picture of Dorian Gray', icon: 'DG' },
  holmes: { name: 'Sherlock Holmes', icon: 'SH' },
  hood: { name: 'Robin Hood', icon: 'RH' },
  jh: { name: 'Jekyll & Hyde', icon: 'JH' },
  mtc: { name: 'The Count of Monte Cristo', icon: 'MC' },
  odisea: { name: 'The Odyssey', icon: 'OD' },
  oz: { name: 'The Wizard of Oz', icon: 'OZ' },
  peterpan: { name: 'Peter Pan', icon: 'PP' },
  pinocho: { name: 'Pinocchio', icon: 'PI' },
};

const TYPE_COLORS = ['character', 'place', 'social_relation', 'event', 'object'];

let books = [];
window.currentBook = null;
let currentBook = null;
let currentFacts = [];
let currentCFs = [];
let currentChapters = [];
let filteredFacts = [];
let filteredCFs = [];
let readerChapter = null;
let readerEvaluationType = 'factual';
let readerModelFilter = new Set();
let readerEvaluationFiles = null;
let readerRequestId = 0;
let raptorBatteries = [];
let raptorChapter = null;
let raptorRequestId = 0;

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

document.addEventListener('DOMContentLoaded', init);

async function init() {
  try {
    const res = await fetch(`${API}/api/books`);
    books = await res.json();
    renderBookList();
    renderWelcomeStats();
    setupTabs();
    setupFilters();
  } catch (e) {
    console.error('Failed to load books:', e);
    $('#book-list').innerHTML = `<p class="book-list-placeholder">Failed to load data</p>`;
  }
}

function renderBookList() {
  const container = $('#book-list');
  container.innerHTML = '';
  let totalFacts = 0, totalCFs = 0;

  books.forEach(b => {
    totalFacts += b.facts_count;
    totalCFs += b.cfs_count;
    const display = BOOK_DISPLAY[b.id] || { name: b.id, icon: '📖' };
    const item = document.createElement('div');
    item.className = 'book-item';
    item.dataset.bookId = b.id;
    item.innerHTML = `
      <span class="book-item-icon">${display.icon}</span>
      <div class="book-item-info">
        <div class="book-item-name">${display.name}</div>
        <div class="book-item-stats">
          <span>${b.facts_count} hechos</span>
          <span>${b.cfs_count} counterfactuals</span>
        </div>
      </div>
    `;
    item.addEventListener('click', () => selectBook(b.id));
    container.appendChild(item);
  });

  window.visualizerBooks = books;
  window.visualizerBookLabels = Object.fromEntries(
    books.map(b => [b.id, (BOOK_DISPLAY[b.id] || { name: b.id }).name])
  );
  $('#stat-total-facts').textContent = `${totalFacts} hechos`;
  $('#stat-total-cfs').textContent = `${totalCFs} counterfactuals`;
  window.onBookSelectedForRunner?.(window.currentBook || books[0]?.id);
}

function renderWelcomeStats() {
  const container = $('#welcome-stats');
  const totalFacts = books.reduce((s, b) => s + b.facts_count, 0);
  const totalCFs = books.reduce((s, b) => s + b.cfs_count, 0);
  const totalChaps = books.reduce((s, b) => s + b.chapters_count, 0);

  container.innerHTML = `
    <div class="welcome-stat-card">
      <div class="welcome-stat-value">${books.length}</div>
      <div class="welcome-stat-label">Novels</div>
    </div>
    <div class="welcome-stat-card">
      <div class="welcome-stat-value">${totalFacts.toLocaleString()}</div>
      <div class="welcome-stat-label">Facts</div>
    </div>
    <div class="welcome-stat-card">
      <div class="welcome-stat-value">${totalCFs.toLocaleString()}</div>
      <div class="welcome-stat-label">Counterfactuals</div>
    </div>
    <div class="welcome-stat-card">
      <div class="welcome-stat-value">${totalChaps}</div>
      <div class="welcome-stat-label">Chapters</div>
    </div>
  `;
}
async function selectBook(bookId) {
  $$('.book-item').forEach(el => el.classList.toggle('active', el.dataset.bookId === bookId));
  $('#welcome-screen').classList.remove('active');
  $('#book-view').classList.toggle('active', $('#nav-datos').classList.contains('active'));

  try {
    const [factsRes, cfsRes, chapsRes, raptorRes] = await Promise.all([
      fetch(`${API}/api/books/${bookId}/facts`),
      fetch(`${API}/api/books/${bookId}/counterfactuals`),
      fetch(`${API}/api/books/${bookId}/chapters`),
      fetch(`${API}/api/books/${bookId}/raptor`),
    ]);
    currentFacts = await factsRes.json();
    currentCFs = await cfsRes.json();
    currentChapters = await chapsRes.json();
    raptorBatteries = await raptorRes.json();
    currentBook = bookId;
    window.currentBook = bookId;
    if (typeof window.onBookSelectedForRunner === 'function') {
      window.onBookSelectedForRunner(bookId);
    }
  } catch (e) {
    console.error('Failed to load book data:', e);
    return;
  }

  const display = BOOK_DISPLAY[bookId] || { name: bookId, icon: '📖' };
  $('#book-title').textContent = display.name;

  const types = [...new Set(currentFacts.map(f => f.type).filter(Boolean))];
  const subjects = [...new Set(currentFacts.map(f => f.subject).filter(Boolean))].sort();
  $('#book-meta').innerHTML = `
    <span class="book-meta-chip">${currentFacts.length} hechos</span>
    <span class="book-meta-chip">${currentCFs.length} counterfactuals</span>
    <span class="book-meta-chip">${currentChapters.length} chapters</span>
    <span class="book-meta-chip">${subjects.length} entities</span>
  `;

  $('#tab-count-hechos').textContent = currentFacts.length;
  $('#tab-count-cfs').textContent = currentCFs.length;
  $('#tab-count-caps').textContent = currentChapters.length;
  $('#tab-count-raptor').textContent = raptorBatteries.length;

  populateFilters(types, subjects);
  applyFilters();
  renderChapters();
  readerChapter = currentChapters[0]?.number || 1;
  readerEvaluationType = 'factual';
  readerEvaluationFiles = null;
  readerModelFilter.clear();
  raptorChapter = raptorBatteries.at(-1)?.chapter || null;
  renderRaptorShell();
  graphFocusedNode = '';
  graphTypeFilter.clear();
  renderReaderShell();
  activateTab('hechos');
}
function setupTabs() {
  $$('.tab').forEach(tab => {
    tab.addEventListener('click', () => activateTab(tab.dataset.tab));
  });
}

function activateTab(tabName) {
  $$('.tab').forEach(t => t.classList.toggle('active', t.dataset.tab === tabName));
  $$('.tab-panel').forEach(p => p.classList.toggle('active', p.id === `panel-${tabName}`));
  $('#book-view').classList.toggle('graph-active', tabName === 'grafo');
  const filtersBar = $('#filters-bar');
  filtersBar.style.display = (tabName === 'hechos' || tabName === 'counterfactuals') ? 'flex' : 'none';
  $('#filter-evaluation-group').hidden = tabName !== 'counterfactuals';
  if (tabName === 'lectura') renderReader();
  if (tabName === 'raptor') renderRaptor();
  if (tabName === 'grafo') {
    requestAnimationFrame(() => renderGraph());
  }
}
function setupFilters() {
  $('#filter-evaluation').addEventListener('change', applyFilters);
  $('#filter-chapter').addEventListener('change', applyFilters);
  $('#filter-type').addEventListener('change', applyFilters);
  $('#filter-subject').addEventListener('change', applyFilters);
  $('#filter-search').addEventListener('input', debounce(applyFilters, 250));
  $('#btn-clear-filters').addEventListener('click', clearFilters);
}

function populateFilters(types, subjects) {
  const chapters = [...new Set(currentFacts.map(f => f.chapter))].sort((a, b) => a - b);
  $('#filter-chapter').innerHTML = `<option value="all">All</option>` +
    chapters.map(c => `<option value="${escapeHTML(c)}">Ch. ${escapeHTML(c)}</option>`).join('');
  $('#filter-type').innerHTML = `<option value="all">All</option>` +
    types.map(t => `<option value="${escapeHTML(t)}">${escapeHTML(t)}</option>`).join('');
  $('#filter-subject').innerHTML = `<option value="all">All</option>` +
    subjects.map(s => `<option value="${escapeHTML(s)}">${escapeHTML(s)}</option>`).join('');
  $('#filter-evaluation').value = 'all';
  $('#filter-search').value = '';
}

function clearFilters() {
  $('#filter-evaluation').value = 'all';
  $('#filter-chapter').value = 'all';
  $('#filter-type').value = 'all';
  $('#filter-subject').value = 'all';
  $('#filter-search').value = '';
  applyFilters();
}

function applyFilters() {
  const evaluationType = $('#filter-evaluation').value;
  const chapter = $('#filter-chapter').value;
  const type = $('#filter-type').value;
  const subject = $('#filter-subject').value;
  const search = $('#filter-search').value.toLowerCase().trim();

  filteredFacts = currentFacts.filter(f => {
    if (chapter !== 'all' && f.chapter !== parseInt(chapter)) return false;
    if (type !== 'all' && f.type !== type) return false;
    if (subject !== 'all' && f.subject !== subject) return false;
    if (search && !(
      (f.evidence || '').toLowerCase().includes(search) ||
      (f.subject || '').toLowerCase().includes(search) ||
      (f.object || '').toLowerCase().includes(search) ||
      (f.relation || '').toLowerCase().includes(search)
    )) return false;
    return true;
  });

  filteredCFs = currentCFs.filter(cf => {
    if (evaluationType !== 'all' && cf.evaluation_type !== evaluationType) return false;
    if (chapter !== 'all' && cf.chapter !== parseInt(chapter)) return false;
    if (type !== 'all' && cf.type !== type) return false;
    const cfSubject = cf.counterfactual_fact?.subject || '';
    if (subject !== 'all' && cfSubject !== subject) return false;
    if (search && !(
      (cf.reason || '').toLowerCase().includes(search) ||
      cfSubject.toLowerCase().includes(search) ||
      (cf.counterfactual_fact?.object || '').toLowerCase().includes(search)
    )) return false;
    return true;
  });

  renderFacts();
  renderCFs();
}
function renderFacts() {
  const panel = $('#panel-hechos');
  if (filteredFacts.length === 0) {
    panel.innerHTML = `<div class="empty-state"><p>No facts match the current filters</p></div>`;
    return;
  }

  const groups = groupByChapter(filteredFacts, 'chapter');
  const allChapFiltering = $('#filter-chapter').value !== 'all';

  let html = '';

  html += `<div class="results-summary">
    <span class="results-summary-count">${filteredFacts.length} facts${allChapFiltering ? '' : ` across ${Object.keys(groups).length} chapters`}</span>
    <div class="results-summary-actions">
      <button class="btn-expand-all" onclick="toggleAllGroups(false)">Expand all</button>
      <button class="btn-collapse-all" onclick="toggleAllGroups(true)">Collapse all</button>
    </div>
  </div>`;

  for (const [chapterNum, facts] of Object.entries(groups)) {
    const chapterLabel = facts[0]?.chapter_label || `Chapter ${chapterNum}`;
    html += `
      <div class="chapter-group collapsed" data-chapter="${chapterNum}">
        <div class="chapter-group-header" onclick="toggleGroup(this)">
          <span class="chapter-group-toggle">▼</span>
          <span class="chapter-group-num">${String(chapterNum).padStart(2, '0')}</span>
          <span class="chapter-group-title">${escapeHTML(chapterLabel)}</span>
          <span class="chapter-group-count">${facts.length}</span>
        </div>
        <div class="chapter-group-body">
          ${facts.map((f, i) => factRowHTML(f, `fact-${chapterNum}-${i}`)).join('')}
        </div>
      </div>
    `;
  }

  panel.innerHTML = html;
}

function factRowHTML(f, id) {
  const typeClass = TYPE_COLORS.includes(f.type) ? f.type : 'other';
  const evidence = (f.evidence || '').replace(/\n/g, ' ').trim();

  return `
    <div class="fact-row" data-id="${id}" onclick="toggleFactDetail('${id}')">
      <div class="fact-row-subject">${escapeHTML(f.subject)}</div>
      <div class="fact-row-relation">${escapeHTML(f.relation)}</div>
      <div class="fact-row-object">${escapeHTML(f.object)}</div>
      <div class="fact-row-type ${typeClass}">${escapeHTML(f.type || '—')}</div>
    </div>
    <div class="fact-row-detail" id="detail-${id}">
      <div class="fact-detail-grid">
        ${evidence ? `<div class="fact-detail-label">Evidence</div><div class="fact-detail-value evidence">"${escapeHTML(evidence)}"</div>` : ''}
        ${f.persistence ? `<div class="fact-detail-label">Persistence</div><div class="fact-detail-value">${escapeHTML(f.persistence)}</div>` : ''}
        ${f.narrative_value ? `<div class="fact-detail-label">Narrative value</div><div class="fact-detail-value">${f.narrative_value}/5</div>` : ''}
        ${f.fact_id ? `<div class="fact-detail-label">ID</div><div class="fact-detail-value" style="font-family:var(--mono);font-size:0.75rem">${escapeHTML(f.fact_id)}</div>` : ''}
      </div>
    </div>
  `;
}

window.toggleFactDetail = function(id) {
  const detail = $(`#detail-${id}`);
  const row = $(`[data-id="${id}"]`);
  if (!detail || !row) return;
  const isVisible = detail.classList.contains('visible');
  detail.classList.toggle('visible', !isVisible);
  row.classList.toggle('expanded', !isVisible);
};

window.toggleGroup = function(headerEl) {
  headerEl.closest('.chapter-group').classList.toggle('collapsed');
};

window.toggleAllGroups = function(collapse) {
  $$('.chapter-group').forEach(g => g.classList.toggle('collapsed', collapse));
};
function renderCFs() {
  const panel = $('#panel-counterfactuals');
  if (filteredCFs.length === 0) {
    panel.innerHTML = `<div class="empty-state"><p>No counterfactuals found</p></div>`;
    return;
  }

  const groups = groupByChapter(filteredCFs, 'chapter');
  let html = `<div class="results-summary"><span class="results-summary-count">${filteredCFs.length} counterfactuals</span></div>`;

  for (const [chapterNum, cfs] of Object.entries(groups)) {
    const chapterLabel = currentChapters.find(c => c.number === parseInt(chapterNum))?.label || `Chapter ${chapterNum}`;
    html += `
      <div class="chapter-group collapsed">
        <div class="chapter-group-header" onclick="toggleGroup(this)">
          <span class="chapter-group-toggle">▼</span>
          <span class="chapter-group-num">${String(chapterNum).padStart(2, '0')}</span>
          <span class="chapter-group-title">${escapeHTML(chapterLabel)}</span>
          <span class="chapter-group-count">${cfs.length}</span>
        </div>
        <div class="chapter-group-body">
          ${cfs.map((cf, i) => cfItemHTML(cf, `cf-${chapterNum}-${i}`)).join('')}
        </div>
      </div>
    `;
  }

  panel.innerHTML = html;
}

function cfItemHTML(cf, id) {
  const fact = cf.counterfactual_fact || {};
  const patch = cf.patch || {};
  const evaluationType = cf.evaluation_type === 'argumental' ? 'argumental' : 'factual';
  const evaluationLabel = evaluationType === 'argumental' ? 'plot-based' : 'factual';
  const hasTriplet = fact.subject || fact.relation || fact.object;

  return `
    <div class="cf-item ${evaluationType}" data-id="${id}">
      <div class="cf-summary">
        <span class="cf-kind ${evaluationType}">${evaluationLabel}</span>
        ${hasTriplet ? `
          <span class="cf-summary-subject">${escapeHTML(fact.subject || '?')}</span>
          <span class="cf-summary-rel">${escapeHTML(fact.relation || '?')}</span>
          <span class="cf-summary-obj">${escapeHTML(fact.object || '?')}</span>
        ` : ''}
      </div>
      <div class="cf-diff">
        <span class="cf-diff-old">${escapeHTML(patch.original_text || '—')}</span>
        <span class="cf-diff-arrow">→</span>
        <span class="cf-diff-new">${escapeHTML(patch.modified_text || '—')}</span>
      </div>
      ${cf.reason ? `<div class="cf-reason-text">${escapeHTML(cf.reason)}</div>` : ''}
    </div>
  `;
}
function renderChapters() {
  const panel = $('#panel-capitulos');
  if (currentChapters.length === 0) {
    panel.innerHTML = `<div class="empty-state"><p>No chapters available</p></div>`;
    return;
  }

  panel.innerHTML = `<div class="chapters-grid">${currentChapters.map(chapterCardHTML).join('')}</div>`;

  if (!$('#chapter-modal')) {
    const overlay = document.createElement('div');
    overlay.id = 'chapter-modal';
    overlay.className = 'modal-overlay';
    overlay.innerHTML = `<div class="modal"><button class="modal-close" id="modal-close-btn">✕</button><div id="modal-body"></div></div>`;
    document.body.appendChild(overlay);
    overlay.addEventListener('click', (e) => { if (e.target === overlay) overlay.classList.remove('active'); });
    $('#modal-close-btn').addEventListener('click', () => overlay.classList.remove('active'));
  }

  $$('.chapter-card').forEach(card => {
    card.addEventListener('click', () => openChapterDetail(parseInt(card.dataset.chapter)));
  });
}

function chapterCardHTML(ch) {
  const factsInCh = currentFacts.filter(f => f.chapter === ch.number).length;
  const cfsInCh = currentCFs.filter(cf => cf.chapter === ch.number).length;
  return `
    <div class="chapter-card" data-chapter="${ch.number}">
      <div class="chapter-num">${String(ch.number).padStart(2, '0')}</div>
      <div class="chapter-label">${escapeHTML(ch.label || `Chapter ${ch.number}`)}</div>
      <div class="chapter-stats">
        <span class="chapter-stat"><b>${factsInCh}</b> facts</span>
        <span class="chapter-stat"><b>${cfsInCh}</b> counterfactuals</span>
      </div>
    </div>
  `;
}

async function openChapterDetail(chapterNum) {
  const modal = $('#chapter-modal');
  const body = $('#modal-body');
  const ch = currentChapters.find(c => c.number === chapterNum);
  const chFacts = currentFacts.filter(f => f.chapter === chapterNum);
  const chCFs = currentCFs.filter(cf => cf.chapter === chapterNum);

  body.innerHTML = `
    <h3>${escapeHTML(ch?.label || `Chapter ${chapterNum}`)}</h3>
    <div style="display:flex;gap:10px;margin-bottom:16px;">
      <span class="book-meta-chip">${chFacts.length} hechos</span>
      <span class="book-meta-chip">${chCFs.length} counterfactuals</span>
    </div>
    ${chFacts.length > 0 ? chFacts.map((f, i) => factRowHTML(f, `modal-fact-${chapterNum}-${i}`)).join('') : ''}
    ${chCFs.length > 0 ? `
      <h4 style="font-size:0.85rem;color:var(--text-primary);margin:32px 0 16px;font-weight:600;">Counterfactuals</h4>
      ${chCFs.map((cf, i) => cfItemHTML(cf, `modal-cf-${chapterNum}-${i}`)).join('')}
    ` : ''}
  `;

  modal.classList.add('active');
}

function renderReaderShell() {
  const panel = $('#panel-lectura');
  if (!panel) return;
  readerRequestId++;
  panel.innerHTML = `
    <div class="reader-toolbar">
      <div class="filter-group">
        <label for="reader-evaluation-type">Evaluación</label>
        <select id="reader-evaluation-type">
          <option value="factual">Factual · Datos y personajes</option>
          <option value="argumental">Argumental · Trama y acontecimientos</option>
        </select>
      </div>
      <div class="filter-group">
        <label for="reader-chapter">Capítulo</label>
        <select id="reader-chapter" class="reader-chapter-select">
          ${currentChapters.map(ch => {
            const cfCount = readerEvaluationType === 'argumental'
              ? (ch.applied_argumental_cfs_count || 0)
              : Number.isFinite(ch.applied_cfs_count) ? ch.applied_cfs_count : currentCFs.filter(cf => cf.chapter === ch.number).length;
            const count = ` · ${cfCount} cambio${cfCount === 1 ? '' : 's'}`;
            return `<option value="${escapeHTML(ch.number)}">${String(ch.number).padStart(2, '0')}${count} · ${escapeHTML(ch.label || `Chapter ${ch.number}`)}</option>`;
          }).join('')}
        </select>
      </div>
      <details class="reader-model-picker">
        <summary>Detectores <span id="reader-model-count"></span></summary>
        <div class="reader-models" id="reader-models"></div>
      </details>
      <div class="reader-legend">
        <span><i class="legend-cf"></i> cambio introducido</span>
        <span><i class="legend-det"></i> aviso del modelo</span>
      </div>
    </div>
    <div class="reader-layout">
      <article class="reader-page" id="reader-page"></article>
      <aside class="reader-notes" id="reader-notes"></aside>
    </div>
  `;
  $('#reader-evaluation-type').value = readerEvaluationType;
  $('#reader-chapter').value = readerChapter;
  $('#reader-evaluation-type').addEventListener('change', () => {
    readerEvaluationType = $('#reader-evaluation-type').value;
    readerModelFilter.clear();
    renderReaderShell();
    renderReader();
  });
  $('#reader-chapter').addEventListener('change', () => {
    readerChapter = parseInt($('#reader-chapter').value);
    renderReader();
  });
}

async function renderReader() {
  if (!currentBook || !$('#panel-lectura')) return;
  if (!$('#reader-page')) renderReaderShell();
  const requestId = ++readerRequestId;
  const evaluationType = readerEvaluationType;
  $('#reader-page').innerHTML = `<div class="empty-state"><p>Cargando el capítulo…</p></div>`;
  $('#reader-notes').innerHTML = '';
  try {
    const res = await fetch(`${API}/api/books/${currentBook}/reader/${readerChapter}?type=${evaluationType}`);
    const data = await res.json();
    if (!res.ok || data.error) throw new Error(data.error || `HTTP ${res.status}`);
    if (requestId !== readerRequestId) return;
    const models = data.models || [];
    if (readerEvaluationFiles) {
      readerModelFilter = new Set(data.detections.filter(d => readerEvaluationFiles.includes(d.source_file)).map(d => d.model));
    }
    renderReaderModels(models);
    const enabledDetections = (data.detections || []).filter(d => readerModelFilter.has(d.model));
    $('#reader-page').innerHTML = `
      <header class="reader-page-head">
        <span>${escapeHTML(data.source === 'counterfactual' ? `Copia con cambios de ${data.evaluation_type === 'argumental' ? 'trama' : 'datos'}` : 'Texto original')}</span>
        <span class="reader-counts">
          <span class="reader-count real"><b>${(data.changes || []).length}</b> ${data.changes.length === 1 ? 'cambio introducido' : 'cambios introducidos'}</span>
          <span class="reader-count proposed"><b>${enabledDetections.length}</b> ${enabledDetections.length === 1 ? 'aviso' : 'avisos'} del modelo</span>
        </span>
      </header>
      <div class="reader-text">${renderAnnotatedText(data.text || '', data.changes || [], enabledDetections)}</div>
    `;
    renderReaderNotes(data.changes || [], enabledDetections);
  } catch (e) {
    if (requestId !== readerRequestId) return;
    $('#reader-page').innerHTML = `<div class="empty-state"><p>No se pudo leer este capítulo.</p><small>${escapeHTML(e.message)}</small></div>`;
  }
}

function renderReaderModels(models) {
  const box = $('#reader-models');
  $('#reader-model-count').textContent = `${models.filter(model => readerModelFilter.has(model)).length}/${models.length}`;
  box.innerHTML = models.length ? models.map(model => `
    <label class="reader-model">
      <input type="checkbox" value="${escapeHTML(model)}" ${readerModelFilter.has(model) ? 'checked' : ''}>
      <span>${escapeHTML(model)}</span>
    </label>
  `).join('') : '<span class="reader-muted">Sin avisos</span>';
  box.querySelectorAll('input').forEach(input => {
    input.addEventListener('change', () => {
      readerEvaluationFiles = null;
      input.checked ? readerModelFilter.add(input.value) : readerModelFilter.delete(input.value);
      renderReader();
    });
  });
}

function renderAnnotatedText(text, changes, detections) {
  const spans = [
    ...changes.filter(x => x.span).map(x => ({ ...x.span, kind: 'cf', data: x })),
    ...detections.filter(x => x.span).map(x => ({ ...x.span, kind: 'det', data: x })),
  ].filter(s => s.end > s.start && s.start >= 0 && s.end <= text.length);
  const points = [...new Set([0, text.length, ...spans.flatMap(s => [s.start, s.end])])].sort((a, b) => a - b);
  let html = '';
  for (let i = 0; i < points.length - 1; i++) {
    const start = points[i], end = points[i + 1];
    const chunk = escapeHTML(text.slice(start, end));
    if (!chunk) continue;
    const active = spans.filter(s => s.start < end && s.end > start);
    const cfs = active.filter(s => s.kind === 'cf');
    const dets = active.filter(s => s.kind === 'det');
    if (!active.length) {
      html += chunk;
      continue;
    }
    const tip = [
      ...cfs.map(s => `${uiText("Ejemplo contrafactual")}: ${s.data.original} → ${s.data.modified}`),
      ...dets.map(s => `${s.data.model}: ${s.data.reason || s.data.correction || uiText("detección")}`),
    ].join('\n\n');
    html += `<span class="reader-mark ${cfs.length ? 'reader-cf' : ''} ${dets.length ? 'reader-det' : ''}" data-tip="${escapeHTML(tip)}" tabindex="0">${chunk}</span>`;
    dets.filter(s => s.end === end).forEach(s => {
      if (s.data.correction) {
        html += `<span class="reader-correction" data-tip="${escapeHTML(s.data.reason || '')}" tabindex="0">${escapeHTML(s.data.correction)}</span>`;
      }
    });
  }
  return html;
}

function renderReaderNotes(changes, enabledDetections) {
  const placed = enabledDetections.filter(d => d.span);
  const unplaced = enabledDetections.filter(d => !d.span);
  $('#reader-notes').innerHTML = `
    <section>
      <h3>Cambios introducidos</h3>
      ${changes.length ? changes.map(c => `
        <div class="reader-note cf">
          <p><s>${escapeHTML(c.original)}</s> <span>${escapeHTML(c.modified)}</span></p>
        </div>
      `).join('') : '<p class="reader-muted">No se han introducido cambios en este capítulo.</p>'}
    </section>
    <section>
      <h3>Avisos del modelo</h3>
      ${placed.length ? placed.map(d => `
        <div class="reader-note det">
          <b>${escapeHTML(d.model)}</b>
          <p ${d.correction ? 'translate="no"' : ''}>${escapeHTML(d.correction || 'Sin corrección propuesta')}</p>
        </div>
      `).join('') : '<p class="reader-muted">No hay avisos visibles en este capítulo.</p>'}
    </section>
    ${unplaced.length ? `<section><h3>Avisos sin posición exacta</h3>${unplaced.map(d => `<div class="reader-note det"><b>${escapeHTML(d.model)}</b><p ${d.evidence || d.correction ? 'translate="no"' : ''}>${escapeHTML(d.evidence || d.correction || 'Sin fragmento asociado')}</p></div>`).join('')}</section>` : ''}
  `;
}

function renderRaptorShell() {
  raptorRequestId++;
  const panel = $('#panel-raptor');
  if (!raptorBatteries.length) {
    panel.innerHTML = `<div class="empty-state"><p>No RAPTOR summaries are available for this novel.</p></div>`;
    return;
  }
  panel.innerHTML = `
    <header class="raptor-header">
      <div>
        <span class="raptor-kicker">RAPTOR · narrative memory</span>
        <h3>The story at a glance</h3>
        <p>Move from the broad narrative picture to the original passages that support it.</p>
      </div>
      <div class="raptor-monogram" aria-hidden="true">§</div>
    </header>
    <nav class="raptor-timeline" aria-label="RAPTOR snapshot chapter">
      <span>Manuscript through</span>
      <div>${raptorBatteries.map(item => `
        <button class="${item.chapter === raptorChapter ? 'active' : ''}" data-raptor-chapter="${item.chapter}" aria-label="Story through chapter ${item.chapter}">
          <small>CH</small>${String(item.chapter).padStart(2, '0')}
        </button>
      `).join('')}</div>
    </nav>
    <div id="raptor-content"></div>
  `;
  $$('[data-raptor-chapter]').forEach(button => button.addEventListener('click', () => {
    raptorChapter = parseInt(button.dataset.raptorChapter);
    $$('[data-raptor-chapter]').forEach(item => item.classList.toggle('active', item === button));
    renderRaptor();
  }));
}

async function renderRaptor() {
  if (!currentBook || !raptorChapter || !raptorBatteries.length) return;
  if (!$('#raptor-content')) renderRaptorShell();
  const content = $('#raptor-content');
  const requestId = ++raptorRequestId;
  content.innerHTML = `<div class="empty-state"><p>Opening the narrative memory…</p></div>`;
  try {
    const res = await fetch(`${API}/api/books/${currentBook}/raptor/${raptorChapter}`);
    const data = await res.json();
    if (!res.ok || data.error) throw new Error(data.error || `HTTP ${res.status}`);
    if (requestId !== raptorRequestId) return;
    const nodeMap = new Map(data.nodes.map(node => [node.index, node]));
    const summaries = data.nodes.filter(node => node.layer > 0).length;
    const fragments = data.nodes.length - summaries;
    const roots = (data.roots || []).map(index => nodeMap.get(index)).filter(Boolean);
    content.innerHTML = `
      <section class="raptor-edition">
        <div><span>Current edition</span><b>Through chapter ${data.chapter}</b></div>
        <dl>
          <div><dt>${roots.length}</dt><dd>panoramas</dd></div>
          <div><dt>${summaries - roots.length}</dt><dd>supporting summaries</dd></div>
          <div><dt>${fragments}</dt><dd>source passages</dd></div>
        </dl>
      </section>
      <section class="raptor-index" aria-labelledby="raptor-index-title">
        <header>
          <span>01 / Orientation</span>
          <h4 id="raptor-index-title">Narrative panoramas</h4>
          <p>Each panorama groups a broad part of the story. Open one to inspect its summaries and source passages.</p>
        </header>
        <div class="raptor-index-grid">
          ${roots.map((node, i) => raptorIndexCardHTML(node, nodeMap, i)).join('')}
        </div>
      </section>
      <section class="raptor-reading" aria-label="Narrative panoramas">
        ${roots.map((node, i) => raptorPanoramaHTML(node, nodeMap, i)).join('')}
      </section>
    `;
  } catch (e) {
    if (requestId !== raptorRequestId) return;
    content.innerHTML = `<div class="empty-state"><p>Could not load the RAPTOR summary.</p><small>${escapeHTML(e.message)}</small></div>`;
  }
}

function raptorLeafCount(node, nodeMap, seen = new Set()) {
  if (!node || seen.has(node.index)) return 0;
  if (node.layer === 0) return 1;
  const next = new Set(seen).add(node.index);
  return node.children.reduce((total, index) => total + raptorLeafCount(nodeMap.get(index), nodeMap, next), 0);
}

function raptorIndexCardHTML(node, nodeMap, index) {
  const number = String(index + 1).padStart(2, '0');
  return `
    <a class="raptor-index-card" href="#raptor-panorama-${node.index}">
      <span>${number}</span>
      <small>Narrative panorama</small>
      <p translate="no">${escapeHTML(node.text)}</p>
      <b>${raptorLeafCount(node, nodeMap)} source passages <i>↓</i></b>
    </a>
  `;
}

function raptorPanoramaHTML(node, nodeMap, index) {
  const children = node.children.map(child => nodeMap.get(child)).filter(Boolean);
  const number = String(index + 1).padStart(2, '0');
  return `
    <article class="raptor-panorama" id="raptor-panorama-${node.index}">
      <header><span>${number}</span><div><small>Narrative panorama</small><h4>Panorama ${number}</h4></div></header>
      <p class="raptor-panorama-text">${escapeHTML(node.text)}</p>
      <div class="raptor-support-list">
        <div class="raptor-support-heading"><span>Supporting summaries</span><small>${children.length} blocks · ${raptorLeafCount(node, nodeMap)} source passages</small></div>
        ${children.map((child, i) => raptorNodeHTML(child, nodeMap, i, new Set([node.index]))).join('')}
      </div>
    </article>
  `;
}

function raptorNodeHTML(node, nodeMap, index, ancestors) {
  if (!node || ancestors.has(node.index)) return '';
  const nextAncestors = new Set(ancestors).add(node.index);
  if (node.layer === 0) {
    return `<blockquote class="raptor-fragment"><span>Source passage</span><p translate="no">${escapeHTML(node.text)}</p></blockquote>`;
  }
  const children = node.children.map(index => nodeMap.get(index)).filter(Boolean);
  const number = String(index + 1).padStart(2, '0');
  return `
    <details class="raptor-support">
      <summary>
        <span>${number}</span>
        <div><small>Supporting summary</small><p translate="no">${escapeHTML(node.text)}</p></div>
        <b>${raptorLeafCount(node, nodeMap)} passages</b>
      </summary>
      <div class="raptor-support-body">
        <p translate="no">${escapeHTML(node.text)}</p>
        <div class="raptor-sources">${children.map((child, i) => raptorNodeHTML(child, nodeMap, i, nextAncestors)).join('')}</div>
      </div>
    </details>
  `;
}
let currentSimulation = null;
let graphFocusedNode = '';
let graphTypeFilter = new Set();
let graphMinDegree = 2;
let graphResizeObserver = null;
let graphSize = '';
const NODE_TYPE_COLORS = {
  central:    { fill: '#b9955a', glow: 'rgba(185,149,90,0.55)' },
  subject:    { fill: '#d1b886', glow: 'rgba(209,184,134,0.5)' },
  object:     { fill: '#8fa7b7', glow: 'rgba(143,167,183,0.42)' },
  mixed:      { fill: '#9bb7a3', glow: 'rgba(155,183,163,0.42)' },
  peripheral: { fill: '#a99a8a', glow: 'rgba(169,154,138,0.36)' },
};

function getNodeColor(node) {
  const type = node.type || 'mixed';
  return NODE_TYPE_COLORS[type] || NODE_TYPE_COLORS.mixed;
}

function graphRoleLabel(role) {
  return {
    central: 'central',
    subject: 'subject',
    object: 'object',
    mixed: 'mixed',
    peripheral: 'peripheral',
  }[role] || role;
}

function classifyGraphNode(node, maxDegree) {
  if (node.degree <= 1) return 'peripheral';
  if (node.degree >= Math.max(7, Math.ceil(maxDegree * 0.45))) return 'central';
  if (node.outDegree >= 2 && node.outDegree >= node.inDegree * 2) return 'subject';
  if (node.inDegree >= 2 && node.inDegree >= node.outDegree * 2) return 'object';
  return 'mixed';
}

function buildGraphData() {
  const nodeMap = Object.create(null);
  const links   = [];
  const linkSet = new Set();

  currentFacts.forEach(f => {
    if (!f.subject || !f.object) return;
    if (!nodeMap[f.subject]) nodeMap[f.subject] = { id: f.subject, type: 'mixed', degree: 0, inDegree: 0, outDegree: 0 };
    if (!nodeMap[f.object])  nodeMap[f.object]  = { id: f.object, type: 'mixed', degree: 0, inDegree: 0, outDegree: 0 };
    nodeMap[f.subject].degree++;
    nodeMap[f.subject].outDegree++;
    nodeMap[f.object].degree++;
    nodeMap[f.object].inDegree++;
    const key = `${f.subject}||${f.object}`;
    if (!linkSet.has(key)) {
      linkSet.add(key);
      links.push({ source: f.subject, target: f.object, relation: f.relation });
    }
  });

  const allNodes = Object.values(nodeMap).filter(n => n.degree >= graphMinDegree);
  const maxDegree = Math.max(...allNodes.map(n => n.degree), 1);
  allNodes.forEach(n => n.type = classifyGraphNode(n, maxDegree));
  const nodeIds = new Set(allNodes.map(n => n.id));
  return { nodes: allNodes, links: links.filter(l => nodeIds.has(l.source) && nodeIds.has(l.target)) };
}

function renderGraph() {
  const panel  = $('#panel-grafo');
  const svgEl  = $('#grafo-svg');
  if (!svgEl || !panel) return;
  if (!window.d3) {
    $('#grafo-stats-badge').textContent = 'Could not load D3. Check your connection and reload.';
    return;
  }
  const w = svgEl.clientWidth;
  const h = svgEl.clientHeight;
  if (!graphResizeObserver) {
    graphResizeObserver = new ResizeObserver(() => {
      const nextSize = `${svgEl.clientWidth}x${svgEl.clientHeight}`;
      if (nextSize !== graphSize && svgEl.clientWidth && svgEl.clientHeight && panel.classList.contains('active')) {
        graphSize = nextSize;
        _drawGraph();
      }
    });
    graphResizeObserver.observe(svgEl);
  }
  if (!w || !h) return;
  graphSize = `${w}x${h}`;
  _drawGraph();
}

function _drawGraph() {
  const svgEl = $('#grafo-svg');
  const width  = svgEl.clientWidth;
  const height = svgEl.clientHeight;

  if (currentSimulation) { currentSimulation.stop(); currentSimulation = null; }

  const svg = d3.select('#grafo-svg');
  svg.selectAll('*').remove();

  const { nodes, links } = buildGraphData();
  if (nodes.length === 0) {
    svg.append('text')
      .attr('x', width / 2).attr('y', height / 2)
      .attr('text-anchor', 'middle').attr('fill', '#71717a')
      .attr('font-size', 14).text('No graph data');
    return;
  }
  const defs = svg.append('defs');
  Object.entries(NODE_TYPE_COLORS).forEach(([type, c]) => {
    const f = defs.append('filter').attr('id', `glow-${type}`).attr('x', '-50%').attr('y', '-50%').attr('width', '200%').attr('height', '200%');
    f.append('feGaussianBlur').attr('stdDeviation', '4').attr('result', 'blur');
    const merge = f.append('feMerge');
    merge.append('feMergeNode').attr('in', 'blur');
    merge.append('feMergeNode').attr('in', 'SourceGraphic');
  });
  defs.append('marker')
    .attr('id', 'arrow').attr('viewBox', '0 -5 10 10').attr('refX', 20).attr('refY', 0)
    .attr('markerWidth', 6).attr('markerHeight', 6).attr('orient', 'auto')
    .append('path').attr('d', 'M0,-5L10,0L0,5').attr('fill', 'rgba(104,78,49,0.48)');
  const zoom = d3.zoom().scaleExtent([0.05, 8]).on('zoom', e => g.attr('transform', e.transform));
  svg.call(zoom);

  const g = svg.append('g');
  const zoomTo = (factor) => svg.transition().duration(300).call(zoom.scaleBy, factor);
  const fitAll = (duration = 500) => {
    const bounds = g.node().getBBox();
    if (!bounds.width || !bounds.height) return;
    const scale = Math.max(0.05, Math.min(1.2, 0.82 / Math.max(bounds.width / width, bounds.height / height)));
    const x = width / 2 - scale * (bounds.x + bounds.width / 2);
    const y = height / 2 - scale * (bounds.y + bounds.height / 2);
    const transform = d3.zoomIdentity.translate(x, y).scale(scale);
    duration ? svg.transition().duration(duration).call(zoom.transform, transform) : svg.call(zoom.transform, transform);
  };
  $('#btn-zoom-in').onclick  = () => zoomTo(1.4);
  $('#btn-zoom-out').onclick = () => zoomTo(0.7);
  $('#btn-zoom-fit').onclick = () => fitAll();
  $('#btn-graph-export').onclick = exportGraphSVG;
  const sim = d3.forceSimulation(nodes)
    .force('link',    d3.forceLink(links).id(d => d.id).distance(d => 48 + nodeRadius(d.source) + nodeRadius(d.target)).strength(0.35))
    .force('charge',  d3.forceManyBody().strength(d => -90 - nodeRadius(d) * 8))
    .force('center',  d3.forceCenter(width / 2, height / 2))
    .force('x',       d3.forceX(width / 2).strength(0.025))
    .force('y',       d3.forceY(height / 2).strength(0.025))
    .force('collide', d3.forceCollide().radius(d => nodeRadius(d) + 14).iterations(2))
    .stop();
  currentSimulation = sim;
  const linkG = g.append('g').attr('class', 'links');
  const linkLine = linkG.selectAll('line').data(links).join('line')
    .attr('stroke', 'rgba(104,78,49,0.16)')
    .attr('stroke-width', 1.2)
    .attr('marker-end', 'url(#arrow)');

  const linkLabel = linkG.selectAll('text').data(links).join('text')
    .text(d => d.relation || '')
    .attr('text-anchor', 'middle')
    .attr('font-size', 10)
    .attr('font-family', "'IBM Plex Mono', monospace")
    .attr('fill', 'rgba(79,57,35,0.82)')
    .attr('opacity', 0)
    .attr('pointer-events', 'none');
  const nodeG = g.append('g').attr('class', 'nodes');
  const nodeEl = nodeG.selectAll('g').data(nodes).join('g')
    .attr('class', 'node')
    .style('cursor', 'pointer')
    .call(d3drag(sim));
  nodeEl.append('circle')
    .attr('r', d => nodeRadius(d) + 4)
    .attr('fill', 'none')
    .attr('stroke', d => getNodeColor(d).glow)
    .attr('stroke-width', 2)
    .attr('opacity', 0.6);
  nodeEl.append('circle')
    .attr('r', d => nodeRadius(d))
    .attr('fill', d => getNodeColor(d).fill)
    .attr('filter', d => {
      return `url(#glow-${d.type || 'mixed'})`;
    })
    .attr('stroke', '#fffaf2')
    .attr('stroke-width', 2);
  const nodeLabel = nodeEl.append('text')
    .text(d => truncate(d.id, 18))
    .attr('dy', d => nodeRadius(d) + 13)
    .attr('text-anchor', 'middle')
    .attr('font-size', d => d.degree > 5 ? 11 : 9)
    .attr('font-family', "'IBM Plex Sans', sans-serif")
    .attr('fill', d => d.degree > 3 ? '#3d3024' : '#806a51')
    .attr('font-weight', d => d.degree > 5 ? '600' : '400')
    .attr('display', d => d.degree >= 4 ? null : 'none')
    .attr('pointer-events', 'none');
  let tooltip = document.getElementById('graph-tooltip');
  if (!tooltip) {
    tooltip = document.createElement('div');
    tooltip.id = 'graph-tooltip';
    tooltip.className = 'graph-tooltip';
    document.body.appendChild(tooltip);
  }

  const applyFocus = (id = '') => {
    graphFocusedNode = id;
    const related = id ? links.filter(l => linkTouches(l, id)) : [];
    const relatedIds = new Set([id, ...related.flatMap(l => [linkSourceId(l), linkTargetId(l)])]);
    const focusedType = !id && graphTypeFilter.size ? [...graphTypeFilter][0] : '';
    const typeIds = new Set(focusedType ? nodes.filter(n => n.type === focusedType).map(n => n.id) : []);
    nodeEl.attr('opacity', n => id ? (relatedIds.has(n.id) ? 1 : 0.14) : focusedType ? (typeIds.has(n.id) ? 1 : 0.08) : 1);
    linkLine
      .attr('stroke', l => id ? (linkTouches(l, id) ? 'rgba(168,121,61,0.72)' : 'rgba(104,78,49,0.07)') : focusedType ? (typeIds.has(linkSourceId(l)) || typeIds.has(linkTargetId(l)) ? 'rgba(104,78,49,0.28)' : 'rgba(104,78,49,0.03)') : 'rgba(104,78,49,0.16)')
      .attr('stroke-width', l => id && linkTouches(l, id) ? 2.3 : 1.2);
    linkLabel.attr('opacity', l => id && linkTouches(l, id) ? 1 : 0);
    nodeLabel.attr('display', n => n.degree >= 4 || (id && relatedIds.has(n.id)) || (focusedType && typeIds.has(n.id) && n.degree > 1) ? null : 'none');
    renderGraphInspector(id, nodes, links);
  };

  nodeEl
    .on('click', (event, d) => {
      applyFocus(graphFocusedNode === d.id ? '' : d.id);
      event.stopPropagation();
    })
    .on('mouseover', (event, d) => {
      const relatedLinks = links.filter(l => linkTouches(l, d.id));
      tooltip.innerHTML = `
        <div class="gtt-name">${escapeHTML(d.id)}</div>
        <div class="gtt-meta">${escapeHTML(graphRoleLabel(d.type))} · ${d.degree} connections · ${relatedLinks.length} relations</div>
      `;
      tooltip.style.display = 'block';
      if (!graphFocusedNode) {
        nodeEl.attr('opacity', n => relatedLinks.some(l => linkTouches(l, n.id)) || n.id === d.id ? 1 : 0.2);
        linkLine.attr('stroke', l => linkTouches(l, d.id) ? 'rgba(168,121,61,0.56)' : 'rgba(104,78,49,0.07)');
        linkLabel.attr('opacity', l => linkTouches(l, d.id) ? 1 : 0);
        nodeLabel.attr('display', n => n.degree >= 4 || relatedLinks.some(l => linkTouches(l, n.id)) || n.id === d.id ? null : 'none');
      }
    })
    .on('mousemove', (event) => {
      tooltip.style.left = (event.clientX + 14) + 'px';
      tooltip.style.top  = (event.clientY - 10) + 'px';
    })
    .on('mouseout', () => {
      tooltip.style.display = 'none';
      applyFocus(graphFocusedNode);
  });
  setupGraphToolbar(nodes, applyFocus, svg, zoom, width, height);
  renderGraphLegend(svg, width, height);
  const updateGraphPositions = () => {
    linkLine
      .attr('x1', d => d.source.x).attr('y1', d => d.source.y)
      .attr('x2', d => d.target.x).attr('y2', d => d.target.y);
    linkLabel
      .attr('x', d => (d.source.x + d.target.x) / 2)
      .attr('y', d => (d.source.y + d.target.y) / 2);
    nodeEl.attr('transform', d => `translate(${d.x},${d.y})`);
  };
  sim.on('tick', updateGraphPositions).tick(240);
  updateGraphPositions();
  fitAll(0);
  const badge = $('#grafo-stats-badge');
  if (badge) badge.textContent = `${nodes.length} nodes · ${links.length} edges`;
  renderGraphInspector(graphFocusedNode, nodes, links);
}

function setupGraphToolbar(nodes, applyFocus, svg, zoom, width, height) {
  const search = $('#graph-search');
  const options = $('#graph-node-options');
  const filters = $('#graph-type-filters');
  const degreeInput = $('#graph-min-degree');
  options.innerHTML = nodes.map(n => `<option value="${escapeHTML(n.id)}"></option>`).join('');
  degreeInput.value = graphMinDegree;
  degreeInput.onchange = () => {
    graphMinDegree = Math.max(1, Math.min(20, parseInt(degreeInput.value) || 1));
    graphFocusedNode = '';
    renderGraph();
  };
  search.value = graphFocusedNode;
  search.onchange = () => focusGraphNode(search.value.trim(), nodes, applyFocus, svg, zoom, width, height);
  search.onkeydown = e => {
    if (e.key === 'Enter') focusGraphNode(search.value.trim(), nodes, applyFocus, svg, zoom, width, height);
  };
  $('#btn-graph-clear').onclick = () => {
    search.value = '';
    graphTypeFilter.clear();
    filters.querySelectorAll('.graph-filter').forEach(btn => btn.classList.remove('active'));
    applyFocus('');
  };
  filters.innerHTML = Object.keys(NODE_TYPE_COLORS).map(type => `
    <button class="graph-filter ${graphTypeFilter.has(type) ? 'active' : ''}" data-type="${escapeHTML(type)}">${escapeHTML(graphRoleLabel(type))}</button>
  `).join('');
  filters.querySelectorAll('.graph-filter').forEach(btn => {
    btn.onclick = () => {
      const type = btn.dataset.type;
      graphTypeFilter = graphTypeFilter.has(type) ? new Set() : new Set([type]);
      graphFocusedNode = '';
      filters.querySelectorAll('.graph-filter').forEach(filter => filter.classList.toggle('active', graphTypeFilter.has(filter.dataset.type)));
      applyFocus('');
    };
  });
  if (graphFocusedNode) focusGraphNode(graphFocusedNode, nodes, applyFocus, svg, zoom, width, height);
  else applyFocus('');
}

function focusGraphNode(id, nodes, applyFocus, svg, zoom, width, height) {
  const node = nodes.find(n => n.id.toLowerCase() === id.toLowerCase()) || nodes.find(n => n.id.toLowerCase().includes(id.toLowerCase()));
  if (!node) return;
  graphFocusedNode = node.id;
  $('#graph-search').value = node.id;
  applyFocus(node.id);
  if (Number.isFinite(node.x) && Number.isFinite(node.y)) {
    svg.transition().duration(450).call(
      zoom.transform,
      d3.zoomIdentity.translate(width / 2, height / 2).scale(1.25).translate(-node.x, -node.y)
    );
  }
}

function exportGraphSVG() {
  const svgEl = $('#grafo-svg');
  if (!svgEl) return;
  const blob = new Blob([new XMLSerializer().serializeToString(svgEl)], { type: 'image/svg+xml' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `${currentBook || 'graph'}-graph.svg`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function renderGraphInspector(id, nodes, links) {
  const panel = $('#graph-inspector');
  if (!panel) return;

  if (!id) {
    panel.innerHTML = '';
    return;
  }

  const node = nodes.find(n => n.id === id) || { id, type: 'mixed', degree: 0, inDegree: 0, outDegree: 0 };
  const facts = currentFacts.filter(f => f.subject === id || f.object === id);
  const outgoing = facts.filter(f => f.subject === id);
  const incoming = facts.filter(f => f.object === id);
  const chapters = [...new Set(facts.map(f => f.chapter).filter(Boolean))].sort((a, b) => a - b);
  const relations = countBy(facts.map(f => f.relation).filter(Boolean)).slice(0, 6);
  const neighbors = [...new Set(links.filter(l => linkTouches(l, id)).flatMap(l => [linkSourceId(l), linkTargetId(l)]).filter(n => n !== id))].slice(0, 8);
  const cfs = currentCFs.filter(cf => {
    const fact = cf.counterfactual_fact || {};
    return fact.subject === id || fact.object === id;
  });

  panel.innerHTML = `
    <div class="graph-inspector-head">
      <span class="node-type-pill ${escapeHTML(node.type)}">${escapeHTML(graphRoleLabel(node.type))}</span>
      <button class="graph-panel-close" id="graph-panel-close">×</button>
      <h3>${escapeHTML(id)}</h3>
    </div>
    <div class="graph-metrics">
      <div><b>${facts.length}</b><span>facts</span></div>
      <div><b>${node.inDegree || incoming.length}</b><span>incoming</span></div>
      <div><b>${node.outDegree || outgoing.length}</b><span>outgoing</span></div>
      <div><b>${cfs.length}</b><span>counterfactuals</span></div>
    </div>
    <div class="graph-actions-row">
      <button class="graph-action" id="graph-action-facts">View facts</button>
      ${chapters[0] ? `<button class="graph-action" id="graph-action-read" data-chapter="${chapters[0]}">Read ch. ${chapters[0]}</button>` : ''}
    </div>
    <section>
      <h4>Chapters</h4>
      <div class="graph-chip-row">${chapters.slice(0, 16).map(ch => `<button class="graph-chip graph-chapter" data-chapter="${ch}">${ch}</button>`).join('') || '<span class="graph-muted">No chapters</span>'}</div>
    </section>
    <section>
      <h4>Frequent relations</h4>
      ${relations.map(([name, count]) => `<div class="graph-relation-row"><span>${escapeHTML(name)}</span><b>${count}</b></div>`).join('') || '<p class="graph-muted">No relations</p>'}
    </section>
    <section>
      <h4>Connected to</h4>
      <div class="graph-chip-row">${neighbors.map(n => `<button class="graph-chip graph-neighbor" data-node="${escapeHTML(n)}">${escapeHTML(n)}</button>`).join('') || '<span class="graph-muted">No visible neighbors</span>'}</div>
    </section>
    <section>
      <h4>Highlighted facts</h4>
      ${facts.slice(0, 5).map(f => `
        <article class="graph-fact">
          <b>Ch. ${escapeHTML(f.chapter || '—')}</b>
          <p>${escapeHTML(f.subject)} <span>${escapeHTML(f.relation)}</span> ${escapeHTML(f.object)}</p>
          ${f.evidence ? `<small>${escapeHTML(truncate(f.evidence.replace(/\n/g, ' '), 150))}</small>` : ''}
        </article>
      `).join('') || '<p class="graph-muted">No facts for this node</p>'}
    </section>
  `;
  $('#graph-panel-close').onclick = () => {
    $('#graph-search').value = '';
    $('#btn-graph-clear').click();
  };
  $('#graph-action-facts').onclick = () => {
    $('#filter-chapter').value = 'all';
    $('#filter-type').value = 'all';
    $('#filter-subject').value = 'all';
    $('#filter-search').value = id;
    applyFilters();
    activateTab('hechos');
  };
  const readBtn = $('#graph-action-read');
  if (readBtn) readBtn.onclick = () => openReaderAtChapter(parseInt(readBtn.dataset.chapter));
  panel.querySelectorAll('.graph-chapter').forEach(btn => {
    btn.onclick = () => openReaderAtChapter(parseInt(btn.dataset.chapter));
  });
  panel.querySelectorAll('.graph-neighbor').forEach(btn => {
    btn.onclick = () => {
      const search = $('#graph-search');
      search.value = btn.dataset.node;
      search.dispatchEvent(new Event('change'));
    };
  });
}

function openReaderAtChapter(chapter) {
  if (!chapter) return;
  readerChapter = chapter;
  renderReaderShell();
  activateTab('lectura');
}

function countBy(values) {
  const counts = {};
  values.forEach(v => counts[v] = (counts[v] || 0) + 1);
  return Object.entries(counts).sort((a, b) => b[1] - a[1]);
}

function linkSourceId(link) { return typeof link.source === 'object' ? link.source.id : link.source; }
function linkTargetId(link) { return typeof link.target === 'object' ? link.target.id : link.target; }
function linkTouches(link, id) { return linkSourceId(link) === id || linkTargetId(link) === id; }

function renderGraphLegend(svg, width, height) {
  const types = Object.entries(NODE_TYPE_COLORS);
  const legendWidth = 140;
  const legendHeight = types.length * 20 + 16;
  const lg = svg.append('g').attr('transform', `translate(${Math.max(16, width - legendWidth - 16)}, ${Math.max(16, height - legendHeight - 16)})`);
  lg.append('rect').attr('rx', 6).attr('width', legendWidth).attr('height', legendHeight)
    .attr('fill', 'rgba(255,250,242,0.9)').attr('stroke', 'rgba(104,78,49,0.16)').attr('stroke-width', 1);
  types.forEach(([type, c], i) => {
    const row = lg.append('g').attr('transform', `translate(10, ${i * 20 + 12})`);
    row.append('circle').attr('r', 5).attr('cx', 5).attr('cy', 0).attr('fill', c.fill);
    row.append('text').attr('x', 16).attr('y', 4)
      .attr('font-size', 9).attr('font-family', "'IBM Plex Sans', sans-serif")
      .attr('fill', '#66533f').text(graphRoleLabel(type));
  });
}

function nodeRadius(d) { return Math.min(Math.sqrt(d.degree) * 5 + 6, 28); }
function truncate(s, n) { return s && s.length > n ? s.slice(0, n) + '…' : (s || ''); }

function d3drag(simulation) {
  function dragstarted(event, d) {
    if (!event.active) simulation.alphaTarget(0.3).restart();
    d.fx = d.x; d.fy = d.y;
  }
  function dragged(event, d) { d.fx = event.x; d.fy = event.y; }
  function dragended(event, d) {
    if (!event.active) simulation.alphaTarget(0);
    d.fx = null; d.fy = null;
  }
  return d3.drag().on('start', dragstarted).on('drag', dragged).on('end', dragended);
}

function groupByChapter(items, key) {
  const groups = {};
  items.forEach(item => {
    const ch = item[key] || 0;
    if (!groups[ch]) groups[ch] = [];
    groups[ch].push(item);
  });
  const sorted = {};
  Object.keys(groups).sort((a, b) => parseInt(a) - parseInt(b)).forEach(k => sorted[k] = groups[k]);
  return sorted;
}

function escapeHTML(str) {
  if (str === null || str === undefined) return '';
  return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function debounce(fn, ms) {
  let timer;
  return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), ms); };
}
