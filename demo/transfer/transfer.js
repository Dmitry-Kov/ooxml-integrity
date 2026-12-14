// Recorded measurements only. Keep the public checker and all DOCX files out of page startup.
const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
let ru = params.get('lang') === 'ru';
const t = (en, russian) => ru ? russian : en;
const cases = {
  range: ['Range', 'Слова', 'Selected words', 'Выделены слова'],
  point: ['Point', 'Точка', 'Adjacent boundaries', 'Границы рядом'],
  reference: ['Ref only', 'Ссылка', 'Reference only', 'Только ссылка'],
  span: ['2 paras', '2 абз.', 'Across paragraphs', 'Через два абзаца'],
};
const inputs = Object.keys(cases);
const tools = [
  ['Pandoc', '3.14', [
    ['pandoc-direct', 'DOCX → DOCX', 'DOCX → DOCX'],
    ['pandoc-markdown', 'Via Markdown', 'Через Markdown'],
  ]],
  ['python-docx', '1.2.0', [
    ['python-save', 'Open and save', 'Пересохранение'],
    ['python-run', 'Edit one run', 'Правка фрагмента'],
    ['python-paragraph', 'Rewrite paragraph', 'Замена абзаца'],
  ]],
  ['docx-editor', '0.9.0', [
    ['editor-save', 'Open and save', 'Пересохранение'],
    ['editor-replace', 'Replace one word', 'Замена слова'],
    ['editor-rewrite', 'Rewrite paragraph', 'Замена абзаца'],
  ]],
  ['docxcompose', '2.2.0', [
    ['compose-master', 'Plan first', 'План в начале'],
    ['compose-append', 'Plan last', 'План в конце'],
  ]],
];
const routes = tools.flatMap(([tool, version, operations]) =>
  operations.map(([id, en, russian]) => ({tool, version, id, en, russian})));
const results = {
  kept: ['Both kept', 'Оба на месте', 'M4 10l4 4 8-9'],
  missing: ['One missing', 'Один пропал', 'M5 5l10 10M15 5L5 15'],
  collapsed: ['Selection lost', 'Нет выделения', 'M3 5l5 5-5 5m14-10-5 5 5 5'],
  recovery: ['Recovery prompt', 'Запрос восстановления', 'M10 3L2 17h16L10 3zm0 5v3m0 3v.1'],
};
const key = (input, id) => input + '/' + id + '.docx';
let route = routes.find(r => r.id === params.get('run')) || routes[1];
let input = inputs.includes(params.get('case')) ? params.get('case') : 'reference';
let report, reader;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function icon(status) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 20 20');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(svg.namespaceURI, 'path');
  path.setAttribute('d', results[status][2]);
  svg.append(path);
  return svg;
}
function label(value) {
  return t(value[0], value[1]);
}
function routeName(row) {
  return t(row.en, row.russian);
}
function selectionName(row, col) {
  return [row.tool, routeName(row), label(cases[col]), label(results[report.results[key(col, row.id)].word])].join(' · ');
}
function translate() {
  document.documentElement.lang = ru ? 'ru' : 'en';
  document.querySelectorAll('[data-ru]').forEach(node => {
    node.dataset.en ??= node.textContent;
    node.textContent = t(node.dataset.en, node.dataset.ru);
  });
  document.title = document.querySelector('h1').textContent + ' · ooxml-integrity';
  $('en').setAttribute('aria-pressed', String(!ru));
  $('ru').setAttribute('aria-pressed', String(ru));
}
function drawTable() {
  $('legend').replaceChildren();
  for (const [status, definition] of Object.entries(results)) {
    const count = Object.values(report.results).filter(entry => entry.word === status).length;
    const item = element('li', undefined, status);
    const description = status === 'recovery' ? t('Recovery prompts', 'Запросы восстановления') : label(definition);
    item.append(icon(status), element('b', count), document.createTextNode(description));
    $('legend').append(item);
  }
  $('head').replaceChildren($('operation'));
  for (const name of inputs) {
    const heading = element('th', label(cases[name]));
    heading.scope = 'col';
    heading.title = t(cases[name][2], cases[name][3]);
    $('head').append(heading);
  }
  const recorded = Object.values(report.results);
  const blocked = mode => recorded.filter(row => row[mode].exit === 1).length;
  $('totals').textContent = t(
    'At the default error threshold, the checker blocked ' + blocked('check') + ' of ' + recorded.length +
    ' outputs on their own and ' + blocked('against') + ' with the source. Both additional blocks were missing comments in the reference-only example.',
    'При стандартном пороге без исходника проверку не прошли ' + blocked('check') + ' из ' + recorded.length +
    ' файлов, с исходником — ' + blocked('against') + '. В двух дополнительных случаях пропал точечный комментарий, заданный одной ссылкой.');
  $('rows').replaceChildren();
  routes.forEach((row, i) => {
    const tr = element('tr');
    if (routes[i - 1]?.tool !== row.tool) tr.className = 'group';
    const heading = element('th');
    heading.scope = 'row';
    if (tr.className) {
      const tool = element('div', row.tool, 'name');
      tool.append(element('small', row.version));
      heading.append(tool);
    }
    heading.append(element('span', routeName(row)));
    tr.append(heading);
    inputs.forEach((col, j) => {
      const status = report.results[key(col, row.id)].word;
      const button = element('button', undefined, status);
      button.dataset.run = row.id;
      button.dataset.case = col;
      button.setAttribute('aria-label', selectionName(row, col));
      button.setAttribute('aria-controls', 'detail');
      button.title = selectionName(row, col);
      button.append(icon(status));
      button.onclick = () => {
        route = row;
        input = col;
        renderDetail();
        if (matchMedia('(max-width: 920px)').matches) {
          $('detail').focus({preventScroll:true});
          $('detail').scrollIntoView({block:'start'});
        }
      };
      button.onkeydown = event => {
        const move = {ArrowLeft:[0,-1], ArrowRight:[0,1], ArrowUp:[-1,0], ArrowDown:[1,0]}[event.key];
        if (!move) return;
        event.preventDefault();
        const dest = $('rows').rows[i + move[0]]?.cells[j + move[1] + 1]?.querySelector('button');
        if (dest) {
          route = routes[i + move[0]];
          input = inputs[j + move[1]];
          renderDetail();
          dest.focus();
        }
      };
      const cell = element('td');
      cell.append(button);
      tr.append(cell);
    });
    $('rows').append(tr);
  });
}

function action() {
  const id = route.id;
  if (id.endsWith('-save')) return t('Open the plan and save a new copy.', 'Открыть план и сохранить копию.');
  if (id === 'pandoc-direct') return t('Convert directly with --track-changes=all.', 'Прямая конвертация с --track-changes=all.');
  if (id === 'pandoc-markdown') return t('Read with --track-changes=all, then convert Markdown back to DOCX.', 'Чтение с --track-changes=all и обратная конвертация из Markdown в DOCX.');
  if (id === 'compose-master') return t('Append a plain cover to the reviewed plan.', 'Добавить обложку без заметок в конец плана.');
  if (id === 'compose-append') return t('Append the reviewed plan to a plain cover.', 'Добавить план с заметками после обложки.');
  const api = {'python-run':'Run.text', 'python-paragraph':'Paragraph.text', 'editor-replace':'replace()', 'editor-rewrite':'rewrite_paragraph()'}[id];
  return t('Change “Book” to “Reserve” via ', 'Заменить «Book» на «Reserve» через ') + api + '.';
}

function excerpt(box, sample) {
  box.replaceChildren();
  if (sample.opened !== 'normal') {
    box.hidden = true;
    return;
  }
  box.hidden = false;
  const note = sample.comments.find(c => c.author === 'Reviewer B');
  const verb = box.id === 'after' && ['python-run','python-paragraph','editor-replace','editor-rewrite'].includes(route.id)
    ? 'Reserve' : 'Book';
  const line = verb + ' Room 12 for the team.' + (input === 'span' ? '\nCheck capacity today.' : '');
  if (!note) { box.textContent = line; return; }
  // Word offsets can include hidden revision text. Use the recorded visible prefix.
  const start = note.before.length - note.before.lastIndexOf(verb + ' ');
  const marker = note.selection ? element('mark', note.selection) : element('span', '', 'pin');
  box.append(line.slice(0, start), marker, line.slice(start + note.selection.length));
}

function explain(status) {
  if (status === 'recovery') {
    return t('Word asked to recover this file. Recovery was declined. Neither comment was inspected in Word.',
      'Word предложил восстановить файл. Восстановление отклонили. Просмотреть заметки в Word не удалось.');
  }
  if (status === 'missing') {
    return t('Only the note on “Friday” appeared in Word.', 'В Word осталась только заметка на слове Friday.');
  }
  if (status === 'collapsed') {
    return t('Both messages remained. The second became a point after “Check capacity”.',
      'Обе заметки остались. Вместо второго выделения Word показал точку после Check capacity.');
  }
  if (input === 'point' || input === 'reference') {
    return t('Word kept both messages and the point after “Room 12”.',
      'Обе заметки и точка после Room 12 сохранились.');
  }
  return t('Word kept both messages on the same words.', 'Обе заметки сохранились на тех же словах.');
}
function diagnostic(record) {
  if (record.word === 'recovery') {
    return t('CMT004 found references without definitions. FID000 means the comparison could not run.',
      'CMT004 указывает на ссылки без текстов заметок. FID000 означает, что сравнение выполнить не удалось.');
  }
  if (record.word === 'missing' && route.id.startsWith('pandoc-')) {
    return t('The output alone has style warnings. With the source, FID004 finds the missing message.',
      'В самом файле есть предупреждения о стилях. С исходником FID004 обнаруживает потерю заметки.');
  }
  if (record.word === 'missing') {
    return t('CMT005 found the second message in the file with no anchor in the text.',
      'CMT005 обнаружил в файле вторую заметку без привязки к тексту.');
  }
  if (record.word === 'collapsed') {
    return t('CMT002 found an end marker with no start after the paragraph edit.',
      'CMT002 обнаружил конец диапазона без начала после замены абзаца.');
  }
  if (record.check.findings.length) {
    return t('There are style warnings. The default threshold blocks errors only.',
      'Есть предупреждения о стилях. По умолчанию проверка останавливается только при ошибках.');
  }
  return t('Neither check found an error at the default threshold.', 'Обе проверки прошли при стандартном пороге ошибок.');
}
function renderDiagnostics(record, source, output) {
  $('version').textContent = 'ooxml-integrity ' + report.checker;
  $('why').textContent = diagnostic(record);
  $('commands-body').replaceChildren();
  for (const mode of ['check', 'against']) {
    const {exit, findings} = record[mode];
    const codes = findings.filter(f => f.startsWith('error:')).map(f => f.split(':')[1]);
    const summary = [...new Set(codes)].join(' · ');
    $(mode + '-codes').textContent = summary || (findings.some(f => f.startsWith('warn:'))
      ? t('Warnings', 'Предупреждения') : t('No errors', 'Без ошибок'));
    $(mode + '-exit').textContent = t('Exit ', 'Код ') + exit;
    $(mode + '-exit').className = exit ? 'stop' : 'pass';
    const command = 'python -m ooxml_integrity check ' + output + ' --no-config' +
      (mode === 'against' ? ' --against ' + source : '');
    $('commands-body').append(element('pre', command), element('code', findings.join(' · ') || t('No findings', 'Нет замечаний')));
  }
}
function renderDetail(changeUrl = true) {
  const name = key(input, route.id);
  const record = report.results[name];
  const status = record.word;
  for (const cell of $('rows').querySelectorAll('button')) {
    const selected = cell.dataset.case === input && cell.dataset.run === route.id;
    cell.tabIndex = selected ? 0 : -1;
    cell.setAttribute('aria-pressed', String(selected));
  }
  $('tool').textContent = route.tool + ' ' + route.version;
  $('route').textContent = routeName(route);
  $('action').textContent = action();
  $('kind').textContent = t(cases[input][2], cases[input][3]);
  $('status').className = status;
  $('status').replaceChildren(icon(status), label(results[status]));
  $('observation').textContent = explain(status);
  excerpt($('before'), reader.samples[key(input, 'source')]);
  excerpt($('after'), reader.samples[name]);
  for (const id of ['source', 'output']) {
    const file = id === 'source' ? key(input, 'source') : name;
    $(id).href = 'data/files/' + file;
    $(id).download = file.replace('/', '-');
  }
  renderDiagnostics(record, $('source').download, $('output').download);
  $('selection').textContent = selectionName(route, input) + '. ' + $('observation').textContent;
  if (changeUrl) {
    const url = new URL(location.href);
    url.searchParams.set('case', input);
    url.searchParams.set('run', route.id);
    if (ru) url.searchParams.set('lang', 'ru');
    else url.searchParams.delete('lang');
    url.hash = '';
    history.replaceState(null, '', url);
  }
}

async function load() {
  $('loading').hidden = false;
  $('failure').hidden = true;
  $('experiment').hidden = true;
  try {
    const data = await Promise.all(['results', 'word'].map(async name => {
      const response = await fetch('data/' + name + '.json');
      if (!response.ok) throw new Error(name);
      return response.json();
    }));
    const [resultsFile, wordFile] = data;
    if (Object.keys(resultsFile.results).length !== inputs.length * routes.length) throw new Error('matrix');
    for (const col of inputs) {
      if (!wordFile.samples[key(col, 'source')]) throw new Error(col);
      for (const row of routes) {
        const name = key(col, row.id);
        const entry = resultsFile.results[name];
        if (!wordFile.samples[name] || !Object.hasOwn(results, entry.word) ||
          ![entry.check, entry.against].every(item => Array.isArray(item.findings) && [0, 1].includes(item.exit))) {
          throw new Error(name);
        }
      }
    }
    report = resultsFile;
    reader = wordFile;
    drawTable();
    renderDetail(false);
    $('experiment').hidden = false;
  } catch {
    report = null;
    $('failure').hidden = false;
  } finally {
    $('loading').hidden = true;
  }
}
for (const lang of ['en', 'ru']) {
  $(lang).onclick = () => {
    ru = lang === 'ru';
    translate();
    if (report) {
      drawTable();
      renderDetail();
    }
  };
}
$('back').onclick = event => {
  event.preventDefault();
  $('rows').querySelector('[aria-pressed="true"]').focus();
  $('head').scrollIntoView({block:'start'});
};
$('retry').onclick = load;
translate();
load();
