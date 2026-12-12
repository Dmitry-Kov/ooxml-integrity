// The illustration and explanations describe the recorded cases. Only the
// worker determines the verdict, error codes, raw report and repaired bytes.
const $ = id => document.getElementById(id);
const before = "wordcraft/before-reply.docx";
const redline = "jubarte/thread-redline.docx";
const source = "source.docx";
const examples = {
  wordcraft: {
    question: ["Whose reply appears in Word?", "Чей ответ виден в Word?"],
    variants: ["before", "after", "child", "root"],
    context: [
      "A asked about the schedule. B replied. For C’s follow-ups, --introduced checks only new errors against the earlier file, where B was already hidden.",
      "A задал вопрос о расписании. B ответил. В вариантах с ответом C проверка с --introduced учитывает только новые ошибки. В исходном для них файле ответ B уже был скрыт."
    ],
  },
  ibisoffice: {
    question: ["Can a comment span two paragraphs?", "Может ли комментарий охватывать два абзаца?"],
    variants: ["split", "patched"],
    context: [
      "Both files split “final schedule” across paragraphs. The comment text is identical. Comparing each file with source.docx checks what happened to its anchor.",
      "В обоих файлах между «final» и «schedule» появился новый абзац. Текст комментария одинаковый. Сравнение с source.docx показывает, сохранилась ли привязка к тексту."
    ],
  },
  jubarte: {
    question: ["Reject “updated” and keep the discussion", "Отклонить «updated» и сохранить обсуждение"],
    variants: ["rejected", "kept", "unchanged"],
    context: [
      "The comparison starts with both insertions pending. --expect checks that the count drops by one. It cannot identify the author. The default rejection matched Word in this example.",
      "В исходном файле две вставки. Параметр --expect разрешает убрать одну из них и проверяет только количество. В этом примере Word отклонил правку так же, как Jubarte по умолчанию."
    ],
  },
};
const variants = {
  before: {
    label: ["Earlier build", "Ранняя версия"], file: before, errors: ["CMT005"],
    detail: ["B’s reply is still in the file. Word showed only A’s question because the reply lost its link to the text.",
             "Ответ B остался в файле, но потерял привязку к тексту. В Word виден только вопрос A."],
  },
  repaired: {
    file: "repaired.docx", source,
    detail: ["The checker attached B’s reply to A’s range in a new copy and checked it against the original plan. Both messages have anchors.",
             "Программа привязала ответ B к тому же тексту, что и вопрос A, и сверила копию с исходным планом. Теперь у обоих сообщений есть привязка."],
  },
  after: {
    label: ["PR build", "Версия из PR"], file: "wordcraft/after-reply.docx",
    detail: ["The PR build anchored B’s answer to “final schedule”. Word showed both messages, even after saving and reopening.",
             "В версии из PR ответ B привязан к «final schedule». В Word видны оба сообщения даже после сохранения и повторного открытия."],
  },
  child: {
    label: ["C replies to B", "C отвечает B"], file: "wordcraft/old-child.docx", source: before,
    mode: "introduced", errors: ["CMT005"],
    detail: ["C replied to the hidden message. C’s answer is also invisible. Only C’s error is new, so the checker sets B’s error aside.",
             "C ответил на скрытое сообщение B. Ответ C тоже не виден. Проверка учитывает только новую ошибку в ответе C."],
  },
  root: {
    label: ["C replies to A", "C отвечает A"], file: "wordcraft/old-root.docx", source: before, mode: "introduced",
    detail: ["Word showed A and C. B is still hidden. The checker sets B’s error aside because it was already present before C replied.",
             "В Word видны A и C. Ответ B по-прежнему скрыт. Проверка не учитывает эту ошибку, потому что она возникла до ответа C."],
  },
  split: {
    label: ["Original build", "Исходная версия"], file: "ibisoffice/split.docx", source,
    errors: ["CMT001", "CMT003", "CMT005", "FID001"], alternative: "patched",
    detail: ["Only the start of the range survived the split. The end and the comment reference disappeared. Word no longer showed the question.",
             "После разрыва абзаца осталось только начало диапазона. Конец и ссылка на комментарий пропали. В Word вопрос исчез."],
  },
  patched: {
    label: ["Local patch", "С патчем"], file: "ibisoffice/split-patched.docx", source,
    detail: ["The local patch kept the end of the range in the next paragraph. Word showed one question spanning both words.",
             "Локальный патч сохранил конец диапазона в следующем абзаце. В Word один вопрос относится к обоим словам."],
  },
  rejected: {
    label: ["Default", "По умолчанию"], file: "jubarte/thread-rejected.docx", source: redline,
    mode: "reject-one", errors: ["FID001", "FID004", "FID004"], alternative: "kept",
    detail: ["Rejecting “updated” also removed B’s comment and A’s reply. The file alone passes. Comparing it with the prior draft reveals both losses.",
             "Вместе с «updated» исчезли комментарий B и ответ A. Сам файл проходит проверку. Сравнение с предыдущей версией выявляет потерю обоих сообщений."],
  },
  kept: {
    label: ["Keep thread", "Сохранить ветку"], file: "jubarte/thread-kept.docx", source: redline, mode: "reject-one",
    detail: ["With --keep-nested-comment, Word showed the discussion just before “slides”. The insertion “short” is still pending.",
             "С параметром --keep-nested-comment обсуждение видно в Word перед словом «slides». Вставка «short» всё ещё ожидает решения."],
  },
  unchanged: {
    label: ["No edit", "Без изменений"], file: redline, source: redline, mode: "reject-one",
    errors: ["EXP001"], alternative: "kept",
    detail: ["Both insertions are still pending. The discussion survived, but the requested rejection never happened.",
             "Обе вставки всё ещё ожидают решения. Обсуждение сохранилось, но запрошенную правку никто не отклонил."],
  },
};

let ru = new URLSearchParams(location.search).get("lang") === "ru";
const t = ([english, russian]) => ru ? russian : english;
const tabs = [...document.querySelectorAll('[role="tab"]')];
const labels = [...document.querySelectorAll("[data-ru]")].map(node => [node, [node.textContent, node.dataset.ru]]);
let current, choice, result, failure, downloadUrl;
let worker, version, deadline, inFlight, pending, serial = 0;
const isRepair = () => choice === "repaired";
const pathFor = name => new URL("files/" + name, import.meta.url);

function addComment(author, message, missing = false) {
  const item = document.createElement("li");
  const avatar = document.createElement("b");
  avatar.textContent = author;
  const text = document.createElement("span");
  text.lang = "en";
  text.textContent = message;
  item.append(avatar, text);
  if (missing) {
    const flag = document.createElement("small");
    flag.textContent = current === "jubarte" ? t(["Removed", "Удалено"]) : t(["Hidden in Word", "Скрыто в Word"]);
    item.className = "missing";
    item.append(flag);
  }
  $("comments").append(item);
}

function drawSample() {
  const state = isRepair() && !result ? "before" : choice;
  const split = current === "ibisoffice";
  $("break").classList.toggle("paragraph", split);
  $("range").classList.toggle("detached", state === "split");
  $("position").classList.toggle("anchor", state === "kept");
  $("insertion").hidden = state !== "unchanged";
  $("comments").replaceChildren();
  addComment("A", "Does this include the room assignments?", state === "split");
  if (current === "wordcraft") {
    addComment("B", "Yes, room assignments are included.", ["before", "root", "child"].includes(state));
    if (["child", "root"].includes(state)) addComment("C", "Thank you. I will send the schedule.", state === "child");
  } else if (current === "jubarte") {
    addComment("B", "Use the latest version.", state === "rejected");
    addComment("A", "I will check the date.", state === "rejected");
  }
  const name = variants[state].file;
  $("sample").textContent = name.split("/").pop();
  $("sample").href = downloadUrl || pathFor(name);
  $("sample").download = $("sample").textContent;
}

function render() {
  const item = variants[choice];
  const panel = $("result");
  $("runtime").textContent = version ? "v" + version : "";
  $("codes").replaceChildren();
  $("report").hidden = !result;
  $("retry").hidden = !failure;
  $("repair").hidden = $("download").hidden = $("next").hidden = true;
  delete panel.dataset.exit;
  delete panel.dataset.file;
  panel.setAttribute("aria-busy", String(!result && !failure));
  if (failure) {
    $("verdict").textContent = t(["Check unavailable", "Проверка недоступна"]);
    $("explanation").textContent = failure;
    return;
  }
  if (!result) {
    $("verdict").textContent = !version ? t(["Starting Python…", "Запускаем Python…"])
      : isRepair() ? t(["Repairing and checking…", "Исправляем и проверяем…"]) : t(["Checking DOCX…", "Проверяем DOCX…"]);
    $("explanation").textContent = t(["The first run downloads Python and the checker. Documents stay in this tab.",
                                       "При первом запуске браузер загружает Python и программу проверки. Документы остаются в этой вкладке."]);
    return;
  }
  const file = result.json.files[0];
  const codes = file.findings.filter(f => f.severity === "error").map(f => f.code).sort();
  panel.dataset.file = file.path;
  panel.dataset.exit = result.exit_code;
  $("verdict").textContent = result.exit_code ? t(["Errors found", "Есть ошибки"])
    : choice === "root" ? t(["No new errors", "Новых ошибок нет"])
    : isRepair() ? t(["Reply restored", "Ответ восстановлен"]) : t(["Check passed", "Проверка пройдена"]);
  for (const code of new Set(codes)) {
    const badge = document.createElement("code");
    const count = codes.filter(c => c === code).length;
    badge.textContent = count > 1 ? code + " × " + count : code;
    $("codes").append(badge);
  }
  $("exit").textContent = "exit " + result.exit_code;
  $("human").textContent = result.human;
  $("json").textContent = JSON.stringify(result.json, null, 2);
  const matches = codes.join() === (item.errors || []).join() && result.exit_code === Number(codes.length > 0);
  $("explanation").textContent = matches ? t(item.detail) : t(["The result differs from the recorded run. See the report below.",
                                                               "Результат отличается от записанного примера. Подробности в отчёте ниже."]);
  $("repair").hidden = choice !== "before" || !matches;
  $("download").hidden = !downloadUrl;
  if (item.alternative || isRepair()) {
    $("next").hidden = false;
    $("next").textContent = isRepair() ? t(["Back to the original", "К исходному файлу"])
      : item.alternative === "patched" ? t(["Try the local patch", "Проверить версию с патчем"])
      : t(["Try keeping the thread", "Сохранить обсуждение"]);
  }
}

function renderLabels() {
  document.documentElement.lang = ru ? "ru" : "en";
  for (const [node, text] of labels) node.textContent = t(text);
  document.title = document.querySelector("h1").textContent + " · ooxml-integrity";
  $("ru").setAttribute("aria-pressed", ru);
  $("en").setAttribute("aria-pressed", !ru);
  const example = examples[current];
  $("question").textContent = t(example.question);
  $("context").textContent = t(example.context);
  for (const button of $("versions").children) {
    button.textContent = t(variants[button.dataset.variant].label);
    button.setAttribute("aria-pressed", button.dataset.variant === choice);
  }
  drawSample();
  render();
}

async function readFile(name, signal) {
  const response = await fetch(pathFor(name), {signal});
  if (!response.ok) throw new Error(name + " (HTTP " + response.status + ")");
  return {name: name.split("/").pop(), bytes: await response.arrayBuffer()};
}

function stop(reason) {
  clearTimeout(deadline);
  worker?.terminate();
  worker = version = inFlight = null;
  pending?.abort();
  pending = null;
  failure = reason;
  render();
}

function start() {
  try {
    worker = new Worker(new URL("../worker.js", import.meta.url), {type: "module"});
    worker.onmessage = ({data}) => {
      if (data.type === "fatal") return stop(data.error);
      if (data.type === "ready") {
        clearTimeout(deadline);
        version = data.version;
        render();
        run();
      } else if (inFlight && data.id === inFlight) {
        if (data.type === "checking") {
          deadline = setTimeout(() => stop(t(["Check timed out.", "Время проверки истекло."])), 60_000);
        } else if (data.type === "result" || data.type === "error") {
          clearTimeout(deadline);
          inFlight = null;
          // Only the latest selection may update the document or its report.
          if (data.id !== serial) return run();
          if (data.type === "error") {
            failure = data.error;
          } else {
            result = data.result;
            if (isRepair()) {
              const blob = new Blob([result.repaired], {type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document"});
              downloadUrl = URL.createObjectURL(blob);
              $("download").href = downloadUrl;
              drawSample();
            }
          }
          render();
          if (isRepair() && downloadUrl && document.activeElement === document.body) {
            $("download").focus({preventScroll: true});
          }
        }
      }
    };
    worker.onerror = e => stop(e.message || t(["Worker failed to start.", "Модуль проверки не запустился."]));
    deadline = setTimeout(() => stop(t(["Python startup timed out.", "Истекло время запуска Python."])), 120_000);
  } catch (error) {
    stop(error.message);
  }
}

async function run() {
  if (inFlight || !version) return;
  const id = serial;
  const item = variants[choice];
  const controller = new AbortController();
  pending = controller;
  const timer = setTimeout(() => controller.abort(), 20_000);
  try {
    const [file, source] = await Promise.all([
      readFile(isRepair() ? before : item.file, controller.signal),
      item.source && readFile(item.source, controller.signal),
    ]);
    if (id !== serial || pending !== controller) return;
    const action = isRepair() ? "repair-reply" : "review";
    worker.postMessage({id, action, mode: item.mode || "plain", file, source},
      source ? [file.bytes, source.bytes] : [file.bytes]);
    inFlight = id;
  } catch (error) {
    if (pending !== controller) return;
    controller.abort();
    failure = t(["Could not load this example. ", "Не удалось загрузить пример. "]) + error.message;
    render();
  } finally {
    clearTimeout(timer);
    if (pending === controller) pending = null;
  }
}

function select(name) {
  serial++;
  pending?.abort();
  pending = null;
  if (downloadUrl) URL.revokeObjectURL(downloadUrl);
  $("download").removeAttribute("href");
  downloadUrl = result = failure = null;
  choice = name;
  $("human").textContent = $("json").textContent = "";
  renderLabels();
  if (!worker) start();
  else run();
}

function openTab(tab) {
  current = tab.id;
  for (const button of tabs) {
    button.setAttribute("aria-selected", button === tab);
    button.tabIndex = button === tab ? 0 : -1;
  }
  $("example").setAttribute("aria-labelledby", current);
  const choices = examples[current].variants;
  $("versions").replaceChildren(...choices.map(name => {
    const button = document.createElement("button");
    button.dataset.variant = name;
    button.onclick = () => select(name);
    return button;
  }));
  select(choices[0]);
}

function updateUrl() {
  const url = new URL(location.href);
  if (ru) url.searchParams.set("lang", "ru");
  else url.searchParams.delete("lang");
  url.hash = current;
  history.replaceState(null, "", url);
}

tabs.forEach((tab, i) => {
  tab.onclick = () => { openTab(tab); updateUrl(); };
  tab.onkeydown = event => {
    const index = {ArrowLeft: (i + tabs.length - 1) % tabs.length, ArrowRight: (i + 1) % tabs.length,
      Home: 0, End: tabs.length - 1}[event.key];
    if (index !== undefined) {
      event.preventDefault();
      tabs[index].focus();
      tabs[index].click();
    }
  };
});
for (const lang of ["en", "ru"]) {
  $(lang).onclick = () => { ru = lang === "ru"; renderLabels(); updateUrl(); };
}
$("repair").onclick = () => select("repaired");
$("retry").onclick = () => select(choice);
$("next").onclick = () => select(variants[choice].alternative || "before");
const fromHash = () => openTab(tabs.find(tab => "#" + tab.id === location.hash) || tabs[0]);
window.addEventListener("hashchange", fromHash);
fromHash();
