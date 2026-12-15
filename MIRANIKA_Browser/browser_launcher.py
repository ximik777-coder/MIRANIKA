#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MIRANIKA_Browser — единый лаунчер «командного мостика» Мираники.

Один автономный процесс делает всё:

  1. Поднимает локальный сервер Хаба MIRANIKA_AI_HUB на
     http://127.0.0.1:7847 (фиксированный порт — стабильный origin,
     чеклист/заметки не теряются между запусками).
  2. Находит Floorp (Gecko); если не найден — тихо ставит через
     `winget install Ablaze.Floorp` или открывает страницу загрузки.
  3. Находит активный профиль Floorp и разворачивает туда:
       - user.js                    (оптимизации Gecko + enable стилей)
       - chrome/userChrome.css      (тема «Графит и Янтарь»)
       - chrome/userContent.css     (графитовый newtab + скроллбары)
       - веб-панель Хаба в Panel Sidebar Floorp 12 (prefs.js)
  4. Запускает Floorp.
  5. Держит CLI и локальный HTTP-API для когнитивного ядра Мираники:
       CLI:   MIRANIKA_Browser.exe --open "https://..." / --note "..." / --notify "..."
       HTTP:  POST http://127.0.0.1:7847/api/miranika/action
              {"action":"open|note|notify|check|focus|status", ...}

Запуск из исходников:   python browser_launcher.py
Сборка в EXE (Windows): двойной клик по build_browser.bat
                        -> dist\\MIRANIKA_Browser.exe
"""

from __future__ import annotations

import configparser
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# ------------------------------------------------------------------
# Константы
# ------------------------------------------------------------------

APP_NAME = "MIRANIKA_Browser"
APP_TITLE = "MIRANIKA AI HUB"
VERSION = "1.0"

HOST = "127.0.0.1"
PORT = 7847                      # фиксированный порт мостика
HUB_URL = f"http://{HOST}:{PORT}"

WINGET_ID = "Ablaze.Floorp"
FLOORP_DOWNLOAD = "https://floorp.ablaze.one/"
FLOORP_EXE_NAME = "floorp.exe"

PANEL_ID = "miranika-hub-webpanel"
PANEL_TITLE = "MIRANIKA Хаб"

# Floorp 12+ Panel Sidebar prefs (проверено по исходникам Floorp-Projects/Floorp)
PREF_PANEL_DATA = "floorp.panelSidebar.data"        # {"data":[{id,type,width,url,...}]}
PREF_PANEL_CONFIG = "floorp.panelSidebar.config"    # {globalWidth, displayed, ...}
PREF_PANEL_ENABLED = "floorp.panelSidebar.enabled"  # bool

MARKER = f"=== {APP_NAME} v{VERSION} ==="

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = 0x08000000

CTRL_EXIT = False

# ------------------------------------------------------------------
# Пути и журнал
# ------------------------------------------------------------------


def app_base_dir() -> Path:
    """Каталог с ресурсами (ui/, assets/, profile/).

    В сборке PyInstaller --onefile содержимое --add-data распаковывается
    в sys._MEIPASS; при запуске из исходников это каталог рядом с файлом.
    """
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass and Path(meipass, "ui").is_dir():
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def state_dir() -> Path:
    """Каталог состояния: %APPDATA%\\MIRANIKA (Windows) или ~/MIRANIKA."""
    base = os.environ.get("APPDATA") or str(Path.home())
    d = Path(base) / "MIRANIKA"
    d.mkdir(parents=True, exist_ok=True)
    return d


def log_file() -> Path:
    d = state_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d / "launcher.log"


def log(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    try:
        with open(log_file(), "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass
    try:
        if sys.stdout:
            print(line, flush=True)
    except Exception:
        pass  # --noconsole: stdout нет, всё пишется в журнал


# ------------------------------------------------------------------
# Windows-помощники
# ------------------------------------------------------------------


def win_msgbox(text: str, title: str = APP_NAME, yesno: bool = False):
    """Сообщение в GUI (работает даже у --noconsole EXE). None вне Windows."""
    if sys.platform != "win32":
        log(f"[msgbox] {text}")
        return None
    import ctypes

    style = 0x40  # MB_ICONINFORMATION
    if yesno:
        style |= 0x04  # MB_YESNO
    style |= 0x00040000 | 0x00010000  # TOPMOST | SETFOREGROUND
    try:
        return ctypes.windll.user32.MessageBoxW(0, str(text), title, style)
    except Exception as exc:
        log(f"msgbox error: {exc}")
        return None


def run_hidden(cmd: list, timeout: int = 300) -> subprocess.CompletedProcess:
    """Запуск консольной команды без окна (Windows) с захватом вывода."""
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = CREATE_NO_WINDOW
    return subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout,
        encoding="utf-8", errors="replace", **kwargs,
    )


def spawn_detached_self(extra_args: list) -> None:
    """Запускает себя (EXE или скрипт) в отдельном отсоединённом процессе."""
    if getattr(sys, "frozen", False):
        cmd = [sys.executable] + extra_args
    else:
        cmd = [sys.executable, str(Path(__file__).resolve())] + extra_args
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            **kwargs,
        )
    except Exception as exc:
        log(f"spawn_detached_self error: {exc}")


# ------------------------------------------------------------------
# Состояние Хаба (заметки / чеклист / уведомления)
# ------------------------------------------------------------------


class StateStore:
    """Потокобезопасное JSON-состояние в %APPDATA%\\MIRANIKA\\hub_state.json."""

    def __init__(self, path: Path):
        self._path = path
        self._lock = threading.Lock()
        self._data = {
            "rev": 1,
            "notes": "",
            "checklist": {},
            "notifications": [],
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        self._load()

    def _load(self) -> None:
        try:
            if self._path.is_file():
                raw = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self._data.update({
                        "rev": int(raw.get("rev", 1)),
                        "notes": str(raw.get("notes", "")),
                        "checklist": raw.get("checklist") if isinstance(raw.get("checklist"), dict) else {},
                        "notifications": raw.get("notifications") if isinstance(raw.get("notifications"), list) else [],
                    })
        except Exception as exc:
            log(f"state load error: {exc}")

    def _save(self) -> None:
        try:
            self._data["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self._path)
        except Exception as exc:
            log(f"state save error: {exc}")

    def snapshot(self) -> dict:
        with self._lock:
            return json.loads(json.dumps(self._data, ensure_ascii=False))

    def _bump(self) -> None:
        self._data["rev"] = int(self._data.get("rev", 1)) + 1

    def set_notes(self, text: str) -> None:
        with self._lock:
            self._data["notes"] = str(text)
            self._bump()
            self._save()

    def append_note(self, text: str, source: str = "Мираника") -> None:
        text = str(text).strip()
        if not text:
            return
        with self._lock:
            notes = self._data["notes"]
            if notes and not notes.endswith("\n"):
                notes += "\n"
            self._data["notes"] = f"{notes}[{time.strftime('%d.%m %H:%M')}] {text}\n"
            self._bump()
            self._save()
        self.add_notification("note", text, source=source)

    def set_check(self, url: str, done_flag: bool) -> None:
        with self._lock:
            checklist = dict(self._data["checklist"])
            if done_flag:
                checklist[url] = True
            else:
                checklist.pop(url, None)
            self._data["checklist"] = checklist
            self._bump()
            self._save()

    def replace_checklist(self, mapping: dict) -> None:
        with self._lock:
            self._data["checklist"] = {str(k): bool(v) for k, v in (mapping or {}).items() if v}
            self._bump()
            self._save()

    def add_notification(self, kind: str, text: str, source: str = "Мираника") -> None:
        text = str(text).strip()
        if not text:
            return
        with self._lock:
            items = [n for n in self._data["notifications"] if isinstance(n, dict)]
            next_id = max([int(n.get("id", 0)) for n in items] or [0]) + 1
            items.append({
                "id": next_id,
                "time": time.strftime("%H:%M"),
                "kind": kind if kind in ("note", "info", "ok", "warn") else "info",
                "text": text[:300],
                "source": source,
            })
            self._data["notifications"] = items[-50:]
            self._bump()
            self._save()


STATE: StateStore | None = None
UI_DIR: Path | None = None
ASSETS_DIR: Path | None = None
PROFILE_DIR_OVERRIDE: str | None = None
FLOORP_EXE_OVERRIDE: str | None = None

_FLOORP_CACHE = {"path": None, "ts": 0.0, "ttl": 30.0}


# ------------------------------------------------------------------
# Сервер Хаба (http://127.0.0.1:7847)
# ------------------------------------------------------------------


class HubHTTPServer(ThreadingHTTPServer):
    # SO_REUSEADDR на Windows позволяет повторный bind занятого порта —
    # нам это не нужно: один лаунчер держит один фиксированный порт.
    allow_reuse_address = False
    daemon_threads = True


CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


class HubHandler(BaseHTTPRequestHandler):
    server_version = f"MIRANIKA_HUB/{VERSION}"
    protocol_version = "HTTP/1.1"

    # --- служебное -------------------------------------------------

    def log_message(self, fmt, *args):  # noqa: A003
        pass  # тихий сервер; при желании логи включаются в log()

    def _headers_common(self, code: int, ctype: str | None, length: int | None = None):
        self.send_response(code)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        if ctype:
            self.send_header("Content-Type", ctype)
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _send_json(self, obj: dict, code: int = 200) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._headers_common(code, "application/json; charset=utf-8", len(data))
        try:
            self.wfile.write(data)
        except Exception:
            pass

    def _send_file(self, path: Path) -> None:
        try:
            data = path.read_bytes()
        except OSError:
            self._send_json({"ok": False, "error": "not found"}, 404)
            return
        ctype = CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")
        self._headers_common(200, ctype, len(data))
        try:
            self.wfile.write(data)
        except Exception:
            pass

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 1_000_000:
            return {}
        try:
            raw = self.rfile.read(length)
            obj = json.loads(raw.decode("utf-8"))
            return obj if isinstance(obj, dict) else {}
        except Exception:
            return {}

    def do_OPTIONS(self):  # noqa: N802
        self._headers_common(204, None, 0)

    # --- статика Хаба ----------------------------------------------

    def _serve_ui(self) -> None:
        route = {
            "/": "index.html",
            "/index.html": "index.html",
            "/style.css": "style.css",
            "/app.js": "app.js",
        }
        name = route.get(self.path.split("?")[0])
        if not name:
            self._send_json({"ok": False, "error": "not found"}, 404)
            return
        path = (UI_DIR / name).resolve() if UI_DIR else None
        if not path or not path.is_file() or UI_DIR.resolve() != path.parent:
            self._send_json({"ok": False, "error": "ui file missing"}, 404)
            return
        self._send_file(path)

    def _serve_asset(self) -> None:
        name = urllib.parse.unquote(self.path[len("/assets/"):].split("?")[0])
        if not re.fullmatch(r"[\w.\- ]+", name) or ".." in name:
            self._send_json({"ok": False, "error": "bad asset name"}, 400)
            return
        path = (ASSETS_DIR / name).resolve() if ASSETS_DIR else None
        if not path or ASSETS_DIR.resolve() != path.parent or not path.is_file():
            self._send_json({"ok": False, "error": "asset not found"}, 404)
            return
        self._send_file(path)

    # --- маршруты GET ----------------------------------------------

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        if path in ("/", "/index.html", "/style.css", "/app.js"):
            return self._serve_ui()
        if path.startswith("/assets/"):
            return self._serve_asset()
        if path == "/api/health":
            return self._send_json({
                "ok": True, "app": APP_NAME, "title": APP_TITLE, "version": VERSION,
                "port": PORT, "hub_url": HUB_URL,
                "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
            })
        if path == "/api/state":
            snap = STATE.snapshot() if STATE else {}
            snap["hub_url"] = HUB_URL
            snap["version"] = VERSION
            return self._send_json(snap)
        if path == "/api/miranika/action":
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            payload = {k: v[0] for k, v in query.items() if v}
            if "done" in payload:
                payload["done"] = str(payload["done"]).lower() in ("1", "true", "yes")
            return self._handle_action(payload)
        if path == "/api/status":
            return self._send_json(build_status())
        self._send_json({"ok": False, "error": "unknown endpoint"}, 404)

    # --- маршруты POST ---------------------------------------------

    def do_POST(self):  # noqa: N802
        path = self.path.split("?")[0]
        body = self._read_json()
        if path == "/api/notes":
            STATE.set_notes(str(body.get("text", "")))
            return self._send_json({"ok": True})
        if path == "/api/note":
            STATE.append_note(str(body.get("text", "")), source=str(body.get("source", "Мираника")))
            return self._send_json({"ok": True})
        if path == "/api/checklist":
            if isinstance(body.get("done_map"), dict):
                STATE.replace_checklist(body["done_map"])
                return self._send_json({"ok": True})
            url = str(body.get("url", "")).strip()
            if not url:
                return self._send_json({"ok": False, "error": "url required"}, 400)
            STATE.set_check(url, bool(body.get("done")))
            return self._send_json({"ok": True})
        if path == "/api/clipboard":
            ok = copy_to_clipboard(str(body.get("text", "")))
            return self._send_json({"ok": ok})
        if path == "/api/miranika/action":
            return self._handle_action(body)
        self._send_json({"ok": False, "error": "unknown endpoint"}, 404)

    # --- действия ядра Мираники --------------------------------------

    def _handle_action(self, body: dict) -> None:
        action = str(body.get("action", "")).strip().lower()
        if not action:
            return self._send_json({"ok": False, "error": "action required"}, 400)

        if action == "open":
            url = str(body.get("url", "")).strip()
            if not re.match(r"^https?://", url):
                return self._send_json({"ok": False, "error": "http/https url required"}, 400)
            result = open_in_floorp(url)
            return self._send_json(result)

        if action == "note":
            STATE.append_note(str(body.get("text", "")), source=str(body.get("source", "Мираника")))
            return self._send_json({"ok": True, "action": "note"})

        if action == "notify":
            text = str(body.get("text", "")).strip()
            if not text:
                return self._send_json({"ok": False, "error": "text required"}, 400)
            STATE.add_notification(str(body.get("kind", "info")), text,
                                   source=str(body.get("source", "Мираника")))
            return self._send_json({"ok": True, "action": "notify"})

        if action == "check":
            url = str(body.get("url", "")).strip()
            if not url:
                return self._send_json({"ok": False, "error": "url required"}, 400)
            STATE.set_check(url, bool(body.get("done", True)))
            return self._send_json({"ok": True, "action": "check"})

        if action == "focus":
            exe = find_floorp()
            if exe:
                launch_floorp(exe)
                return self._send_json({"ok": True, "action": "focus", "via": str(exe)})
            return self._send_json({"ok": False, "error": "floorp.exe не найден"}, 404)

        if action == "status":
            return self._send_json({"ok": True, "status": build_status()})

        return self._send_json({"ok": False, "error": f"unknown action: {action}"}, 400)


def start_hub_server() -> HubHTTPServer:
    """Поднять сервер Хаба на фиксированном порту (бросает OSError, если занят)."""
    server = HubHTTPServer((HOST, PORT), HubHandler)
    threading.Thread(target=server.serve_forever, daemon=True, name="hub-server").start()
    log(f"Сервер Хаба запущен: {HUB_URL}")
    return server


def hub_healthy(timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(HUB_URL + "/api/health", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def ensure_server(spawn_detached: bool = True) -> str:
    """Гарантировать работу сервера. Возвращает 'running' | 'started' | 'busy'."""
    if hub_healthy():
        return "running"
    try:
        start_hub_server()
        return "started"
    except OSError:
        # Порт занят кем-то другим (или нашим вторым экземпляром, который
        # ещё не поднял health). Попробуем дождаться health.
        for _ in range(10):
            time.sleep(0.3)
            if hub_healthy():
                return "running"
        if spawn_detached and getattr(sys, "frozen", False):
            spawn_detached_self(["--hub-only"])
            for _ in range(30):
                time.sleep(0.3)
                if hub_healthy():
                    return "running"
        log("Порт 7847 занят посторонним процессом — сервер Хаба не поднят.")
        return "busy"


def call_hub(path: str, payload: dict | None = None, timeout: float = 5.0) -> dict:
    """Вызов API Хаба (для CLI-флагов). POST при payload, иначе GET."""
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(HUB_URL + path, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ------------------------------------------------------------------
# Буфер обмена (Windows, для кнопки «Копировать промт вахты»)
# ------------------------------------------------------------------


def copy_to_clipboard(text: str) -> bool:
    if sys.platform != "win32" or not text:
        return False
    import ctypes

    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    data = text.encode("utf-16-le") + b"\x00\x00"
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        if not user32.OpenClipboard(0):
            return False
        try:
            user32.EmptyClipboard()
            handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not handle:
                return False
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                return False
            ctypes.memmove(ptr, data, len(data))
            kernel32.GlobalUnlock(handle)
            user32.SetClipboardData(CF_UNICODETEXT, handle)
            return True
        finally:
            user32.CloseClipboard()
    except Exception as exc:
        log(f"clipboard error: {exc}")
        return False


# ------------------------------------------------------------------
# Поиск и установка Floorp
# ------------------------------------------------------------------


def find_floorp() -> Path | None:
    """Найти floorp.exe: явный путь -> кэш -> типовые каталоги -> реестр -> PATH."""
    if FLOORP_EXE_OVERRIDE:
        p = Path(os.path.expandvars(FLOORP_EXE_OVERRIDE))
        return p if p.is_file() else None

    now = time.time()
    if _FLOORP_CACHE["path"] and now - _FLOORP_CACHE["ts"] < _FLOORP_CACHE["ttl"]:
        p = Path(_FLOORP_CACHE["path"])
        if p.is_file():
            return p

    candidates = []
    for tpl in (
        r"%LOCALAPPDATA%\Floorp\floorp.exe",
        r"%LOCALAPPDATA%\Programs\Floorp\floorp.exe",
        r"%ProgramFiles%\Ablaze Floorp\floorp.exe", r"%ProgramFiles%\Floorp\floorp.exe",
        r"%ProgramFiles(x86)%\Floorp\floorp.exe",
    ):
        candidates.append(os.path.expandvars(tpl))

    found: Path | None = None
    for cand in candidates:
        if cand and Path(cand).is_file():
            found = Path(cand)
            break

    if not found and sys.platform == "win32":
        found = _find_floorp_registry()

    if not found:
        which = shutil.which("floorp")
        if which:
            found = Path(which)

    _FLOORP_CACHE["path"] = str(found) if found else None
    _FLOORP_CACHE["ts"] = now
    if found:
        log(f"Floorp найден: {found}")
    return found


def _find_floorp_registry() -> Path | None:
    """Поиск пути к floorp.exe в реестре (как это делает Firefox: PathToExe)."""
    keys = [
        r"HKCU\Software\Floorp",
        r"HKLM\Software\Floorp",
        r"HKLM\SOFTWARE\Mozilla\Floorp",
        r"HKCU\Software\Mozilla\Floorp",
    ]
    pattern = re.compile(r"([A-Za-z]:\\[^\r\n\"*?<>|]*floorp\.exe)", re.IGNORECASE)
    for key in keys:
        try:
            proc = run_hidden(["reg", "query", key, "/s"], timeout=20)
        except Exception:
            continue
        for match in pattern.finditer(proc.stdout or ""):
            p = Path(match.group(1).strip())
            if p.is_file():
                return p
    return None


def floorp_running() -> bool:
    """Запущен ли Floorp сейчас (по списку процессов)."""
    if sys.platform != "win32":
        return False
    try:
        proc = run_hidden(["tasklist", "/FI", f"IMAGENAME eq {FLOORP_EXE_NAME}", "/NH"], timeout=15)
        return FLOORP_EXE_NAME.lower() in (proc.stdout or "").lower()
    except Exception:
        return False


def install_floorp_interactive() -> Path | None:
    """Предложить установку Floorp через winget; вернуть путь или None."""
    if sys.platform != "win32":
        log("Установка Floorp поддерживается только на Windows.")
        return None

    answer = win_msgbox(
        "Floorp не найден на этой машине.\n\n"
        "Установить автоматически через winget?\n"
        f"Пакет: {WINGET_ID} (тихая установка).",
        yesno=True,
    )
    if answer != 6:  # IDYES
        log("Пользователь отказался от установки через winget.")
        win_msgbox(
            "Ок. Открою страницу загрузки Floorp.\n"
            f"После установки просто запусти {APP_NAME} снова.",
        )
        try:
            webbrowser.open(FLOORP_DOWNLOAD)
        except Exception:
            pass
        return None

    log("Запускаю winget install --id Ablaze.Floorp ...")
    win_msgbox("Ставлю Floorp через winget…\nЭто может занять пару минут. Окно закроется само.")
    cmd = [
        "winget", "install", "--id", WINGET_ID, "--exact",
        "--silent", "--accept-package-agreements", "--accept-source-agreements",
    ]
    try:
        proc = run_hidden(cmd, timeout=1500)
        log(f"winget rc={proc.returncode} out={(proc.stdout or '')[-400:]} err={(proc.stderr or '')[-400:]}")
    except FileNotFoundError:
        log("winget не найден в системе.")
        win_msgbox(
            "winget не найден (нужен Windows 10/11 с App Installer).\n"
            f"Ставь Floorp руками с {FLOORP_DOWNLOAD} и запусти {APP_NAME} снова."
        )
        try:
            webbrowser.open(FLOORP_DOWNLOAD)
        except Exception:
            pass
        return None
    except Exception as exc:
        log(f"winget error: {exc}")

    # Дождаться появления floorp.exe (инсталлятор мог ещё не вернуть управление путём)
    for _ in range(30):
        found = find_floorp()
        if found:
            win_msgbox(f"Floorp установлен:\n{found}")
            return found
        time.sleep(1.0)

    log("Floorp не появился после winget.")
    win_msgbox(
        "Установка не подтвердилась.\n"
        f"Ставь Floorp руками с {FLOORP_DOWNLOAD} и запусти {APP_NAME} снова."
    )
    try:
        webbrowser.open(FLOORP_DOWNLOAD)
    except Exception:
        pass
    return None


# ------------------------------------------------------------------
# Профиль Floorp
# ------------------------------------------------------------------


def floorp_roots() -> list[Path]:
    """Возможные корневые каталоги данных Floorp (Roaming и Local)."""
    roots = []
    for var in ("APPDATA", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            roots.append(Path(base) / "Floorp")
    if not roots:  # не-Windows запасной вариант
        roots.append(Path.home() / ".floorp")
    return [r for r in roots if r.is_dir()]


def parse_profiles_ini(ini_path: Path) -> Path | None:
    """Разобрать profiles.ini и вернуть каталог активного профиля."""
    cp = configparser.ConfigParser()
    try:
        cp.optionxform = str  # сохранять регистр ключей (Default, IsRelative)
        cp.read(ini_path, encoding="utf-8")
    except Exception as exc:
        log(f"profiles.ini parse error: {exc}")
        return None

    def resolve(rel: str, is_relative: bool) -> Path | None:
        p = Path(rel)
        if is_relative:
            p = ini_path.parent / p
        try:
            p = p.resolve()
        except Exception:
            pass
        return p if p.is_dir() else None

    # 1) секции Install* -> Default (приоритет современных Firefox/Floorp)
    for sec in cp.sections():
        if sec.lower().startswith("install"):
            rel = cp.get(sec, "Default", fallback=None)
            if rel:
                p = resolve(rel, True)
                if p:
                    return p

    # 2) секции Profile* с Default=1
    for sec in cp.sections():
        if not sec.lower().startswith("profile"):
            continue
        if cp.get(sec, "Default", fallback="").strip() == "1":
            rel = cp.get(sec, "Path", fallback=None)
            if rel:
                is_rel = cp.get(sec, "IsRelative", fallback="1").strip() != "0"
                p = resolve(rel, is_rel)
                if p:
                    return p

    # 3) профиль с именем default-release
    for sec in cp.sections():
        if cp.get(sec, "Name", fallback="").strip() == "default-release":
            rel = cp.get(sec, "Path", fallback=None)
            if rel:
                is_rel = cp.get(sec, "IsRelative", fallback="1").strip() != "0"
                p = resolve(rel, is_rel)
                if p:
                    return p

    # 4) любая секция Profile* с Path (профиль с нестандартным именем)
    for sec in cp.sections():
        if not sec.lower().startswith("profile"):
            continue
        rel = cp.get(sec, "Path", fallback=None)
        if rel:
            is_rel = cp.get(sec, "IsRelative", fallback="1").strip() != "0"
            p = resolve(rel, is_rel)
            if p:
                return p
    return None


def find_profile_dir() -> Path | None:
    """Найти активный профиль Floorp (или явный путь из --profile-dir)."""
    if PROFILE_DIR_OVERRIDE:
        p = Path(os.path.expandvars(PROFILE_DIR_OVERRIDE))
        return p if p.is_dir() else None

    roots = floorp_roots()
    for root in roots:
        ini = root / "profiles.ini"
        if ini.is_file():
            profile = parse_profiles_ini(ini)
            if profile:
                log(f"Профиль Floorp (profiles.ini): {profile}")
                return profile

    # Запасной путь: самый свежий *.default-release в Profiles
    best: Path | None = None
    for root in roots:
        profiles = root / "Profiles"
        if profiles.is_dir():
            for p in profiles.glob("*.default-release"):
                try:
                    if best is None or p.stat().st_mtime > best.stat().st_mtime:
                        best = p
                except OSError:
                    continue
    if best:
        log(f"Профиль Floorp (скан каталогов): {best}")
    else:
        log("Профиль Floorp не найден — видимо, браузер ещё ни разу не запускался.")
    return best


def create_profile_by_launching(exe: Path) -> Path | None:
    """Профилей нет: первый запуск Floorp создаёт default-release — дождаться."""
    log("Первый запуск Floorp для создания профиля…")
    try:
        launch_floorp(exe)
    except Exception as exc:
        log(f"launch error: {exc}")
        return None
    for _ in range(60):
        time.sleep(1.0)
        profile = find_profile_dir()
        if profile:
            # Дать Floorp дописать профиль, затем закрыть для патча
            time.sleep(5.0)
            return profile
    return None


# ------------------------------------------------------------------
# Патч профиля: user.js + chrome/*.css + веб-панель Хаба
# ------------------------------------------------------------------


def _deploy_file(src: Path, dst: Path) -> None:
    """Скопировать ресурс в профиль с бэкапом оригинала (один раз)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        bak = dst.with_name(dst.name + ".miranika.bak")
        if not bak.exists():
            shutil.copy2(dst, bak)
            log(f"Бэкап: {bak.name}")
    shutil.copy2(src, dst)


def read_char_pref(text: str, name: str) -> str | None:
    m = re.search(
        r'user_pref\("' + re.escape(name) + r'",\s*"((?:[^"\\]|\\.)*)"\s*\);', text
    )
    if not m:
        return None
    try:
        return json.loads('"' + m.group(1) + '"')
    except Exception:
        return None


def set_char_pref(text: str, name: str, value: str | None) -> str:
    """Вставить/заменить строку user_pref в prefs.js. value=None — удалить."""
    if value is None:
        pattern = (
            r'\n?user_pref\("' + re.escape(name) +
            r'",\s*(?:"(?:[^"\\]|\\.)*"|true|false|-?\d+)\s*\);'
        )
        return re.sub(pattern, "", text, count=1)
    line = f'user_pref("{name}", {json.dumps(value)});'
    pattern = (
        r'user_pref\("' + re.escape(name) +
        r'",\s*(?:"(?:[^"\\]|\\.)*"|true|false|-?\d+)\s*\);'
    )
    if re.search(pattern, text):
        # Замена через callable: строка подставляется как есть, без ре-экранирования
        return re.sub(pattern, lambda _m: line, text, count=1)
    text = text.rstrip("\n")
    return (text + "\n" if text else "") + line + "\n"


def our_panel_object() -> dict:
    return {
        "id": PANEL_ID,
        "type": "web",
        "width": 400,
        "url": HUB_URL,
        "userContextId": None,
        "zoomLevel": None,
    }


def default_panel_config() -> dict:
    return {
        "globalWidth": 400,
        "autoUnload": False,
        "position_start": True,
        "displayed": True,
        "webExtensionRunningEnabled": False,
    }


def patch_prefs_js(prefs_path: Path) -> bool:
    """Прописать веб-панель Хаба в Panel Sidebar Floorp 12 (prefs.js)."""
    try:
        text = prefs_path.read_text(encoding="utf-8", errors="replace") if prefs_path.is_file() else ""
        bak = prefs_path.with_name(prefs_path.name + ".miranika.bak")
        if prefs_path.is_file() and not bak.exists():
            shutil.copy2(prefs_path, bak)
            log(f"Бэкап: {bak.name}")

        # --- данные панелей: сохраняем чужие панели, вставляем нашу первой ---
        raw = read_char_pref(text, PREF_PANEL_DATA)
        panels: list[dict] = []
        if raw:
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict) and isinstance(obj.get("data"), list):
                    panels = [p for p in obj["data"] if isinstance(p, dict)]
            except Exception as exc:
                log(f"panelSidebar.data не распарсился ({exc}) — перезаписываю; бэкап сохранён.")
        panels = [p for p in panels if p.get("id") != PANEL_ID]
        panels.insert(0, our_panel_object())
        text = set_char_pref(text, PREF_PANEL_DATA, json.dumps({"data": panels}, ensure_ascii=False))

        # --- конфиг панели: создаём или аккуратно дополняем ---
        raw_cfg = read_char_pref(text, PREF_PANEL_CONFIG)
        cfg: dict = default_panel_config()
        if raw_cfg:
            try:
                parsed = json.loads(raw_cfg)
                if isinstance(parsed, dict):
                    cfg.update({k: v for k, v in parsed.items() if isinstance(
                        v, (str, int, float, bool))})
            except Exception as exc:
                log(f"panelSidebar.config не распарсился ({exc}) — использую дефолт.")
        cfg["webExtensionRunningEnabled"] = False
        text = set_char_pref(text, PREF_PANEL_CONFIG, json.dumps(cfg, ensure_ascii=False))

        prefs_path.write_text(text, encoding="utf-8")
        log(f"Веб-панель Хаба прописана в {prefs_path.name} (id={PANEL_ID}, url={HUB_URL})")
        return True
    except Exception as exc:
        log(f"patch_prefs_js error: {exc}")
        return False


def patch_profile(profile_dir: Path) -> dict:
    """Развернуть user.js, chrome-темы и веб-панель в профиль Floorp."""
    report = {"profile": str(profile_dir), "files": [], "panel": False, "notes": []}
    base = app_base_dir()
    res_profile = base / "profile"

    if not profile_dir.is_dir():
        report["notes"].append("каталог профиля не существует")
        return report

    try:
        user_js = res_profile / "user.js"
        if user_js.is_file():
            dst = profile_dir / "user.js"
            _deploy_file(user_js, dst)
            report["files"].append(str(dst))

        chrome_dir = profile_dir / "chrome"
        for name in ("userChrome.css", "userContent.css"):
            src = res_profile / "chrome" / name
            if src.is_file():
                dst = chrome_dir / name
                _deploy_file(src, dst)
                report["files"].append(str(dst))
    except Exception as exc:
        report["notes"].append(f"ошибка деплоя файлов: {exc}")
        log(f"patch_profile deploy error: {exc}")

    # Веб-панель прописываем в prefs.js (не user.js): это «живые» настройки,
    # пользователь должен иметь возможность двигать панели в UI без отката.
    prefs_path = profile_dir / "prefs.js"
    if floorp_running():
        report["notes"].append("Floorp запущен — prefs.js не тронут; закрой браузер и запусти лаунчер снова")
        log("Floorp запущен: правка prefs.js отложена (иначе браузер перезапишет её при выходе).")
    else:
        report["panel"] = patch_prefs_js(prefs_path)
        if not report["panel"]:
            report["notes"].append("не удалось прописать веб-панель в prefs.js")
    return report


def remove_panel_from_prefs(prefs_path: Path) -> bool:
    """Убрать веб-панель Хаба из prefs.js (для --uninstall)."""
    if not prefs_path.is_file():
        return False
    try:
        text = prefs_path.read_text(encoding="utf-8", errors="replace")
        raw = read_char_pref(text, PREF_PANEL_DATA)
        if not raw:
            return True
        try:
            obj = json.loads(raw)
        except Exception:
            return False
        if isinstance(obj, dict) and isinstance(obj.get("data"), list):
            panels = [p for p in obj["data"] if isinstance(p, dict) and p.get("id") != PANEL_ID]
            if panels:
                text = set_char_pref(text, PREF_PANEL_DATA, json.dumps({"data": panels}, ensure_ascii=False))
            else:
                text = set_char_pref(text, PREF_PANEL_DATA, None)
            prefs_path.write_text(text, encoding="utf-8")
            log(f"Панель {PANEL_ID} удалена из {prefs_path.name}")
            return True
        return False
    except Exception as exc:
        log(f"remove_panel_from_prefs error: {exc}")
        return False


def uninstall_profile(profile_dir: Path) -> dict:
    """Откат: восстановить бэкапы, убрать панель."""
    report = {"profile": str(profile_dir), "restored": [], "removed": [], "panel_removed": False}
    if not profile_dir.is_dir():
        report["restored"] = ["профиль не найден"]
        return report
    if floorp_running():
        report["restored"].append("Floorp запущен — закрой его и запусти --uninstall снова")
        return report

    for rel in ("user.js", os.path.join("chrome", "userChrome.css"), os.path.join("chrome", "userContent.css")):
        f = profile_dir / rel
        bak = f.with_name(f.name + ".miranika.bak")
        try:
            if bak.exists():
                shutil.copy2(bak, f)
                bak.unlink()
                report["restored"].append(str(f))
            elif f.exists() and MARKER.split(" v")[0] in f.read_text(encoding="utf-8", errors="ignore")[:200]:
                f.unlink()
                report["removed"].append(str(f))
        except Exception as exc:
            report["restored"].append(f"ошибка: {rel}: {exc}")

    report["panel_removed"] = remove_panel_from_prefs(profile_dir / "prefs.js")
    return report


# ------------------------------------------------------------------
# Запуск браузера
# ------------------------------------------------------------------


def launch_floorp(exe: Path, url: str | None = None) -> None:
    """Запустить Floorp; если он уже работает, Gecko сам перешлёт команду."""
    args = [str(exe)]
    if url:
        args += ["--new-tab", url]
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(args, close_fds=True, **kwargs)
    log(f"Floorp запускается: {' '.join(args)}")


def open_in_floorp(url: str) -> dict:
    """Открыть URL вкладкой в Floorp (или в браузере по умолчанию)."""
    exe = find_floorp()
    try:
        if exe:
            launch_floorp(exe, url)
            return {"ok": True, "action": "open", "via": str(exe), "url": url}
        webbrowser.open(url)
        return {"ok": True, "action": "open", "via": "default-browser", "url": url}
    except Exception as exc:
        log(f"open_in_floorp error: {exc}")
        try:
            webbrowser.open(url)
            return {"ok": True, "via": "default-browser", "url": url}
        except Exception:
            return {"ok": False, "error": str(exc)}


def close_floorp_gracefully(timeout: int = 30) -> bool:
    """Аккуратно закрыть Floorp (WM_CLOSE), дождаться выхода."""
    if not floorp_running():
        return True
    try:
        run_hidden(["taskkill", "/IM", FLOORP_EXE_NAME], timeout=15)
        log("Отправлен graceful taskkill floorp.exe")
    except Exception as exc:
        log(f"taskkill error: {exc}")
    for _ in range(timeout):
        time.sleep(1.0)
        if not floorp_running():
            return True
    return False


# ------------------------------------------------------------------
# Статус
# ------------------------------------------------------------------


def build_status() -> dict:
    exe = find_floorp()
    profile = find_profile_dir()
    snap = STATE.snapshot() if STATE else {}
    status = {
        "app": APP_NAME,
        "version": VERSION,
        "hub": {"url": HUB_URL, "healthy": hub_healthy()},
        "floorp": {
            "exe": str(exe) if exe else None,
            "running": floorp_running(),
            "winget_id": WINGET_ID,
        },
        "profile": {
            "dir": str(profile) if profile else None,
            "user_js": (str(profile / "user.js") if profile and (profile / "user.js").is_file() else None),
            "user_chrome_css": (str(profile / "chrome" / "userChrome.css")
                                if profile and (profile / "chrome" / "userChrome.css").is_file() else None),
            "panel_registered": bool(profile and (profile / "prefs.js").is_file()
                                     and PANEL_ID in (profile / "prefs.js").read_text(encoding="utf-8",
                                                                                    errors="ignore")),
        },
        "state": {
            "notes_len": len(snap.get("notes", "")),
            "checklist_count": len(snap.get("checklist", {})),
            "notifications": len(snap.get("notifications", [])),
            "rev": snap.get("rev", 0),
        },
    }
    return status


# ------------------------------------------------------------------
# Генерация иконки Кенни (для сборки EXE)
# ------------------------------------------------------------------


def make_icon() -> int:
    """assets/kenny.ico из assets/kenny_helmet.png (нужен Pillow)."""
    try:
        from PIL import Image  # noqa: PLC0415
    except ImportError:
        log("Pillow не установлен — иконка не собрана (EXE получит стандартную).")
        return 1
    src = app_base_dir() / "assets" / "kenny_helmet.png"
    dst = app_base_dir() / "assets" / "kenny.ico"
    if not src.is_file():
        log(f"Нет исходника иконки: {src}")
        return 1
    img = Image.open(src).convert("RGBA")
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    img.save(dst, format="ICO", sizes=sizes)
    log(f"Иконка собрана: {dst}")
    return 0


# ------------------------------------------------------------------
# Основные сценарии
# ------------------------------------------------------------------


def wait_forever() -> None:
    global CTRL_EXIT
    log(f"{APP_NAME} работает в фоне. Журнал: {log_file()}")
    try:
        while not CTRL_EXIT:
            time.sleep(3600)
    except KeyboardInterrupt:
        log("Останов по Ctrl+C.")


def run_launch(open_hub_tab: bool) -> int:
    """Сценарий по умолчанию: сервер + профиль + браузер."""
    # 1) Сервер Хаба
    mode = ensure_server(spawn_detached=False)
    if mode == "busy":
        win_msgbox(
            f"Порт {PORT} занят посторонним процессом.\n"
            f"Хаб не поднят. Освободи порт (или поменяй PORT в исходнике) и повтори."
        )
        return 1

    # 2) Floorp
    exe = find_floorp()
    if not exe and sys.platform == "win32":
        exe = install_floorp_interactive()

    if not exe:
        log("Floorp недоступен — открываю Хаб в браузере по умолчанию.")
        try:
            webbrowser.open(HUB_URL)
        except Exception:
            pass
        win_msgbox(
            "Floorp не найден, Хаб открыт в браузере по умолчанию.\n"
            f"Адрес Хаба: {HUB_URL}\n\n"
            f"Установи Floorp и запусти {APP_NAME} снова — тема и панель настроятся автоматически."
        )
        wait_forever()
        return 0

    # 3) Профиль (создаём первым запуском, если его нет)
    profile = find_profile_dir()
    if not profile:
        profile = create_profile_by_launching(exe)
        if not profile:
            win_msgbox(
                "Не дождался создания профиля Floorp.\n"
                "Запусти Floorp руками один раз, затем снова запусти " + APP_NAME + "."
            )
            wait_forever()
            return 0
        open_hub_tab = True  # новый профиль — покажем Хаб вкладкой

    # 4) Патч профиля. Если Floorp запущен — предлагаем аккуратно закрыть.
    if floorp_running():
        answer = win_msgbox(
            "Floorp сейчас запущен.\n\n"
            "Чтобы закрепить Хаб в боковой панели, браузер нужно закрыть и открыть заново "
            "(вкладки восстановятся автоматически).\n\nЗакрыть Floorp сейчас?",
            yesno=True,
        )
        if answer == 6 and close_floorp_gracefully():
            log("Floorp закрыт пользователем — продолжаю патч.")
        else:
            log("Floorp оставлен запущенным — правка prefs.js пропущена.")

    report = patch_profile(profile)
    log("Отчёт патча профиля: " + json.dumps(report, ensure_ascii=False))

    if report["notes"] and not report["panel"]:
        win_msgbox(
            "Файлы профиля развёрнуты, но веб-панель не прописана:\n"
            + "\n".join(report["notes"]) +
            "\n\nЗакрой Floorp и запусти MIRANIKA_Browser.exe ещё раз."
        )

    # 5) Запуск браузера
    try:
        launch_floorp(exe, url=HUB_URL if open_hub_tab else None)
    except Exception as exc:
        log(f"launch_floorp error: {exc}")
        win_msgbox(f"Не удалось запустить Floorp:\n{exc}")
        try:
            webbrowser.open(HUB_URL)
        except Exception:
            pass

    wait_forever()
    return 0


def run_hub_only() -> int:
    mode = ensure_server(spawn_detached=False)
    if mode == "busy":
        return 1
    wait_forever()
    return 0


def run_install() -> int:
    exe = find_floorp()
    if not exe and sys.platform == "win32":
        exe = install_floorp_interactive()
        if not exe:
            return 1
    if not exe:
        log("Floorp не найден; --install только деплоит файлы в существующий профиль.")
    profile = find_profile_dir()
    if not profile:
        profile = create_profile_by_launching(exe) if exe else None
    if not profile:
        log("Профиль Floorp не найден — патчить нечего.")
        return 1
    if floorp_running():
        log("Floorp запущен: закрываю для чистой установки…")
        if not close_floorp_gracefully():
            log("Не дождался закрытия Floorp — продолжаю с риском перезаписи prefs.js.")
    report = patch_profile(profile)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def run_uninstall() -> int:
    profile = find_profile_dir()
    if not profile:
        log("Профиль не найден — откатывать нечего.")
        return 1
    report = uninstall_profile(profile)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def run_cli_command(args) -> int:
    """Одноразовые команды: --open / --note / --notify / --check / --status."""
    if args.status:
        # статус можно собрать без сервера
        print(json.dumps(build_status(), ensure_ascii=False, indent=2))
        return 0

    mode = ensure_server(spawn_detached=True)
    if mode == "busy":
        log("Сервер Хаба недоступен (порт занят посторонним процессом).")
        return 1

    try:
        if args.open:
            result = call_hub("/api/miranika/action", {"action": "open", "url": args.open})
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result.get("ok") else 1
        if args.note:
            result = call_hub("/api/note", {"text": args.note, "source": args.source or "Мираника"})
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result.get("ok") else 1
        if args.notify:
            result = call_hub("/api/miranika/action",
                              {"action": "notify", "text": args.notify, "kind": args.kind})
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result.get("ok") else 1
        if args.check:
            result = call_hub("/api/checklist", {"url": args.check, "done": not args.uncheck})
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result.get("ok") else 1
    except urllib.error.URLError as exc:
        log(f"hub call failed: {exc}")
        return 1
    return 0


# ------------------------------------------------------------------
# CLI
# ------------------------------------------------------------------


def build_arg_parser() -> "argparse.ArgumentParser":
    import argparse

    p = argparse.ArgumentParser(
        prog=APP_NAME,
        description=f"{APP_TITLE} — лаунчер мостика: Хаб на {HUB_URL} + Floorp (Gecko).",
    )
    p.add_argument("--open", metavar="URL", help="открыть URL вкладкой в Floorp и выйти")
    p.add_argument("--note", metavar="ТЕКСТ", help="дописать запись в заметки вахты и выйти")
    p.add_argument("--notify", metavar="ТЕКСТ", help="показать уведомление на панели Хаба и выйти")
    p.add_argument("--kind", default="info", choices=["info", "ok", "warn"],
                   help="вид уведомления (для --notify)")
    p.add_argument("--check", metavar="URL", help="пометить инструмент чеклиста готовым и выйти")
    p.add_argument("--uncheck", action="store_true", help="вместе с --check: снять отметку")
    p.add_argument("--source", metavar="ИМЯ", help="подпись источника для --note/--notify")
    p.add_argument("--status", action="store_true", help="напечатать JSON-статус мостика и выйти")
    p.add_argument("--install", action="store_true",
                   help="только развернуть конфиги в профиль Floorp (без запуска браузера)")
    p.add_argument("--uninstall", action="store_true",
                   help="откатить изменения в профиле (восстановить бэкапы, убрать панель)")
    p.add_argument("--hub-only", action="store_true",
                   help="только сервер Хаба на 7847, без браузера (фоновый режим)")
    p.add_argument("--no-browser", action="store_true",
                   help="поднять сервер, но не открывать Floorp")
    p.add_argument("--floorp", metavar="ПУТЬ", help="явный путь к floorp.exe")
    p.add_argument("--profile-dir", metavar="ПУТЬ", help="явный путь к профилю Floorp")
    p.add_argument("--make-icon", action="store_true",
                   help="собрать assets/kenny.ico из kenny_helmet.png (для сборки)")
    return p


def main() -> int:
    global STATE, UI_DIR, ASSETS_DIR, PROFILE_DIR_OVERRIDE, FLOORP_EXE_OVERRIDE

    args = build_arg_parser().parse_args()

    base = app_base_dir()
    UI_DIR = base / "ui"
    ASSETS_DIR = base / "assets"
    PROFILE_DIR_OVERRIDE = args.profile_dir
    FLOORP_EXE_OVERRIDE = args.floorp
    STATE = StateStore(state_dir() / "hub_state.json")

    if args.make_icon:
        return make_icon()

    log(f"{APP_NAME} v{VERSION} стартовал (frozen={getattr(sys, 'frozen', False)}, ui={UI_DIR})")

    if args.uninstall:
        return run_uninstall()
    if args.install:
        return run_install()
    if args.hub_only:
        return run_hub_only()
    if args.open or args.note or args.notify or args.check or args.status:
        return run_cli_command(args)

    # Сценарий по умолчанию
    open_hub_tab = False  # Хаб живёт в боковой панели; вкладка не нужна
    if args.no_browser:
        return run_hub_only()
    return run_launch(open_hub_tab)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)

