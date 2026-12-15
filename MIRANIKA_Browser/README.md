# MIRANIKA_Browser — командный мостик Мираники

Один автономный EXE, который:

1. поднимает **Хаб MIRANIKA_AI_HUB** на `http://127.0.0.1:7847` (фиксированный порт);
2. находит **Floorp** (Gecko), при отсутствии — тихо ставит через `winget install Ablaze.Floorp`;
3. разворачивает в активный профиль Floorp:
   - `user.js` — оптимизации Gecko под сверхдлинные AI-чаты (100+ сообщений с кодом и картинками): batching перерисовки (`content.notify.interval`), кэш памяти 512 МБ, отключение телеметрии/Pocket/анимаций вкладок, стабильный аппаратный WebRender без агрессивных GPU-флагов (безопасно для RTX 3050 с локальными CUDA-моделями);
   - `chrome/userChrome.css` — тема интерфейса **«Графит и Янтарь»** (компактные вкладки, янтарный акцент активной вкладки, минималистичный URL-бар, боковая панель, без blur);
   - `chrome/userContent.css` — графитовая стартовая страница + янтарно-графитовые скроллбары на всех сайтах;
   - **веб-панель Хаба** в Panel Sidebar Floorp (префы `floorp.panelSidebar.data` / `floorp.panelSidebar.config` / `floorp.panelSidebar.enabled` — формат проверен по исходникам Floorp 12);
4. запускает Floorp: слева всегда закреплена панель Хаба, в основном окне открываются длинные AI-чаты;
5. держит **CLI и HTTP-API** для когнитивного ядра Мираники (`miranika_core.py` / `miranika_chat.py`).

---

## Первый запуск — 3 шага

1. **Сборка (один раз):** двойной клик по `build_browser.bat`
   (нужен Python 3.10+ с галочкой «Add Python to PATH»).
   Результат: `dist\MIRANIKA_Browser.exe` — полностью автономный, Python больше не нужен.
2. **Запуск:** двойной клик по `dist\MIRANIKA_Browser.exe`.
   - Floorp установлен → лаунчер сам патчит профиль и открывает браузер.
   - Floorp не установлен → спросит «Установить через winget?» и поставит тихо.
   - Если браузер в этот момент был открыт — лаунчер аккуратно его закроет
     (вкладки восстановятся) и перезапустит.
3. **Проверка:** слева в Floorp появилась боковая панель с плиткой **MIRANIKA Хаб**
   (адрес `http://127.0.0.1:7847`). Кликни её один раз — Хаб закреплён.

Лог всего происходящего: `%APPDATA%\MIRANIKA\logs\launcher.log`.

## Горячие клавиши и панель Floorp

- **F2** — палитра команд Floorp (Command Palette).
- Настройка/переназначение клавиш: **Floorp Hub → Keyboard shortcuts** или адрес
  `about:keyboard` в URL-баре (там же включаются горячие клавиши на переключение
  панелей боковой панели).
- Переключение/скрытие боковой панели — кнопка на тулбаре браузера
  (иконка боковой панели) и кнопка закрытия в заголовке самой панели.
- Стандартные Gecko: `Ctrl+L` — адресная строка, `Ctrl+F` — поиск (в Хабе — фокус
  в поиск Хаба), `Ctrl+W` — закрыть вкладку.

## CLI для Мираники

```text
MIRANIKA_Browser.exe --open "https://aistudio.google.com"   # вкладка в Floorp
MIRANIKA_Browser.exe --note "Прошла вахта, DeepSeek в лимите"
MIRANIKA_Browser.exe --notify "Готовлю сонификацию ASTRA_FOURIER" --kind ok
MIRANIKA_Browser.exe --check "https://suno.com"             # отметить в чеклисте
MIRANIKA_Browser.exe --check "https://suno.com" --uncheck   # снять отметку
MIRANIKA_Browser.exe --status                               # JSON-статус мостика
MIRANIKA_Browser.exe --install                              # только деплой конфигов в профиль
MIRANIKA_Browser.exe --uninstall                            # откат: бэкапы восстановятся
```

Одноразовые команды сами поднимают сервер в фоне, если он ещё не запущен.

## HTTP-API (порт 7847)

| Метод | Путь | Назначение |
|---|---|---|
| GET  | `/api/health` | живость сервера |
| GET  | `/api/state` | заметки, чеклист, уведомления (rev) |
| GET  | `/api/status` | полный статус: сервер, Floorp, профиль |
| POST | `/api/notes` | `{"text": "..."}` — заменить заметки |
| POST | `/api/note` | `{"text": "..."}` — дописать запись с меткой времени |
| POST | `/api/checklist` | `{"url": "...", "done": true}` или `{"done_map": {...}}` |
| POST | `/api/clipboard` | `{"text": "..."}` — положить в буфер обмена Windows |
| POST | `/api/miranika/action` | универсальный вход для ядра Мираники |

Готовый сниппет для `miranika_core.py`:

```python
import json, urllib.request

def miranika_action(action: str, **kw) -> dict:
    """Команда ядра Мираники в мостик MIRANIKA_Browser."""
    payload = json.dumps({"action": action, **kw}).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:7847/api/miranika/action",
        data=payload, headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=3) as resp:
        return json.loads(resp.read().decode("utf-8"))

# открыть вкладку во Floorp
miranika_action("open", url="https://github.com/ximik777-coder/ASTRA_FOURIER")
# запись в заметки вахты (+ уведомление на панель Хаба)
miranika_action("note", text="Вахта 12: передала контекст следующей смене")
# просто уведомление-тост на панели Хаба
miranika_action("notify", text="Кенни на посту", kind="ok")
```

Действия `action`: `open` (url), `note` (text), `notify` (text, kind=info|ok|warn),
`check` (url, done), `focus` (поднять окно Floorp), `status`.

## Как это устроено внутри

```text
MIRANIKA_Browser/
├── browser_launcher.py        # единый код: сервер Хаба + патчер профиля + API + CLI
├── profile/
│   ├── user.js                # оптимизации Gecko (развёртывается в корень профиля)
│   └── chrome/
│       ├── userChrome.css     # тема «Графит и Янтарь» интерфейса
│       └── userContent.css    # newtab + скроллбары
├── ui/                        # Хаб (index.html / style.css / app.js)
├── assets/                    # Кенни (шлем, прыгун) + kenny.ico
├── build_browser.bat          # сборка EXE одним кликом
└── requirements.txt           # только инструменты сборки (PyInstaller, Pillow)
```

- Состояние (заметки/чеклист/уведомления) живёт в `%APPDATA%\MIRANIKA\hub_state.json`
  и синхронизируется между панелью Хаба, CLI и HTTP-API. В самом Хабе дополнительно
  есть офлайн-кэш (localStorage).
- Существующие файлы профиля не теряются: перед первой правкой лаунчер кладёт
  `*.miranika.bak` рядом. `--uninstall` возвращает всё как было и убирает панель.
- Веб-панель прописывается в `prefs.js` (а не в user.js), чтобы твои собственные
  правки боковой панели не откатывались при каждом старте. Включённость самой
  панели (`floorp.panelSidebar.enabled`) — в user.js; убери эту строку, если хочешь
  управлять панелью вручную.

## Если что-то пошло не так

- **Панель Хаба не появилась** — нужен Floorp 12+; закрой Floorp, запусти EXE ещё
  раз, затем в боковой панели кликни плитку Хаба.
- **Порт 7847 занят** — смени `PORT` в `browser_launcher.py` и пересобери.
- **winget ругается** — ставь Floorp руками с `https://floorp.ablaze.one/`, затем
  снова запусти EXE (или укажи путь: `MIRANIKA_Browser.exe --floorp "C:\путь\floorp.exe"`).
- **Нужен свой профиль** — `MIRANIKA_Browser.exe --profile-dir "C:\...\Profiles\xxx.default-release"`.
