/* ============================================================
   MIRANIKA AI HUB — «Графит и Янтарь» · вся логика интерфейса
   Работает внутри боковой панели Floorp (http://127.0.0.1:7847).
   Локальное хранилище — офлайн-кэш; сервер лаунчера — источник
   правды для заметок, чеклиста и уведомлений от ядра Мираники.
   ============================================================ */
"use strict";

/* ---------------- Данные: 9 категорий, 33 инструмента ---------------- */

const CATEGORIES = [
  {
    id: "watch",
    name: "Основная вахта",
    hint: "архитектура, код, разборы",
    tools: [
      {
        name: "DeepSeek",
        role: "Основной советник, пока есть квота",
        desc: "Архитектура, код, ревью, логика, дампы. Дневная квота со сбросом по таймеру — трать экономно, на главное.",
        url: "https://chat.deepseek.com",
        badge: "дневная квота"
      },
      {
        name: "Google AI Studio",
        role: "Вторая смена, когда DeepSeek «спит»",
        desc: "Разбор PDF, аудио, логов и больших текстов. Большие лимиты, в Safety settings можно ослабить фильтры.",
        url: "https://aistudio.google.com",
        badge: "большие лимиты"
      }
    ]
  },
  {
    id: "heavy",
    name: "Тяжёлые задачи",
    hint: "большой контекст и книги",
    tools: [
      {
        name: "Kimi",
        role: "«Тяжёлый скальпель»",
        desc: "Целые книги, PDF и репозитории за раз, Deep Research, черновики документов. Лимит быстро тает — не для ежедневного кодинга.",
        url: "https://kimi.moonshot.cn",
        badge: "глубокий контекст"
      },
      {
        name: "NotebookLM",
        role: "Конспекты и аудио-подкасты",
        desc: "Собирает конспекты и озвучку из твоих PDF: трактаты, логи, манифесты. Бесплатно.",
        url: "https://notebooklm.google.com",
        badge: "конспекты"
      }
    ]
  },
  {
    id: "facts",
    name: "Поиск фактов",
    hint: "свежие данные и источники",
    tools: [
      {
        name: "Perplexity",
        role: "Карманный референт",
        desc: "Поиск со ссылками на источники: даты, формулы, новости, статьи NASA. Базовый поиск почти безлимитный, Pro-поиски ограничены.",
        url: "https://perplexity.ai",
        badge: "источники"
      },
      {
        name: "Phind",
        role: "Технический поисковик",
        desc: "Поиск под код, Linux, скрипты и диагностику железа.",
        url: "https://phind.com",
        badge: "код"
      },
      {
        name: "Duck.ai",
        role: "Анонимные быстрые вопросы",
        desc: "Быстрые вопросы без логина и лишних следов.",
        url: "https://duck.ai",
        badge: "без логина"
      }
    ]
  },
  {
    id: "arena",
    name: "Сравнение моделей",
    hint: "халявные флагманы",
    tools: [
      {
        name: "LMSYS",
        role: "Chatbot Arena",
        desc: "Сравнить ответы Claude, GPT, Gemini и Grok в слепой дуэли — без регистрации.",
        url: "https://lmarena.ai",
        badge: "arena"
      },
      {
        name: "ChatPlayground",
        role: "Веерный запуск",
        desc: "Один запрос улетает сразу в несколько моделей — сравнивай ответы бок о бок.",
        url: "https://chatplayground.ai",
        badge: "мульти-модель"
      },
      {
        name: "Poe",
        role: "Ежедневные бесплатные поинты",
        desc: "Каждый день поинты на десятки моделей: от GPT до экзотики.",
        url: "https://poe.com",
        badge: "поинты/день"
      },
      {
        name: "OpenRouter",
        role: "Шлюз к моделям",
        desc: "Чат с моделями с пометкой :free — от Llama до свежих релизов.",
        url: "https://openrouter.ai",
        badge: ":free"
      },
      {
        name: "HuggingChat",
        role: "Открытые модели",
        desc: "Бесплатный чат с Llama, Qwen, Mistral и другими открытыми весами.",
        url: "https://huggingface.co/chat",
        badge: "open models"
      }
    ]
  },
  {
    id: "fast",
    name: "Быстрый инференс",
    hint: "скорость выше звука",
    tools: [
      {
        name: "GroqCloud",
        role: "Мгновенные ответы",
        desc: "Llama, DeepSeek-R1, Qwen и Whisper на сверхбыстром железе.",
        url: "https://console.groq.com",
        badge: "мгновенный"
      },
      {
        name: "Cerebras",
        role: "Турбо-генерация",
        desc: "До 2000 токенов в секунду: тесты скорости и длинные генерации без ожидания.",
        url: "https://inference.cerebras.ai",
        badge: "2000 ток/с"
      }
    ]
  },
  {
    id: "ru",
    name: "Русский тыл",
    hint: "работает без VPN",
    tools: [
      {
        name: "GigaChat",
        role: "Русский чат от Сбера",
        desc: "Тексты, код и картинки на русском; нужен Сбер ID. API для физлиц с бесплатными токенами на год.",
        url: "https://giga.chat",
        badge: "без VPN"
      }
    ]
  },
  {
    id: "local",
    name: "Локально",
    hint: "офлайн, без лимитов",
    tools: [
      {
        name: "Ollama",
        role: "Локальный речевой центр Мираники",
        desc: "Модели прямо на машине. Начни с команды: ollama pull qwen2.5:3b",
        url: "https://ollama.com",
        badge: "офлайн"
      },
      {
        name: "LM Studio",
        role: "GUI для локальных LLM",
        desc: "Удобный интерфейс к локальным моделям плюс локальный API-сервер для своих скриптов.",
        url: "https://lmstudio.ai",
        badge: "офлайн GUI"
      },
      {
        name: "Pinokio",
        role: "Генераторы в один клик",
        desc: "Ставит локальные генераторы: Flux, Wan, Hunyuan и другие. Wan2GP идёт на RTX 3050 с 6GB+ VRAM.",
        url: "https://pinokio.computer",
        badge: "1-click"
      },
      {
        name: "Upscayl",
        role: "Локальный апскейл",
        desc: "Бесплатное увеличение картинок и кадров силами твоей видеокарты.",
        url: "https://upscayl.org",
        badge: "апскейл"
      }
    ]
  },
  {
    id: "music",
    name: "Музыка / голос",
    hint: "синестезия Мираники",
    tools: [
      {
        name: "ASTRA_FOURIER",
        role: "Наш движок сонификации",
        desc: "Сонификация данных NASA в WAV и ABC-ноты. Родной проект Мираники.",
        url: "https://github.com/ximik777-coder/ASTRA_FOURIER",
        badge: "наш проект"
      },
      {
        name: "Suno",
        role: "Песни и вокал",
        desc: "Бесплатные 50 кредитов в день на генерацию полноценных песен с вокалом.",
        url: "https://suno.com",
        badge: "50 кредитов/день"
      },
      {
        name: "Udio",
        role: "Альтернатива Suno",
        desc: "Ремиксы, стемы и аккуратная работа с фрагментами трека.",
        url: "https://udio.com",
        badge: "ремиксы"
      },
      {
        name: "Riffusion",
        role: "Быстрая музыка",
        desc: "Быстрая бесплатная генерация музыки и вокала.",
        url: "https://riffusion.com",
        badge: "быстрая"
      },
      {
        name: "ElevenLabs",
        role: "Озвучка и голос",
        desc: "Озвучка и клонирование голоса; 10 000 символов в месяц бесплатно.",
        url: "https://elevenlabs.io",
        badge: "10k симв/мес"
      },
      {
        name: "Fish Audio",
        role: "Клон голоса",
        desc: "Клонирование голоса по 10–15 секундам записи.",
        url: "https://fish.audio",
        badge: "клон голоса"
      },
      {
        name: "audio.cpp",
        role: "Локальный C++ движок",
        desc: "ACE-Step 1.5 в GGUF на CUDA — музыка генерируется прямо на твоей видеокарте.",
        url: "https://github.com/0xShug0/audio.cpp",
        badge: "CUDA"
      }
    ]
  },
  {
    id: "visual",
    name: "Визуал / 3D",
    hint: "арт и геометрия",
    tools: [
      {
        name: "ImageFX",
        role: "Google Labs",
        desc: "Экспериментальная генерация изображений от Google.",
        url: "https://labs.google/fx",
        badge: "Google Labs"
      },
      {
        name: "Civitai",
        role: "Арт-сообщество",
        desc: "Модели, LoRA и примеры промтов для генерации изображений.",
        url: "https://civitai.com",
        badge: "арт"
      },
      {
        name: "Tensor.art",
        role: "Онлайн-генерация арта",
        desc: "Изображения с бесплатными ежедневными кредитами.",
        url: "https://tensor.art",
        badge: "арт"
      },
      {
        name: "Ideogram",
        role: "Текст на картинках",
        desc: "Лучше всех рисует надписи и вывески прямо внутри изображения.",
        url: "https://ideogram.ai",
        badge: "текст"
      },
      {
        name: "Recraft",
        role: "Вектор и SVG",
        desc: "Векторная графика и SVG-иконки, сгенерированные по описанию.",
        url: "https://recraft.ai",
        badge: "SVG"
      },
      {
        name: "Meshy",
        role: "3D из фото и текста",
        desc: "Быстрые 3D-модели из фотографии или промта.",
        url: "https://meshy.ai",
        badge: "3D"
      },
      {
        name: "Tripo3D",
        role: "3D из фото",
        desc: "Превращает снимки в готовые 3D-меши.",
        url: "https://tripo3d.ai",
        badge: "3D"
      }
    ]
  }
];

const ARCHIVES = [
  { label: "suno_local_v2.zip",  url: "https://github.com/ximik777-coder/suno_local_v2/archive/refs/heads/main.zip" },
  { label: "ASTRA_FOURIER.zip",  url: "https://github.com/ximik777-coder/ASTRA_FOURIER/archive/refs/heads/main.zip" }
];

/* ---------------- Хранилище (localStorage + запасной in-memory) ----------------
   Служит офлайн-кэшем: если сервер лаунчера недоступен, вахта всё равно
   работает, а состояние синхронизируется при первом же коннекте. */

const LS_DONE   = "miranika_done_v1";
const LS_NOTES  = "miranika_notes_v1";
const LS_LASTN  = "miranika_lastnotif_v1";

const store = (function () {
  try {
    const k = "__mk_test__";
    window.localStorage.setItem(k, "1");
    window.localStorage.removeItem(k);
    return window.localStorage;
  } catch (e) {
    const mem = {};
    return {
      getItem: function (k) { return k in mem ? mem[k] : null; },
      setItem: function (k, v) { mem[k] = String(v); },
      removeItem: function (k) { delete mem[k]; }
    };
  }
})();

/* ---------------- Состояние ---------------- */

const ALL_TOOLS = CATEGORIES.flatMap(function (c) {
  return c.tools.map(function (t) { return Object.assign({}, t, { cat: c }); });
});
const TOTAL = ALL_TOOLS.length;

let state = { cat: "all", q: "" };
let done = loadDone();
let wasFull = doneCount() >= TOTAL;

let serverOnline = false;
let serverRev = -1;
let notesDirty = false;      // пользователь правит заметки прямо сейчас
let notesPushTimer = null;

function loadDone() {
  try { return JSON.parse(store.getItem(LS_DONE) || "{}") || {}; }
  catch (e) { return {}; }
}
function saveDone() { store.setItem(LS_DONE, JSON.stringify(done)); }
function doneCount() { return Object.keys(done).length; }

const $ = function (sel) { return document.querySelector(sel); };

/* ---------------- Мост к серверу лаунчера (127.0.0.1:7847) ---------------- */

async function apiGet(path) {
  const r = await fetch(path, { cache: "no-store" });
  if (!r.ok) throw new Error("HTTP " + r.status);
  return await r.json();
}

async function apiPost(path, body) {
  const r = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {})
  });
  if (!r.ok) throw new Error("HTTP " + r.status);
  return await r.json();
}

/* ---------------- Браузер / буфер обмена ---------------- */

function safeHost(url) {
  try { return new URL(url).host; } catch (e) { return url; }
}

/* «Открыть» из боковой панели → вкладка в ОСНОВНОМ окне Floorp
   (сервер лаунчера вызывает floorp.exe --new-tab). Фолбэк — window.open. */
async function openUrl(url) {
  try {
    const r = await apiPost("/api/miranika/action", { action: "open", url: url });
    if (r && r.ok) return true;
  } catch (e) { /* сервер недоступен — фолбэк */ }
  window.open(url, "_blank");
  return false;
}

async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (e) { /* пробуем следующий способ */ }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.cssText = "position:fixed;left:-9999px;top:0;";
    document.body.appendChild(ta);
    ta.focus(); ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    if (ok) return true;
  } catch (e) { /* пробуем следующий способ */ }
  try {
    const r = await apiPost("/api/clipboard", { text: text });
    if (r && r.ok) return true;
  } catch (e) { /* тишина */ }
  return false;
}

let toastTimer = null;
function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(function () { el.classList.add("hidden"); }, 2200);
}

/* ---------------- Рендер ---------------- */

function renderCats() {
  const items = [{ id: "all", name: "Все инструменты", count: TOTAL }]
    .concat(CATEGORIES.map(function (c) { return { id: c.id, name: c.name, count: c.tools.length }; }));
  const nav = $("#cats");
  nav.innerHTML = items.map(function (i) {
    return '<button class="cat' + (state.cat === i.id ? " active" : "") + '" data-cat="' + i.id + '">' +
      '<span class="cat-name">' + i.name + '</span>' +
      '<span class="count">' + i.count + '</span></button>';
  }).join("");
  nav.querySelectorAll(".cat").forEach(function (b) {
    b.addEventListener("click", function () {
      state.cat = b.dataset.cat;
      renderCats();
      renderCards();
    });
  });
}

function matches(t) {
  if (state.cat !== "all" && t.cat.id !== state.cat) return false;
  if (!state.q) return true;
  const hay = (t.name + " " + t.role + " " + t.desc + " " + t.cat.name).toLowerCase();
  return hay.indexOf(state.q.toLowerCase()) !== -1;
}

function cardHtml(t) {
  const isDone = !!done[t.url];
  return '<article class="card' + (isDone ? " is-done" : "") + '" data-url="' + t.url + '">' +
    '<div class="card-top"><span class="card-cat">' + t.cat.name + '</span>' +
    '<span class="badge">' + t.badge + '</span></div>' +
    '<h3 class="card-name">' + t.name + '</h3>' +
    '<div class="card-role">' + t.role + '</div>' +
    '<p class="card-desc">' + t.desc + '</p>' +
    '<div class="card-foot">' +
      '<label class="check"><input type="checkbox"' + (isDone ? " checked" : "") + '>' +
        '<span class="box"></span><span class="check-text">Готово</span></label>' +
      '<button class="open-btn" data-url="' + t.url + '">Открыть</button>' +
    '</div>' +
    '<div class="card-host">' + safeHost(t.url) + '</div>' +
  '</article>';
}

function renderCards() {
  const list = ALL_TOOLS.filter(matches);
  const wrap = $("#cards");
  if (!list.length) {
    wrap.innerHTML = '<div class="empty">Ничего не найдено. Попробуй другой запрос или категорию.</div>';
  } else {
    wrap.innerHTML = list.map(cardHtml).join("");
  }
  const cat = CATEGORIES.find(function (c) { return c.id === state.cat; });
  $("#sectionTitle").textContent = cat ? cat.name + " — " + cat.hint : "Все инструменты";
  $("#sectionCount").textContent = String(list.length);
}

function updateProgress() {
  const n = doneCount();
  const pct = Math.round((n / TOTAL) * 100);
  $("#progressFill").style.width = pct + "%";
  $("#progressPct").textContent = pct + "%";
  $("#watchSub").textContent = "Готово " + n + " из " + TOTAL +
    (serverOnline ? "" : " · сервер спит, офлайн-режим");

  const full = n >= TOTAL;
  const img = document.getElementById("kennyImg");
  if (img) {
    const target = full ? "assets/kenny_jump.png" : "assets/kenny_helmet.png";
    const cur = img.getAttribute("src") || "";
    if (cur !== target) img.setAttribute("src", target);
  }
  $("#watchTitle").textContent = full ? "Полёт продолжается!" : "Вахта активна";
  $("#watch").classList.toggle("full", full);
  $("#flyBanner").classList.toggle("hidden", !full);
  if (full && !wasFull) toast("Полёт продолжается!");
  wasFull = full;
}

/* ---------------- Синхронизация с сервером ---------------- */

function setConn(ok) {
  if (serverOnline === ok) return;
  serverOnline = ok;
  const conn = $("#conn");
  if (conn) {
    conn.textContent = ok ? "мостик: online" : "мостик: offline";
    conn.classList.toggle("off", !ok);
  }
  updateProgress();
}

function applyChecklistMap(map) {
  const changed = JSON.stringify(done) !== JSON.stringify(map || {});
  done = Object.assign({}, map || {});
  saveDone();
  if (changed) {
    document.querySelectorAll("#cards .card").forEach(function (card) {
      const url = card.getAttribute("data-url");
      const isDone = !!done[url];
      const cb = card.querySelector("input[type=checkbox]");
      card.classList.toggle("is-done", isDone);
      if (cb && cb.checked !== isDone) cb.checked = isDone;
    });
    updateProgress();
  }
}

function renderFeed(list) {
  const feed = $("#feed");
  const items = (list || []).slice(-4).reverse();
  if (!items.length) { feed.classList.add("hidden"); feed.innerHTML = ""; return; }
  feed.classList.remove("hidden");
  feed.innerHTML = items.map(function (n) {
    return '<div class="feed-item">' +
      '<span class="feed-time">' + (n.time || "") + '</span>' +
      '<span class="feed-kind' + (n.kind === "warn" ? " warn" : "") + '">Φ</span>' +
      '<span class="feed-text"></span></div>';
  }).join("");
  // текст вставляем через textContent, чтобы не экранировать вручную
  const rows = feed.querySelectorAll(".feed-item");
  items.forEach(function (n, i) {
    const span = rows[i].querySelector(".feed-text");
    if (span) span.textContent = n.text || "";
  });
}

function processNotifications(list) {
  const seen = Number(store.getItem(LS_LASTN) || 0);
  const fresh = (list || []).filter(function (n) { return Number(n.id) > seen; });
  renderFeed(list);
  if (fresh.length) {
    const last = fresh[fresh.length - 1];
    toast("Мираника: " + (last.text || "").slice(0, 120));
    const maxId = Math.max.apply(null, (list || []).map(function (n) { return Number(n.id) || 0; }));
    if (maxId > seen) store.setItem(LS_LASTN, String(maxId));
  }
}

async function pullState() {
  try {
    const s = await apiGet("/api/state");
    setConn(true);
    if (!s || typeof s !== "object") return;
    serverRev = s.rev || 0;
    if (!notesDirty) {
      const notesEl = $("#notes");
      if (notesEl && document.activeElement !== notesEl && (s.notes || "") !== notesEl.value) {
        notesEl.value = s.notes || "";
        store.setItem(LS_NOTES, notesEl.value);
      }
    }
    if (!notesDirty) applyChecklistMap(s.checklist || {});
    processNotifications(s.notifications || []);
  } catch (e) {
    setConn(false);
  }
}

function pushNotesSoon() {
  clearTimeout(notesPushTimer);
  notesPushTimer = setTimeout(async function () {
    const text = $("#notes").value;
    try {
      await apiPost("/api/notes", { text: text });
      notesDirty = false;
    } catch (e) {
      notesDirty = true; // офлайн — попробуем позже
    }
  }, 700);
}

async function pushCheck(url, isDone) {
  try {
    await apiPost("/api/checklist", { url: url, done: !!isDone });
  } catch (e) { /* офлайн-кэш уже сохранён в localStorage */ }
}

/* ---------------- Промт передачи вахты ---------------- */

function handoverText() {
  const doneList = ALL_TOOLS.filter(function (t) { return !!done[t.url]; })
    .map(function (t) { return "- " + t.name + " (" + t.url + ")"; });
  const notes = ($("#notes").value || "").trim();
  const lines = [
    "=== MIRANIKA — ПЕРЕДАЧА ВАХТЫ ===",
    "",
    "1. Сохранить MIRANIKA_STATE.txt (что сделано / что дальше / решения).",
    "2. Передать контекст + ссылки на репо следующему ИИ.",
    "3. Все ответы и код вычитывать руками.",
    "",
    "Вахта пройдена: " + doneCount() + "/" + TOTAL + ".",
    doneList.length ? "Отработано:\n" + doneList.join("\n") : "Отработано: пока ничего.",
    "",
    "Архивы:",
    "- suno_local_v2: " + ARCHIVES[0].url,
    "- ASTRA_FOURIER: " + ARCHIVES[1].url
  ];
  if (notes) lines.push("", "Заметки вахты:", notes);
  lines.push("", "Правила: квоты основного советника тратить экономно; тяжёлое — в Kimi; факты — в Perplexity; локально — Ollama / Pinokio.");
  lines.push("", "Мостик: MIRANIKA_Browser · Хаб: http://127.0.0.1:7847");
  return lines.join("\n");
}

/* ---------------- События ---------------- */

function bindEvents() {
  const search = $("#search");
  search.addEventListener("input", function (e) {
    state.q = e.target.value.trim();
    renderCards();
  });
  search.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { e.target.value = ""; state.q = ""; renderCards(); }
  });

  document.addEventListener("keydown", function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") {
      e.preventDefault();
      search.focus();
    }
  });

  $("#cards").addEventListener("change", function (e) {
    const cb = e.target.closest("input[type=checkbox]");
    if (!cb) return;
    const card = cb.closest(".card");
    const url = card.getAttribute("data-url");
    if (cb.checked) done[url] = true; else delete done[url];
    card.classList.toggle("is-done", cb.checked);
    saveDone();
    updateProgress();
    pushCheck(url, cb.checked);
  });

  $("#cards").addEventListener("click", function (e) {
    const btn = e.target.closest(".open-btn");
    if (!btn) return;
    openUrl(btn.getAttribute("data-url")).then(function (viaFloorp) {
      toast(viaFloorp ? "Открываю вкладкой в Floorp…" : "Открываю в системном браузере…");
    });
  });

  document.querySelectorAll(".side-btn[data-url]").forEach(function (b) {
    b.addEventListener("click", function () {
      openUrl(b.dataset.url).then(function (viaFloorp) {
        toast(viaFloorp ? "Скачиваю архив во вкладке Floorp…" : "Открываю в системном браузере…");
      });
    });
  });

  $("#handoverBtn").addEventListener("click", async function () {
    const ok = await copyText(handoverText());
    toast(ok ? "Промт вахты скопирован в буфер" : "Не удалось скопировать — скопируй текст вручную");
  });

  const notes = $("#notes");
  notes.value = store.getItem(LS_NOTES) || "";
  notes.addEventListener("input", function () {
    store.setItem(LS_NOTES, notes.value);
    notesDirty = true;
    pushNotesSoon();
  });
}

/* ---------------- Инициализация ---------------- */

function init() {
  renderCats();
  renderCards();
  bindEvents();
  updateProgress();
  pullState();
  setInterval(pullState, 3000);
}

document.addEventListener("DOMContentLoaded", init);
