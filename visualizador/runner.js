const API_BASE = '';
let activeTool = 'evaluar';
let activeJobId = null;
let pollTimer = null;
let nextLine = 0;
let runnerSchema = null;
let activePipelineStage = null;
let pipelineJobId = null;
let pipelinePollTimer = null;
let pipelineNextLine = 0;
let pipelineSelectedBooks = new Set();
const $r = (id) => document.getElementById(id);
document.addEventListener('DOMContentLoaded', initRunner);

function initRunner() {
  document.querySelectorAll('.sidebar-nav-btn').forEach(btn => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  });
  $r('btn-run').addEventListener('click', onRun);
  $r('btn-stop').addEventListener('click', onStop);
  $r('btn-scroll-bottom').addEventListener('click', () => {
    const body = $r('terminal-body');
    body.scrollTop = body.scrollHeight;
  });
  $r('btn-copy-output').addEventListener('click', () => {
    const text = $r('terminal-body').innerText;
    navigator.clipboard.writeText(text).then(() => flashStatus('Copiado ✓', 'success'));
  });
  $r('btn-clear-terminal').addEventListener('click', clearTerminal);
  window.onBookSelectedForRunner = id => {
    autoFillPaths(id);
    if (id && $r('multi-panel').hidden && !pipelineSelectedBooks.has(id)) {
      pipelineSelectedBooks = new Set([id]);
      renderPipeline();
    }
  };
  $r('pipeline-btn-stop').onclick = () => stopJob(pipelineJobId);
  initPipelineControls();
  loadSchema();
}

async function loadSchema() {
  try {
    const res = await fetch(`${API_BASE}/api/pipeline/schema`);
    runnerSchema = await res.json();
    $r('ei-base-url').value = runnerSchema.base_url;
    renderRunnerTools();
    window.onBookSelectedForRunner(window.currentBook || window.visualizerBooks?.[0]?.id);
    $r('ei-libro').onchange = e => selectBook(e.target.value);
    $r('ei-tipo').onchange = updateModeVisibility;
    renderPipeline();
    switchTool(activeTool);
  } catch (e) {
    $r('runner-forms-container').innerHTML = `<div class="empty-state"><p>No se pudieron cargar las opciones. Recarga la página.</p></div>`;
  }
}

function switchView(view) {
  document.querySelectorAll('.sidebar-nav-btn').forEach(b => b.classList.toggle('active', b.dataset.view === view));

  $r('main-content').scrollTop = 0;
  const welcomeEl = $r('welcome-screen');
  const bookEl = $r('book-view');
  const pipelineEl = $r('pipeline-view');
  const runnerEl = $r('runner-view');
  const bookList = $r('book-list');

  if (view === 'datos') {
    pipelineEl.classList.remove('active');
    runnerEl.classList.remove('active');
    if (window.currentBook) {
      welcomeEl.classList.remove('active');
      bookEl.classList.add('active');
    } else {
      welcomeEl.classList.add('active');
      bookEl.classList.remove('active');
    }
    bookList.style.display = '';
  } else if (view === 'pipeline') {
    welcomeEl.classList.remove('active');
    bookEl.classList.remove('active');
    runnerEl.classList.remove('active');
    pipelineEl.classList.add('active');
    bookList.style.display = '';
  } else {
    welcomeEl.classList.remove('active');
    bookEl.classList.remove('active');
    pipelineEl.classList.remove('active');
    runnerEl.classList.add('active');
    bookList.style.display = '';
  }
}
function switchTool(tool) {
  activeTool = tool;
  document.querySelectorAll('[data-tool]').forEach(b => b.classList.toggle('active', b.dataset.tool === tool));
  document.querySelectorAll('.runner-form').forEach(f => f.classList.remove('active'));
  const form = $r(`form-${tool}`);
  if (form) form.classList.add('active');
  hideCmdPreview();
  updateGuide();
  $r('score-results').style.display = 'none';
  $r('read-result').hidden = true;
  if (!activeJobId) {
    $r('run-details').hidden = true;
    flashStatus('');
  }
}

function renderRunnerTools() {
  const [evaluate, score] = runnerSchema.eval_tools;
  $r('runner-tool-selector').innerHTML = [evaluate, score].map((tool,i) => `
    <button class="runner-tool-btn" data-tool="${tool.id}">
      <span class="choice-symbol" aria-hidden="true">${i ? '%' : '?'}</span>
      <span><strong>${escHTML(tool.label)}</strong><span>${escHTML(tool.description)}</span></span>
    </button>`).join('');
  document.querySelectorAll('[data-tool]').forEach(btn => btn.onclick = () => switchTool(btn.dataset.tool));
  const [basic, paths, facts, plot, generation] = evaluate.param_sections;
  const [book,...range] = basic.params;
  const advanced = section => `<details class="advanced"><summary>${escHTML(section.label)}</summary>
      <div class="form-grid">${section.params.map(renderField).join('')}</div></details>`;
  const methods = section => `<section><h4>${escHTML(section.label)}</h4><div class="form-grid">
    ${section.params.map(renderField).join('')}</div></section>`;
  $r('runner-forms-container').innerHTML = `
    <div class="book-line">${renderField(book)}<span id="eval-count"></span></div>
    <div class="runner-form stage-sheet" id="form-evaluar">
      <div class="scope">${range.map(renderField).join('')}</div>
      <div class="shortcuts">
        <button class="link-action" id="one-chapter">Solo el capítulo inicial</button>
        <button class="link-action" id="all-chapters">Hasta el final</button>
      </div>
      <details class="advanced" id="method-options"><summary>Elegir cómo comparar los capítulos</summary>
        <p>Selecciona varios métodos si quieres comparar sus resultados. Cada método requiere más consultas al modelo.</p>
        ${methods(facts)}${methods(plot)}
      </details>
      ${advanced(paths)}${advanced(generation)}
    </div>
    <div class="runner-form stage-sheet" id="form-score">
      <h3>¿Cuántos cambios de datos se han encontrado?</h3>
      <p>Se compararán los avisos del modelo con los cambios conocidos. Los resultados son estimaciones automáticas.</p>
      <p id="score-source" class="outcome"></p>
      ${score.param_sections.map(advanced).join('')}
    </div>`;
  $r('one-chapter').onclick = () => { $r('ei-hasta').value = $r('ei-desde').value; updateGuide(); };
  $r('all-chapters').onclick = () => { $r('ei-hasta').value = ''; updateGuide(); };
  $r('runner-forms-container').oninput = updateGuide;
}

function updateGuide() {
  const book = window.visualizerBooks?.find(b => b.id === $r('ei-libro').value);
  if (!book) return;
  $r('eval-count').textContent = book.chapters_count + ' capítulos';
  const guide = $r('run-guide');
  const source = $r('sc-evaluacion').value;
  const historical = source.match(/resultados_TFG\/salidas_([^/]+)/);
  $r('score-source').textContent = historical ? 'Resultados históricos de ' + historical[1] + '. Puedes cambiar el archivo de entrada.' : 'Se usará el archivo de evaluación seleccionado para esta novela.';
  if (activeTool === 'score') {
    guide.textContent = 'Este cálculo se realiza en tu equipo y no consume consultas al modelo.';
    return;
  }
  const p = buildEvaluarParams();
  const n = (p.hasta || book.chapters_count) - p.desde + 1;
  const f = p.tipo !== 'argumental';
  const a = p.tipo !== 'factual';
  const missing = f && book.stages.aplicar_counterfactuals_factuales !== 'done' ? 'factual'
    : a && book.stages.aplicar_counterfactuals_argumentales !== 'done' ? 'argumental' : '';
  if (missing) {
    guide.innerHTML = 'Falta una copia con cambios de ' + (missing === 'factual' ? 'datos' : 'trama') +
      '. <button class="link-action" id="go-prepare">Preparar la copia →</button>';
    $r('go-prepare').onclick = () => {
      prepKind = missing;
      pipelineSelectedBooks = new Set([book.id]);
      $r('multi-panel').hidden = true;
      chooseStage(routes[missing].find(step => book.stages[step] !== 'done'));
      switchView('pipeline');
    };
    return;
  }
  const methods = [...(f ? p.modos_factuales : []), ...(a ? p.modos_argumentales : [])];
  if ((f && !p.modos_factuales.length) || (a && !p.modos_argumentales.length)) {
    guide.textContent = 'Elige al menos un método para cada tipo de comprobación.';
  } else if (n < 1 || p.desde > book.chapters_count || p.hasta > book.chapters_count) {
    guide.textContent = 'Revisa el intervalo. Esta novela tiene ' + book.chapters_count + ' capítulos.';
  } else {
    guide.textContent = (n === 1 ? 'Capítulo ' + p.desde : n + ' capítulos') + ' · ' +
      methods.map(modeLabel).join(' · ');
  }
}

function modeLabel(value) {
  const sections = runnerSchema.eval_tools[0].param_sections;
  return sections.flatMap(s => s.params).find(p => p.flag_value === value)?.label || value;
}

function renderField(p) {
  if (p.type === 'boolean') {
    return `
      <label class="toggle-item ${p.wide ? 'form-field-wide' : ''}">
        <input id="${escAttr(p.id)}" type="checkbox" value="${escAttr(p.flag_value || p.id)}" ${p.default ? 'checked' : ''}>
        <span class="toggle-visual"></span>
        <span>
          <span class="toggle-label" title="${escAttr(p.flag_value || p.label)}">${escHTML(p.label)}</span>
          ${p.hint && !p.hint.startsWith('--') ? `<span class="toggle-hint">${escHTML(p.hint)}</span>` : ''}
        </span>
      </label>
    `;
  }
  const attrs = [
    `id="${escAttr(p.id)}"`,
    `type="${p.type === 'password' ? 'password' : p.type === 'number' ? 'number' : 'text'}"`,
    p.placeholder ? `placeholder="${escAttr(p.placeholder)}"` : '',
    p.default !== undefined ? `value="${escAttr(p.default)}"` : '',
    p.min !== undefined ? `min="${escAttr(p.min)}"` : '',
    p.max !== undefined ? `max="${escAttr(p.max)}"` : '',
    p.step !== undefined ? `step="${escAttr(p.step)}"` : '',
    p.required ? 'required' : '',
    p.isPath ? 'class="input-path"' : '',
  ].filter(Boolean).join(' ');
  const input = p.type === 'select'
    ? `<select id="${escAttr(p.id)}">${(p.options || []).map(o => `<option value="${escAttr(o.value)}">${escHTML(o.label)}</option>`).join('')}</select>`
    : `<input ${attrs}>`;
  return `
    <div class="form-field ${p.wide ? 'form-field-wide' : ''}">
      <label for="${escAttr(p.id)}">${escHTML(p.label)}${p.required ? '<span class="required"> *</span>' : ''}</label>
      ${input}
    </div>
  `;
}

function updateModeVisibility() {
  const type = $r('ei-tipo').value;
  $r('ei-mode-ft').closest('section').hidden = type === 'argumental';
  $r('ei-arg-topk').closest('section').hidden = type === 'factual';
  updateGuide();
}

function autoFillPaths(bookId) {
  const book = window.visualizerBooks?.find(b => b.id === bookId);
  if (!book || !$r('ei-libro')) return;
  $r('ei-libro').replaceChildren(...window.visualizerBooks.map(b => new Option(bookLabel(b.id), b.id)));
  $r('ei-libro').value = bookId;
  $r('ei-desde').value = $r('ei-hasta').value = Math.min(book.start, book.chapters_count || book.start);
  $r('ei-desde').max = $r('ei-hasta').max = book.chapters_count || '';
  for (const [id, path] of Object.entries(book.paths)) $r(id).value = path;
  $r('ei-salida-factual').value = '';
  $r('ei-salida-argumental').value = '';
  const plot = book.stages.aplicar_counterfactuals_argumentales === 'done';
  const facts = book.stages.aplicar_counterfactuals_factuales === 'done';
  $r('ei-tipo').value = plot ? (facts ? 'todo' : 'argumental') : 'factual';
  updateModeVisibility();
}
function buildEvaluarParams() {
  const modesFactual = [];
  ['ei-mode-ft', 'ei-mode-ftr', 'ei-mode-rlmdt', 'ei-mode-rlmdtr'].forEach(id => {
    const el = $r(id);
    if (el && el.checked) modesFactual.push(el.value);
  });

  const modesArgumental = [];
  ['ei-arg-topk', 'ei-arg-all', 'ei-arg-text'].forEach(id => {
    const el = $r(id);
    if (el && el.checked) modesArgumental.push(el.value);
  });

  const params = {
    libro: $r('ei-libro').value.trim() || null,
    tipo: $r('ei-tipo').value,
    errores_argumentales: $r('ei-errores-arg').value.trim(),
    traza_reemplazos_argumental: $r('ei-traza-arg').value.trim(),
    raptor_local: $r('ei-raptor').value.trim(),
    raptor_fuente: $r('ei-bd-arg').checked ? 'mongodb' : 'local',
    usar_bd_tripletas: $r('ei-bd').checked,
    desde: parseInt($r('ei-desde').value) || 2,
    modos_factuales: modesFactual,
    modos_argumentales: modesArgumental,
    raptor_incluir_chunks: $r('ei-arg-chunks').checked,
  };

  const hasta = $r('ei-hasta').value.trim();
  if (hasta) params.hasta = parseInt(hasta);

  const originales = $r('ei-originales').value.trim();
  if (originales) params.originales = originales;
  const errores = $r('ei-errores').value.trim();
  if (errores) params.errores = errores;
  const traza = $r('ei-traza').value.trim();
  if (traza) params.traza_reemplazos = traza;
  const tripletas = $r('ei-tripletas').value.trim();
  if (tripletas) params.tripletas = tripletas;

  const temperatura = $r('ei-temperatura').value.trim();
  if (temperatura) params.temperatura = parseFloat(temperatura);
  const maxTokens = $r('ei-max-tokens').value.trim();
  if (maxTokens) params.max_tokens = parseInt(maxTokens);
  const topK = $r('ei-top-k').value.trim();
  if (topK) params.top_k = parseInt(topK);
  const salidaF = $r('ei-salida-factual').value.trim();
  if (salidaF) params.salida_factual = salidaF;
  const salidaA = $r('ei-salida-argumental').value.trim();
  if (salidaA) params.salida_argumental = salidaA;

  return params;
}

function initPipelineControls() {
  $r('prep-book').onchange = e => selectBook(e.target.value);
  document.querySelectorAll('[data-kind]').forEach(btn => btn.onclick = () => {
    prepKind = btn.dataset.kind;
    chooseStage(routes[prepKind][0]);
  });
  $r('multi-open').onclick = () => {
    const panel = $r('multi-panel');
    panel.hidden = !panel.hidden;
    if (panel.hidden) {
      const first = [...pipelineSelectedBooks][0] || window.visualizerBooks[0]?.id;
      pipelineSelectedBooks = new Set(first ? [first] : []);
      if (first) selectBook(first);
    }
    renderPipeline();
  };
  $r('pipeline-books-grid').onchange = e => {
    const id = e.target.dataset.book;
    if (e.target.checked) pipelineSelectedBooks.add(id);
    else pipelineSelectedBooks.delete(id);
    renderPipeline();
  };
  $r('pipeline-refresh').onclick = renderPipelineBooks;
  $r('pipeline-btn-scroll-bottom').addEventListener('click', () => {
    const body = $r('pipeline-terminal-body');
    body.scrollTop = body.scrollHeight;
  });
  $r('pipeline-btn-copy').addEventListener('click', () => {
    navigator.clipboard.writeText($r('pipeline-terminal-body').innerText);
  });
  $r('pipeline-btn-clear').addEventListener('click', () => {
    $r('pipeline-terminal-section').style.display = 'none';
  });
}

const routes = {
  factual: ['hechos', 'counterfactuals_factuales', 'aplicar_counterfactuals_factuales'],
  argumental: ['raptor', 'counterfactuals_argumentales', 'aplicar_counterfactuals_argumentales'],
};
let prepKind = 'factual';
let runningStage;
let runningBooks = [];

function chooseStage(id) {
  if (!pipelineJobId) {
    $r('pipeline-activity').hidden = true;
    $r('pipeline-job-status').textContent = '';
    $r('pipeline-terminal-section').style.display = 'none';
  }
  activePipelineStage = id;
  renderPipeline();
}

function openEvaluation(id, kind) {
  selectBook(id).then(() => {
    switchView('ejecutar');
    switchTool('evaluar');
    $r('ei-tipo').value = kind;
    const field = kind === 'factual' ? 'applied_cfs_count' : 'applied_argumental_cfs_count';
    const first = currentChapters.find(c => c[field] > 0);
    if (first) $r('ei-desde').value = $r('ei-hasta').value = first.number;
    updateModeVisibility();
  });
}

function renderPipeline() {
  if (!runnerSchema || !window.visualizerBooks) return;
  const list = window.visualizerBooks;
  const selected = list.filter(b => pipelineSelectedBooks.has(b.id));
  const book = selected[0];
  const multi = !$r('multi-panel').hidden;
  $r('prep-book').replaceChildren(...list.map(b => new Option(bookLabel(b.id), b.id)));
  $r('prep-book').value = book?.id || '';
  $r('prep-book').disabled = multi;
  $r('prep-count').textContent = multi ? selected.length + ' seleccionadas' : book ? book.chapters_count + ' capítulos' : 'Añade una novela para empezar';
  $r('multi-open').textContent = multi ? 'Usar una sola' : 'Elegir varias';
  $r('multi-open').setAttribute('aria-expanded', multi);
  document.querySelectorAll('[data-kind]').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.kind === prepKind);
    btn.setAttribute('aria-pressed', btn.dataset.kind === prepKind);
  });
  const steps = routes[prepKind];
  activePipelineStage ||= steps[0];
  const ready = id => selected.length && selected.every(b => b.stages[id] === 'done');
  $r('pipeline-stage-tabs').innerHTML = steps.map((id,i) => {
    const active = id === activePipelineStage || (i === 1 && activePipelineStage === 'counterfactuals');
    const stage = runnerSchema.pipeline_stages.find(s => s.id === id);
    return `<button class="pipeline-stage-tab ${active ? 'active' : ''}" aria-pressed="${active}" data-stage="${id}">
      <span class="step-index">${i+1}</span><span>${escHTML(stage.label)}
      <small class="${ready(id) ? 'ready' : ''}">${ready(id) ? '✓ Disponible' : 'Pendiente'}</small></span></button>`;
  }).join('') + `<button class="link-action" id="to-evaluation" ${!ready(steps[2]) || selected.length!==1 ? 'disabled' : ''}>Evaluar la copia →</button>`;
  $r('to-evaluation').onclick = () => openEvaluation(book.id, prepKind);
  document.querySelectorAll('.pipeline-stage-tab').forEach(btn => btn.onclick = () => chooseStage(btn.dataset.stage));
  const stage = getActiveStage();
  const index = stage.id === 'counterfactuals' ? 1 : steps.indexOf(stage.id);
  const automatic = prepKind === 'factual' && index === 1;
  const prerequisite = index > 0 && !ready(steps[index - 1]);
  const applying = index === 2;
  const message = [
    prepKind === 'factual' ? 'Una lista de personajes, lugares y relaciones que podrás consultar en Datos.' : 'Resúmenes acumulados para recordar los sucesos de los capítulos anteriores.',
    stage.id === 'counterfactuals' ? 'Una copia con cambios automáticos y el registro de los cambios aplicados.' : 'Una lista de propuestas para revisar. Todavía no se modifica ningún capítulo.',
    'Una copia con los cambios elegidos y un registro para comprobar qué errores detecta el modelo.',
  ][index];
  $r('pipeline-stage-params').innerHTML = `
    <small class="rubric">Paso ${index+1} de 3</small>
    <h3>${escHTML(stage.label)}</h3><p>${escHTML(stage.description)}</p>
    <div class="outcome"><strong>Qué obtendrás</strong><p>${message}</p></div>
    ${automatic ? `<label class="inline-choice"><input type="checkbox" id="auto-apply" ${stage.id === 'counterfactuals' ? 'checked' : ''}> Aplicar las propuestas sin revisarlas</label>` : ''}
    ${prerequisite ? `<p class="notice">Falta el paso anterior. <button id="go-back" class="link-action">Ir al paso ${index}</button></p>` : ''}
    ${applying ? '<div id="proposals" aria-live="polite"></div>' : ''}
    ${stage.params.length ? `<details class="advanced"><summary>${applying ? 'Usar mi propio archivo de cambios' : 'Opciones avanzadas'}</summary>
       <div class="form-grid">${stage.params.map(renderField).join('')}</div></details>` : ''}`;
  if (automatic) $r('auto-apply').onchange = e => chooseStage(e.target.checked ? 'counterfactuals' : steps[1]);
  if (prerequisite) $r('go-back').onclick = () => chooseStage(steps[index-1]);
  $r('pipeline-grid-header').innerHTML = `<button class="btn-run" id="pipeline-run-selected">Revisar y continuar →</button>`;
  const run = $r('pipeline-run-selected');
  run.disabled = !selected.length || !!pipelineJobId || (applying && selected.length !== 1);
  run.onclick = () => runPipeline([...pipelineSelectedBooks]);
  if (applying) {
    if (selected.length === 1) showProposals(book.id, stage.params[0].id);
    else $r('proposals').textContent = 'Elige una sola novela para revisar sus cambios.';
  }
  $r('pipeline-books-grid').innerHTML = list.map(b => `
    <label class="inline-choice"><input type="checkbox" data-book="${escAttr(b.id)}" ${pipelineSelectedBooks.has(b.id) ? 'checked' : ''}> ${escHTML(bookLabel(b.id))}</label>`).join('');
}

async function showProposals(id, field) {
  const box = $r('proposals');
  const input = $r(field);
  const run = $r('pipeline-run-selected');
  box.textContent = 'Buscando propuestas…';
  run.disabled = true;
  function update() {
    const n = box.querySelectorAll('input:checked').length;
    run.disabled = !!pipelineJobId || (!n && !input.value.trim());
    run.textContent = input.value.trim() ? 'Revisar archivo →' : `Revisar selección (${n}) →`;
    box.hidden = !!input.value.trim();
  }
  input.oninput = update;
  box.onchange = update;
  try {
    const response = await fetch('/api/books/' + id + '/counterfactuals');
    const rows = (await response.json()).filter(row => row.evaluation_type === prepKind && row.patch && row.cf_id);
    box.innerHTML = rows.length ? `<div class="proposals">${rows.map(row => `
      <label><input type="checkbox" value="${escAttr(row.cf_id)}"><span>
      <b>Capítulo ${escHTML(row.chapter)}</b><s>${escHTML(row.patch.original_text)}</s>
      <ins>${escHTML(row.patch.modified_text)}</ins></span></label>`).join('')}</div>` : 'No hay propuestas. Genera cambios en el paso 2 o usa tu archivo revisado.';
  } catch {
    box.textContent = 'No se pudieron cargar las propuestas. Vuelve a abrir este paso.';
  }
  update();
}

async function renderPipelineBooks() {
  books = await getBooks();
  renderPipeline();
}

async function getBooks() {

  const res = await fetch(`${API_BASE}/api/books`);
  window.visualizerBooks = await res.json();
  return window.visualizerBooks;
}

function getActiveStage() {
  return runnerSchema.pipeline_stages.find(s => s.id === activePipelineStage) || runnerSchema.pipeline_stages[0];
}

function bookLabel(id) {
  return window.visualizerBookLabels?.[id] || id;
}

function buildPipelineParams(libros) {
  const params = { pipeline: activePipelineStage, libros };
  (getActiveStage().params || []).forEach(p => {
    const el = $r(p.id);
    if (!el) return;
    if (p.type === 'boolean') params[p.id] = el.checked;
    else if (p.type === 'number') params[p.id] = el.value === '' ? null : Number(el.value);
    else if (el.value.trim()) params[p.id] = el.value.trim();
  });
  if (activePipelineStage.startsWith('aplicar_') && !$r(getActiveStage().params[0].id).value.trim()) {
    params.seleccion = [...document.querySelectorAll('#proposals input:checked')].map(el => el.value);
  }
  return params;
}

async function runPipeline(libros) {
  if (!libros.length || pipelineJobId) return;
  const params = buildPipelineParams(libros);
  if (!await review('/api/run/pipeline', params, getActiveStage().label, libros.map(bookLabel).join(', '))) return;
  runningStage = activePipelineStage;
  runningBooks = libros;
  $r('pipeline-activity').hidden = false;
  $r('pipeline-activity').scrollIntoView({block:'nearest'});
  $r('pipeline-next').hidden = true;
  $r('pipeline-btn-stop').hidden = false;
  $r('pipeline-terminal-section').open = false;
  $r('pipeline-terminal-section').style.display = 'block';
  $r('pipeline-terminal-body').innerHTML = '';
  $r('pipeline-job-status').textContent = 'Preparando…';
  try {
    const res = await fetch(`${API_BASE}/api/run/pipeline`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
    const data = await res.json();
    if (!res.ok || data.error) {
      appendPipelineLine(`[ERROR] ${data.error || 'Error inesperado'}`, 'err');
      $r('pipeline-job-status').textContent = 'No se pudo iniciar. Consulta los detalles técnicos.';
      $r('pipeline-btn-stop').hidden = true;
      return;
    }
    pipelineJobId = data.job_id;
    $r('pipeline-run-selected').disabled = true;
    pipelineNextLine = 0;
    appendPipelineLine(data.cmd.join(' '), 'meta');
    $r('pipeline-job-status').textContent = 'Trabajando…';
    pipelinePollTimer = setInterval(pollPipelineJob, 800);
  } catch (e) {
    appendPipelineLine(`[ERROR] ${e}`, 'err');
    $r('pipeline-job-status').textContent = 'No se pudo iniciar. Consulta los detalles técnicos.';
    $r('pipeline-btn-stop').hidden = true;
  }
}

function explainJobError(body) {
  const output = $r(body).textContent;
  if (/APIConnectionError|Connection refused|Connection error|ConnectError/i.test(output))
    return 'No hay conexión con el modelo. Comprueba la dirección en «Modelo» y que el servidor esté encendido.';
  if (/AuthenticationError|Unauthorized|invalid_api_key/i.test(output))
    return 'El proveedor rechazó la clave. Revísala en «Modelo».';
  if (/RateLimitError|insufficient_quota/i.test(output))
    return 'El proveedor ha limitado las consultas. Comprueba tu cuota antes de repetir la prueba.';
  if (/context_length_exceeded|maximum context length/i.test(output))
    return 'El texto supera el límite del modelo. Prueba a buscar pasajes relevantes o usar resúmenes.';
  return 'No se pudo completar. Consulta los detalles técnicos.';
}

async function pollPipelineJob() {
  if (!pipelineJobId) return;
  const res = await fetch(`${API_BASE}/api/jobs/${pipelineJobId}?from=${pipelineNextLine}`);
  const data = await res.json();
  (data.lines || []).forEach(line => appendPipelineLine(line, classifyLine(line)));
  pipelineNextLine = data.total_lines || pipelineNextLine;
  const body = $r('pipeline-terminal-body');
  body.scrollTop = body.scrollHeight;
  if (['done', 'error', 'cancelled'].includes(data.status)) {
    clearInterval(pipelinePollTimer);
    pipelinePollTimer = null;
    pipelineJobId = null;
    $r('pipeline-btn-stop').hidden = true;
    const label = runnerSchema.pipeline_stages.find(s => s.id === runningStage).label;
    $r('pipeline-job-status').textContent = data.status === 'done' ? label + ' · Proceso terminado.' :
      data.status === 'cancelled' ? 'Proceso detenido. Puede haber resultados parciales.' : explainJobError('pipeline-terminal-body');
    $r('pipeline-run-selected').disabled = false;
    await renderPipelineBooks();
    if (data.status === 'done') {
      books = window.visualizerBooks;
      renderBookList();
      renderWelcomeStats();
      if (currentBook) await selectBook(currentBook);
      const kind = routes.argumental.includes(runningStage) ? 'argumental' : 'factual';
      const steps = routes[kind];
      const next = runningStage === 'counterfactuals' ? null : steps[steps.indexOf(runningStage)+1];
      const button = $r('pipeline-next');
      button.hidden = runningBooks.length !== 1;
      const result = books.find(b => b.id === runningBooks[0]);
      if (runningBooks.length === 1 && result.stages[runningStage] !== 'done') {
        $r('pipeline-job-status').textContent = 'El proceso terminó sin generar datos. Comprueba el modelo y los detalles técnicos.';
        button.hidden = true;
      }
      button.textContent = next ? 'Continuar al siguiente paso →' : 'Evaluar la copia →';
      button.onclick = () => {
        if (!next) return openEvaluation(runningBooks[0], kind);
        $r('multi-panel').hidden = true;
        pipelineSelectedBooks = new Set(runningBooks);
        prepKind = kind;
        chooseStage(next);
        $r('pipeline-activity').hidden = true;
      };
    }
  }
}

function appendPipelineLine(text, cls = '') {
  const el = document.createElement('div');
  el.className = `tline ${cls}`;
  el.textContent = text;
  $r('pipeline-terminal-body').appendChild(el);
}

function buildScoreParams() {
  return {
    evaluacion: $r('sc-evaluacion').value.trim() || null,
    reemplazos: $r('sc-reemplazos').value.trim() || null,
    detalles: $r('sc-detalles').value.trim() || null,
    json_output: $r('sc-json').checked,
  };
}
async function onRun() {
  if (activeJobId) return;  // guard

  const endpoint = activeTool === 'evaluar' ? '/api/run/evaluar' : '/api/run/score';
  const params = activeTool === 'evaluar' ? buildEvaluarParams() : buildScoreParams();
  if (activeTool === 'score' && !params.evaluacion) {
    flashStatus('⚠ Selecciona un archivo de evaluación.', 'error');
    $r('sc-evaluacion').focus();
    return;
  }

  const title = activeTool === 'score' ? 'Medir los aciertos' : 'Buscar contradicciones';
  const id = $r('ei-libro').value;
  if (activeTool === 'evaluar' && (!$r('ei-desde').value || !$r('ei-desde').reportValidity() || !$r('ei-hasta').reportValidity())) {
    flashStatus('Comprueba los números de capítulo.', 'error');
    return;
  }
  if (!await review(endpoint, params, title, bookLabel(id))) return;
  let outputFiles;
  $r('read-result').hidden = true;
  $r('run-details').hidden = false;
  $r('run-details').open = false;
  $r('read-result').onclick = async () => {
    await selectBook(id);
    switchView('datos');
    readerEvaluationFiles = outputFiles;
    readerChapter = params.desde;
    readerEvaluationType = params.tipo === 'argumental' ? 'argumental' : 'factual';
    renderReaderShell();
    activateTab('lectura');
  };
  clearTerminal();
  $r('score-results').style.display = 'none';
  $r('terminal-wrapper').style.display = 'block';
  setRunning(true);
  flashStatus('⏳ Preparando…', 'running');

  try {
    const res = await fetch(`${API_BASE}${endpoint}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    });
    const data = await res.json();

    if (!res.ok || data.error) {
      appendLine(`[ERROR] ${data.error || 'Error inesperado'}`, 'err');
      setRunning(false);
      flashStatus('✕ No se pudo iniciar. Abre los detalles técnicos.', 'error');
      return;
    }

    delete params.api_key;
    outputFiles = data.outputs;
    activeJobId = data.job_id;
    if (activeTool === 'evaluar' && params.tipo !== 'argumental') {
      $r('sc-evaluacion').value = params.salida_factual || data.factual_output || $r('sc-evaluacion').value;
      const book = window.visualizerBooks.find(b => b.id === id);
      if (book) book.paths['sc-evaluacion'] = $r('sc-evaluacion').value;
      $r('sc-reemplazos').value = params.traza_reemplazos || '';
    }
    nextLine = 0;
    showCmdPreview(data.cmd);
    flashStatus('▶ Analizando…', 'running');
    pollTimer = setInterval(pollJob, 800);

  } catch (e) {
    appendLine(`[ERROR] ${e}`, 'err');
    setRunning(false);
    flashStatus('✕ No se pudo conectar al servidor local.', 'error');
  }
}

function onStop() {
  stopJob(activeJobId);
}

async function stopJob(id) {
  if (!id) return;
  await fetch(`${API_BASE}/api/jobs/${id}/stop`, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}',
  });
}

async function pollJob() {
  if (!activeJobId) return;
  try {
    const res = await fetch(`${API_BASE}/api/jobs/${activeJobId}?from=${nextLine}`);
    const data = await res.json();

    if (data.lines && data.lines.length > 0) {
      data.lines.forEach(line => appendLine(line, classifyLine(line)));
      nextLine = data.total_lines;
      const body = $r('terminal-body');
      body.scrollTop = body.scrollHeight;
    }

    if (['done', 'error', 'cancelled'].includes(data.status)) {
      clearInterval(pollTimer);
      pollTimer = null;
      const ok = data.status === 'done';
      if (data.status === 'cancelled') flashStatus('Proceso detenido', 'warn');
      else flashStatus(ok ? '✓ Análisis terminado' : explainJobError('terminal-body'), ok ? 'success' : 'error');
      setRunning(false);
      activeJobId = null;
      if (ok && activeTool === 'score') tryRenderScoreResults();
      if (ok && activeTool === 'evaluar' && data.detections !== undefined) {
        flashStatus('Análisis terminado · ' + data.detections + (data.detections === 1 ? ' aviso' : ' avisos'), 'success');
      }
      $r('read-result').hidden = !ok || activeTool === 'score';
    }
  } catch (e) {
    console.warn('Poll error:', e);
  }
}
function tryRenderScoreResults() {
  const termLines = $r('terminal-body').querySelectorAll('.tline');
  let jsonText = '';
  for (const el of termLines) {
    const txt = el.textContent.trim();
    if (txt.startsWith('{') || txt.startsWith('[')) {
      jsonText += txt;
    }
  }
  if (!jsonText) return;
  try {
    const parsed = JSON.parse(jsonText);
    renderScoreTable(parsed);
  } catch (_) {
  }
}

function renderScoreTable(data) {
  const passes = data.passes;
  if (!passes || typeof passes !== 'object') return;

  const rows = Object.entries(passes).map(([name, b]) => `
    <tr>
      <td class="sr-pass">${escHTML(modeLabel(name))}</td>
      <td>${b.records}</td>
      <td>${b.gold}</td>
      <td>${b.detections}</td>
      <td class="sr-tp">${b.tp}</td>
      <td class="sr-fp">${b.fp}</td>
      <td class="sr-fn">${b.fn}</td>
      <td class="sr-metric">${pct(b.precision)}</td>
      <td class="sr-metric">${pct(b.recall)}</td>
      <td class="sr-f1 ${f1Class(b.f1)}">${pct(b.f1)}</td>
      <td class="sr-err">${b.errors}</td>
    </tr>
  `).join('');

  $r('score-results-body').innerHTML = `
    <p class="explain">La precisión indica qué porcentaje de los avisos acertó. La cobertura indica qué porcentaje de los cambios se encontró. F1 combina ambas medidas.</p>
    <div class="sr-table-wrap">
      <table class="sr-table">
        <thead>
          <tr>
            <th>Método</th><th>Lecturas</th><th>Cambios</th><th>Avisos</th>
            <th>Aciertos</th><th>Falsas alarmas</th><th>Sin detectar</th>
            <th>Precisión</th><th>Cobertura</th><th>F1</th><th>Fallos técnicos</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
  $r('score-results').style.display = 'block';
}

function pct(v) { return typeof v === 'number' ? (100*v).toLocaleString('es-ES', {maximumFractionDigits:1}) + ' %' : '—'; }
function f1Class(v) {
  if (typeof v !== 'number') return '';
  if (v >= 0.7) return 'f1-high';
  if (v >= 0.4) return 'f1-mid';
  return 'f1-low';
}
function appendLine(text, cls = '') {
  const el = document.createElement('div');
  el.className = `tline ${cls}`;
  el.textContent = text;
  $r('terminal-body').appendChild(el);
}

function classifyLine(line) {
  const l = line.toLowerCase();
  if (l.includes('error') || l.includes('traceback') || l.includes('exception')) return 'err';
  if (l.includes('warning') || l.includes('warn')) return 'warn';
  if (l.includes('ok') || l.includes('✓') || l.includes('completado') || l.includes('done')) return 'ok';
  if (l.startsWith('[evaluacion') || l.startsWith('[score') || l.startsWith('[server')) return 'meta';
  if (l.startsWith('{') || l.startsWith('[{')) return 'json';
  return '';
}

function clearTerminal() {
  $r('terminal-body').innerHTML = '';
  $r('terminal-wrapper').style.display = 'none';
}

function showCmdPreview(cmd) {
  if (!cmd || !cmd.length) return;
  $r('cmd-preview-code').textContent = cmd.join(' ');
  $r('cmd-preview').style.display = 'block';
}

function hideCmdPreview() {
  $r('cmd-preview').style.display = 'none';
}
function setRunning(running) {
  const runBtn = $r('btn-run');
  const stopBtn = $r('btn-stop');
  const label = $r('btn-run-label');
  runBtn.disabled = running;
  document.querySelectorAll('[data-tool]').forEach(button => button.disabled = running);
  stopBtn.disabled = !running;
  label.textContent = running ? 'En curso…' : 'Revisar ejecución';
  runBtn.classList.toggle('running', running);
}

function flashStatus(msg, type = '') {
  const el = $r('runner-status');
  el.textContent = msg;
  el.className = `runner-status ${type}`;
}
function escHTML(s) {
  return String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
function escAttr(s) {
  return escHTML(s).replace(/"/g, '&quot;');
}

async function postJSON(path, params) {
  const response = await fetch(path, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(params),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'No se pudo completar la operación.');
  return result;
}

document.querySelectorAll('.setup [data-close]').forEach(button => {
  button.onclick = () => button.closest('dialog').close('cancel');
});

const importForm = $r('import-form');
let pendingBook;
function resetImport() {
  pendingBook = null;
  $r('import-submit').textContent = 'Revisar capítulos';
  $r('import-message').textContent = '';
}
$r('add-novel').onclick = () => {
  importForm.reset();
  resetImport();
  $r('import-dialog').showModal();
};
$r('novel-file').onchange = e => {
  const file = e.target.files[0];
  $r('novel-id').value = (file?.name || '').replace(/\.txt$/i, '').toLowerCase()
    .normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 100);
  resetImport();
};
$r('novel-id').oninput = resetImport;
importForm.onsubmit = async e => {
  e.preventDefault();
  const button = $r('import-submit');
  const message = $r('import-message');
  const file = $r('novel-file').files[0];
  const libro = $r('novel-id').value;
  button.disabled = true;
  message.className = '';
  try {
    if (!pendingBook) {
      if (!/\.txt$/i.test(file.name)) throw new Error('Selecciona un fichero .txt.');
      if (file.size > 30 * 1024 * 1024) throw new Error('El archivo supera los 30 MB.');
      const text = new TextDecoder('utf-8', {fatal: true}).decode(await file.arrayBuffer());
      const plan = await postJSON('/api/import', {libro, text, preview: true});
      if (libro !== $r('novel-id').value || file !== $r('novel-file').files[0]) return;
      pendingBook = {libro, text};
      message.textContent = [
        plan.count === 1 ? 'Se detectó un solo capítulo. Para separar varios usa encabezados como CAPÍTULO 1 o CHAPTER I.' : plan.count + ' capítulos detectados.',
        'Se crearán estos archivos locales', ...plan.paths,
      ].join('\n');
      button.textContent = 'Importar novela';
      return;
    }
    await postJSON('/api/import', {...pendingBook, preview: false});
    pendingBook = null;
    $r('import-dialog').close();
    books = await getBooks();
    renderBookList();
    renderWelcomeStats();
    await selectBook(libro);
    prepKind = 'factual';
    $r('multi-panel').hidden = true;
    activePipelineStage = 'hechos';
    pipelineSelectedBooks = new Set([libro]);
    await renderPipeline();
    switchView('pipeline');
  } catch (error) {
    message.className = 'error';
    message.textContent = error.message;
  } finally {
    button.disabled = false;
  }
};

function modelSettings() {
  return {
    base_url: $r('ei-base-url').value.trim(), api_key: $r('ei-api-key').value.trim(),
    modelo: $r('ei-modelo').value.trim(),
  };
}

$r('ei-base-url').oninput = () => {
  $r('ei-api-key').value = '';
  $r('ei-modelo').value = '';
  $r('models').replaceChildren();
  $r('model-message').textContent = '';
};
$r('load-models').onclick = async function () {
  const msg = $r('model-message');
  const settings = modelSettings();
  this.disabled = true;
  msg.className = '';
  msg.textContent = 'Consultando el servidor…';
  try {
    const models = await postJSON('/api/models', settings);
    if (settings.base_url !== modelSettings().base_url) return;
    $r('models').replaceChildren(...models.map(id => new Option(id, id)));
    msg.textContent = models.length ? models.length + ' modelos disponibles. Selecciona uno en el campo Modelo.' : 'No se encontraron modelos. Introduce el ID manualmente.';
    if (models.length === 1) $r('ei-modelo').value = models[0];
    $r('ei-modelo').focus();
  } catch (error) {
    msg.className = 'error';
    msg.textContent = error.message;
  } finally {
    this.disabled = false;
  }
};

$r('model-settings').onclick = () => review(null, {}, 'Modelo y conexión', 'Configuración de la sesión');
$r('review-form').onsubmit = e => {
  e.preventDefault();
  $r('review-dialog').close('confirm');
};

async function review(endpoint, params, title, context) {
  const dialog = $r('review-dialog');
  if (dialog.open) return false;
  const previous = modelSettings();
  let dismissed = false;
  const button = $r('confirm-run');
  const logs = $r('keep-logs');
  const output = $r('output-list');
  const note = $r('output-note');
  $r('review-title').textContent = title;
  $r('output-paths').open = false;
  $r('review-description').textContent = params.pipeline ? getActiveStage().description :
    params.libro ? $r('run-guide').textContent : params.evaluacion ? $r('score-source').textContent : '';
  $r('review-context').textContent = context;
  $r('model-message').textContent = '';
  $r('model-warning').hidden = !endpoint;
  $r('outputs').hidden = !endpoint;
  $r('provider').hidden = !!endpoint;
  $r('provider').disabled = !!endpoint;
  $r('log-choice').hidden = true;
  output.replaceChildren();
  $r('output-summary').textContent = '';
  $r('output-paths').hidden = true;
  note.className = '';
  note.textContent = 'Comprobando archivos…';
  button.disabled = !!endpoint;
  button.textContent = endpoint ? 'Ejecutar' : 'Guardar en esta sesión';
  dialog.returnValue = '';
  dialog.showModal();
  const closed = new Promise(resolve => dialog.addEventListener('close', () => {
    dismissed = true;
    resolve();
  }, {once:true}));
  let useModel = !endpoint;
  if (endpoint) {
    try {
      const plan = await postJSON(endpoint, {...params, preview:true});
      if (dismissed) return false;
      useModel = plan.models.length > 0;
      $r('provider').hidden = !useModel;
      $r('provider').disabled = !useModel;
      $r('ei-base-url').required = useModel;
      $r('ei-modelo').placeholder = plan.models.join(' / ');
      $r('model-message').textContent = 'Si dejas el modelo vacío, se usará ' + plan.models.join(' / ') + '.';
      $r('log-choice').hidden = !plan.files.some(f => f.log);
      logs.onchange = () => {
        output.replaceChildren();
        for (const file of plan.files) {
          if (file.log && !logs.checked) continue;
          const item = document.createElement('li');
          const label = document.createElement('b');
          const replace = file.exists && !file.path.endsWith('*.json');
          item.classList.toggle('replace', replace);
          label.textContent = replace ? 'Sustituir' : 'Crear';
          item.append(label, document.createTextNode(file.path));
          output.append(item);
        }
        $r('output-paths').hidden = !output.children.length;
        const replace = output.querySelector('.replace');
        $r('output-summary').textContent = !output.children.length ? 'Solo se mostrarán resultados en pantalla.' :
          replace ? 'Se sustituirán archivos de trabajo existentes. Comprueba la lista antes de continuar.' : 'Se crearán nuevos archivos de trabajo.';
        $r('output-summary').className = replace ? 'error' : '';
        note.textContent = output.children.length ? 'Tu novela original se conserva.' : '';
        if (params.guardar_bd_hechos || params.guardar_bd_raptor) note.append(' ', document.createTextNode('También se escribirá en MongoDB.'));
      };
      logs.onchange();
      button.disabled = false;
    } catch (error) {
      if (dismissed) return false;
      note.className = 'error';
      note.textContent = error.message;
    }
  } else {
    $r('ei-base-url').required = true;
    $r('ei-modelo').placeholder = 'ID del modelo o valor por defecto';
  }
  await closed;
  if (dialog.returnValue !== 'confirm') {
    $r('models').replaceChildren();
    $r('ei-base-url').value = previous.base_url;
    $r('ei-api-key').value = previous.api_key;
    $r('ei-modelo').value = previous.modelo;
    return false;
  }
  if (useModel) Object.assign(params, modelSettings());
  params.logs = !$r('log-choice').hidden && logs.checked;
  return true;
}
