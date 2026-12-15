// === MIRANIKA_Browser v1.0 === развёрнуто лаунчером; правки ниже можно менять руками
// ============================================================
//  MIRANIKA BROWSER — user.js
//  Оптимизации Gecko (Floorp 12+) под сверхдлинные AI-чаты.
//  Разворачивается автоматически лаунчером MIRANIKA_Browser.
//
//  Как это работает: Floorp читает user.js при каждом старте
//  и переносит значения в prefs.js. Правки руками: закрой
//  Floorp -> правь этот файл -> запусти Floorp.
// ============================================================

// --- Обязательный преф: разрешаем userChrome.css / userContent.css ---
user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);

// --- Floorp Panel Sidebar (боковая панель с веб-панелями) ---
// Всегда включена. Убери строку ниже, если хочешь управлять
// панелью вручную через настройки Floorp.
user_pref("floorp.panelSidebar.enabled", true);

// --- Телеметрия и фоновая отчётность: выключено ---
user_pref("toolkit.telemetry.enabled", false);
user_pref("toolkit.telemetry.unified", false);
user_pref("toolkit.telemetry.archive.enabled", false);
user_pref("toolkit.telemetry.bhrPing.enabled", false);
user_pref("datareporting.healthreport.uploadEnabled", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("browser.ping-centre.telemetry", false);
user_pref("browser.newtabpage.activity-stream.feeds.telemetry", false);
user_pref("browser.newtabpage.activity-stream.telemetry", false);
user_pref("app.shield.optoutstudies.enabled", false);
user_pref("app.normandy.enabled", false);
user_pref("app.normandy.api_url", "");
user_pref("breakpad.reportURL", "");
user_pref("browser.tabs.crashReporting.sendReport", false);
user_pref("browser.crashReports.unsubmittedCheck.autoSubmit2", false);

// --- Pocket и sponsored-контент: выключено ---
user_pref("extensions.pocket.enabled", false);
user_pref("browser.newtabpage.activity-stream.feeds.section.topstories", false);
user_pref("browser.newtabpage.activity-stream.showSponsored", false);
user_pref("browser.newtabpage.activity-stream.showSponsoredTopSites", false);

// --- Рендеринг огромных AI-чатов (100+ сообщений с кодом) ---
// Разбивка парсинга на порции: страница отрисовывается чаще,
// набор текста в гигантских чатах не «замирает».
user_pref("content.notify.interval", 100000);
user_pref("content.notify.ontimer", true);
user_pref("content.interrupt.parsing", true);
user_pref("content.max.tokenizing.time", 3000000);
user_pref("content.switch.threshold", 1000000);
user_pref("nglayout.initialpaint.delay", 0);
// Плавная прокрутка даёт лишние кадры на 10000+ строк DOM:
user_pref("general.smoothScroll", false);

// --- Кэш памяти: под гигантские DOM AI-чатов ---
user_pref("browser.cache.memory.enable", true);
user_pref("browser.cache.memory.capacity", 524288);       // 512 МБ
user_pref("browser.cache.memory.max_entry_size", 51200);  // до 50 МБ на запись

// --- Сессия: реже пишем sessionstore — меньше микро-фризов ---
user_pref("browser.sessionstore.interval", 300000);

// --- Сеть: больше параллельных соединений к AI-бэкендам ---
user_pref("network.http.max-connections", 1800);
user_pref("network.http.max-persistent-connections-per-server", 16);
user_pref("network.prefetch-next", false);
user_pref("network.http.speculative-parallel-limit", 0);

// --- Тяжеловесные анимации вкладок/интерфейса: выключено ---
user_pref("toolkit.cosmeticAnimations.enabled", false);
user_pref("browser.fullscreen.animateUp", 0);

// --- WebRender: стабильный GPU-композитинг (RTX 3050) ---
// Аппаратный WebRender оставляем включённым и НЕ форсируем
// агрессивные флаги (это дестабилизирует драйвер NVIDIA,
// когда рядом работают локальные CUDA-модели). Программный
// (software) fallback явно запрещаем — иначе будут тормоза.
user_pref("gfx.webrender.all", true);
user_pref("gfx.webrender.software", false);
user_pref("layers.gpu-process.enabled", true);
