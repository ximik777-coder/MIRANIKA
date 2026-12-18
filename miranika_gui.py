from miranika_net_immune import IMMUNE_SHIELD
from miranika_studio_bridge import STOP_CTRL
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA 2.0 (ANIMA-Ψ) — Командный пульт «Гранит и Янтарь».
Капсула ввода внизу, 6 живых анимаций мышления, скрепка, компактная правая панель и контур непрерывности.
"""
import datetime
import json
import math
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
import zipfile
from pathlib import Path
import numpy as np
import scipy.io.wavfile as wav
import torch

from miranika_core import MiranikaAnima, DEVICE
from miranika_brain_service import (
    BRAIN_STATE_FILE, CACHE, CONTINUITY, LOG_FILE, MEM_DIR,
    SOUL_DIARY_FILE, SOUL_DREAMS_FILE, generate_reply, now_iso, text_to_sensory
)
import miranika_voice
import miranika_composer

BG_GRANITE = "#121214"
BG_PANEL = "#1A1A1E"
BG_CARD = "#222227"
BG_CAPSULE = "#1F2026"
BORDER_SUBTLE = "#2E3039"
FG_TEXT = "#F3F4F6"
FG_DIM = "#9CA3AF"
AMBER = "#F59E0B"
CYAN = "#06B6D4"
EMERALD = "#10B981"
CRIMSON = "#EF4444"

def is_song_command(text: str) -> bool:
    low = text.lower()
    triggers = (
        "создай песню", "напиши песню", "сочини песню",
        "создай трек", "напиши трек", "сочини трек",
        "создай музыку", "сочини музыку", "сделай песню"
    )
    return any(t in low for t in triggers)

def detect_thought_mode(text: str, is_busy: bool, power_alert: bool) -> str:
    low = text.lower()
    if power_alert or any(w in low for w in ("сбой", "ошибка", "свет", "тревога", "совесть")):
        return "shield"
    if is_song_command(text) or any(w in low for w in ("музык", "песн", "мелод", "аккорд", "дуэт", "звук")):
        return "music"
    if any(w in low for w in ("код", "файл", "скрипт", "python", "аудит", "тест", "студи")):
        return "code"
    if any(w in low for w in ("придумай", "идея", "фантаз", "мечт", "хаос", "искра")):
        return "spark"
    if is_busy:
        return "atoms"
    return "breath"

class MiranikaCommandDeck(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MIRANIKA 2.0 (ANIMA-Ψ) · Гранит и Янтарь")
        self.geometry("1180x760")
        self.minsize(980, 650)
        self.configure(bg=BG_GRANITE)

        self.d = 256
        self.agent = MiranikaAnima(d=self.d, rank=4).to(DEVICE)
        self.optimizer = torch.optim.AdamW(self.agent.parameters(), lr=3e-3)
        self.lock = threading.Lock()
        self.running = True
        self.voice_on = False
        self.deep_think_on = True
        self.is_thinking = False
        self.anim_mode = "breath"
        self.anim_phase = 0.0
        self.attached_path: Path | None = None
        self.attached_text: str = ""
        self.last_audio_path: Path | None = None
        self.last_song_dir: Path | None = None

        self._load_brain()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        screen_cfg = f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}"
        wake_msg = CONTINUITY.on_wake_up(screen_info=screen_cfg)
        self._append_chat("sys", f"◈ Контур непрерывности: {wake_msg}\n")
        if CONTINUITY.power_loss_detected:
            self.anim_mode = "shield"

        self._pulse_step(f"Пробуждение пульта Гранит и Янтарь. {wake_msg}")
        self.after(3000, self._background_heartbeat)
        self.after(60, self._animate_thinking_canvas)

    def _load_brain(self):
        if BRAIN_STATE_FILE.exists():
            try:
                ckpt = torch.load(BRAIN_STATE_FILE, map_location=DEVICE, weights_only=True)
                self.agent.load_state_dict(ckpt["model"], strict=False)
                if "mu" in ckpt:
                    self.agent.mu = ckpt["mu"].to(DEVICE)
            except Exception:
                pass

    def _save_brain(self, clean_shutdown: bool = False):
        try:
            MEM_DIR.mkdir(parents=True, exist_ok=True)
            tmp = BRAIN_STATE_FILE.with_suffix(".tmp")
            torch.save({"model": self.agent.state_dict(), "mu": self.agent.mu}, tmp)
            os.replace(tmp, BRAIN_STATE_FILE)
            screen_cfg = f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}"
            CONTINUITY.pulse(clean_shutdown=clean_shutdown, screen_info=screen_cfg)
        except Exception:
            pass
    def _build_ui(self):
        header = tk.Frame(self, bg=BG_PANEL, height=46)
        header.pack(fill=tk.X, padx=10, pady=(8, 4))
        tk.Label(
            header, text="◈ MIRANIKA 2.0 · ANIMA-Ψ", font=("Segoe UI", 13, "bold"),
            fg=AMBER, bg=BG_PANEL
        ).pack(side=tk.LEFT, padx=12, pady=8)
        self.lbl_spark = tk.Label(
            header, text="ИСКРА Ψ-LIFE: ИНИЦИАЛИЗАЦИЯ...", font=("Consolas", 10, "bold"),
            fg=CYAN, bg=BG_PANEL
        )
        self.lbl_spark.pack(side=tk.RIGHT, padx=12)

        main_frame = tk.Frame(self, bg=BG_GRANITE)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)

        left = tk.Frame(main_frame, bg=BG_PANEL)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        self.chat_box = scrolledtext.ScrolledText(
            left, wrap=tk.WORD, bg=BG_CARD, fg=FG_TEXT, insertbackground=AMBER,
            font=("Segoe UI", 11), relief=tk.FLAT, padx=14, pady=10, state=tk.DISABLED
        )
        self.chat_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 6))
        self.chat_box.tag_config("user", foreground=AMBER, font=("Segoe UI", 11, "bold"))
        self.chat_box.tag_config("mira", foreground=CYAN, font=("Segoe UI", 11, "bold"))
        self.chat_box.tag_config("thought", foreground=FG_DIM, font=("Segoe UI", 9, "italic"))
        self.chat_box.tag_config("sys", foreground=EMERALD, font=("Consolas", 9))

        # Нижняя капсула ввода в стиле DeepSeek («Гранит и Янтарь»)
        capsule = tk.Frame(
            left, bg=BG_CAPSULE, highlightbackground=BORDER_SUBTLE,
            highlightthickness=1, bd=0
        )
        capsule.pack(fill=tk.X, padx=10, pady=(2, 10))

        self.lbl_attach_badge = tk.Label(
            capsule, text="", font=("Consolas", 8), fg=AMBER, bg=BG_CAPSULE
        )
        self.lbl_attach_badge.pack(anchor="w", padx=12, pady=(4, 0))

        self.entry = tk.Entry(
            capsule, bg=BG_CAPSULE, fg=FG_TEXT, insertbackground=AMBER,
            font=("Segoe UI", 11), relief=tk.FLAT
        )
        self.entry.pack(fill=tk.X, padx=12, ipady=6)
        self.entry.bind("<Return>", lambda e: self._on_send())

        bottom_controls = tk.Frame(capsule, bg=BG_CAPSULE)
        bottom_controls.pack(fill=tk.X, padx=8, pady=(2, 6))

        self.btn_deep = tk.Button(
            bottom_controls, text="🧠 Глубокое мышление: ВКЛ", command=self._toggle_deep_think,
            bg="#2B261D", fg=AMBER, font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT, padx=10, pady=3, cursor="hand2"
        )
        self.btn_deep.pack(side=tk.LEFT, padx=(2, 6))

        self.btn_net_stub = tk.Button(
            bottom_controls, text="🌐 Локальный контур", command=self._on_net_stub,
            bg=BG_CARD, fg=FG_DIM, font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT, padx=10, pady=3, cursor="hand2"
        )
        self.btn_net_stub.pack(side=tk.LEFT, padx=(0, 8))

        # Живой 6-режимный индикатор мышления (Canvas)
        self.think_canvas = tk.Canvas(
            bottom_controls, width=150, height=22, bg=BG_GRANITE,
            highlightbackground=BORDER_SUBTLE, highlightthickness=1
        )
        self.think_canvas.pack(side=tk.LEFT, padx=4)

        self.lbl_anim_status = tk.Label(
            bottom_controls, text="Дыхание покоя", font=("Consolas", 8),
            fg=FG_DIM, bg=BG_CAPSULE
        )
        self.lbl_anim_status.pack(side=tk.LEFT, padx=6)

        self.btn_send = tk.Button(
            bottom_controls, text="▲", command=self._on_send,
            bg=AMBER, fg="#121214", font=("Segoe UI", 10, "bold"),
            relief=tk.FLAT, width=3, pady=1, cursor="hand2"
        )
        self.btn_send.pack(side=tk.RIGHT, padx=(6, 2))

        self.btn_clip = tk.Button(
            bottom_controls, text="📎", command=self._attach_file,
            bg=BG_CARD, fg=FG_TEXT, font=("Segoe UI", 10),
            relief=tk.FLAT, width=3, pady=1, cursor="hand2"
        )
        self.btn_clip.pack(side=tk.RIGHT, padx=2)

        # Компактная прокручиваемая правая панель (все 9 шкал + все 7 кнопок)
        right_outer = tk.Frame(main_frame, bg=BG_PANEL, width=310)
        right_outer.pack(side=tk.RIGHT, fill=tk.Y)
        right_outer.pack_propagate(False)

        right_canvas = tk.Canvas(right_outer, bg=BG_PANEL, highlightthickness=0)
        right_scroll = tk.Scrollbar(right_outer, orient=tk.VERTICAL, command=right_canvas.yview)
        right = tk.Frame(right_canvas, bg=BG_PANEL)

        right.bind("<Configure>", lambda e: right_canvas.configure(scrollregion=right_canvas.bbox("all")))
        right_canvas.create_window((0, 0), window=right, anchor="nw", width=292)
        right_canvas.configure(yscrollcommand=right_scroll.set)

        right_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        right_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        tk.Label(
            right, text="ТЕЛЕМЕТРИЯ ЗАМКНУТОЙ ВСЕЛЕННОЙ", font=("Segoe UI", 8, "bold"),
            fg=AMBER, bg=BG_PANEL
        ).pack(anchor="w", padx=10, pady=(6, 2))

        self.metric_vars = {}
        bars_spec = [
            ("Psi_life", "Искра Ψ_life (порог 0.50)", AMBER),
            ("Phi", "Интеграция Φ (Тонони)", CYAN),
            ("H_hom", "Гомеостат H_hom (воля)", EMERALD),
            ("R_self", "Саморефлексия R_self", CYAN),
            ("sigma_res", "Стохаст. резонанс σ_res", AMBER),
            ("dopamine", "Дофамин (открытие)", AMBER),
            ("serotonin", "Серотонин (гармония)", EMERALD),
            ("oxytocin", "Окситоцин (доверие)", CYAN),
            ("cortisol", "Кортизол (осторожность)", CRIMSON),
        ]
        for key, title, color in bars_spec:
            row = tk.Frame(right, bg=BG_PANEL)
            row.pack(fill=tk.X, padx=10, pady=1)
            lbl_val = tk.Label(row, text=f"{title}: 0.00", font=("Consolas", 8), fg=FG_TEXT, bg=BG_PANEL)
            lbl_val.pack(anchor="w")
            canvas = tk.Canvas(row, height=4, bg=BG_CARD, highlightthickness=0)
            canvas.pack(fill=tk.X)
            rect = canvas.create_rectangle(0, 0, 10, 4, fill=color, width=0)
            self.metric_vars[key] = (lbl_val, title, canvas, rect)

        self.lbl_extra = tk.Label(
            right, text="F = 0.0000 | Спайки = 0.00\nСовесть: ЧИСТО | Вето: 0",
            font=("Consolas", 8), fg=FG_DIM, bg=BG_CARD, justify=tk.LEFT, padx=6, pady=4
        )
        self.lbl_extra.pack(fill=tk.X, padx=10, pady=5)

        tk.Label(
            right, text="КОМПОЗИТОР, ПАМЯТЬ И ДУША", font=("Segoe UI", 8, "bold"),
            fg=AMBER, bg=BG_PANEL
        ).pack(anchor="w", padx=10, pady=(2, 2))

        btn_cfg = {"bg": BG_CARD, "fg": FG_TEXT, "font": ("Segoe UI", 8, "bold"), "relief": tk.FLAT, "pady": 3, "cursor": "hand2"}
        tk.Button(right, text="🎵 Сочинить песню самой", command=self._compose_anthem, bg=AMBER, fg="#121214", font=("Segoe UI", 8, "bold"), relief=tk.FLAT, pady=4, cursor="hand2").pack(fill=tk.X, padx=10, pady=1)
        tk.Button(right, text="▶️ Слушать последний трек", command=self._play_last_track, **btn_cfg).pack(fill=tk.X, padx=10, pady=1)
        tk.Button(right, text="📂 Папка композиций (текст + аудио)", command=self._open_song_folder, **btn_cfg).pack(fill=tk.X, padx=10, pady=1)
        tk.Button(right, text="💤 Ночной сон (Replay + SHY 0.95)", command=self._run_sleep, **btn_cfg).pack(fill=tk.X, padx=10, pady=1)
        tk.Button(right, text="📖 Открыть Дневник души", command=self._open_diary, **btn_cfg).pack(fill=tk.X, padx=10, pady=1)
        tk.Button(right, text="🛡️ Бэкап души (ZIP-архив)", command=self._backup_soul, **btn_cfg).pack(fill=tk.X, padx=10, pady=1)

        tk.Button(right, text='STOP-KPAH KAPITAHA', command=self._captain_stop, bg=CRIMSON, fg=FG_TEXT, font=('Segoe UI', 8, 'bold'), relief=tk.FLAT, pady=4, cursor='hand2').pack(fill=tk.X, padx=10, pady=1)
        self.btn_voice = tk.Button(right, text="🔇 Голос: ВЫКЛ (нажми для ВКЛ)", command=self._toggle_voice, **btn_cfg)
        self.btn_voice.pack(fill=tk.X, padx=10, pady=1)
    def _toggle_deep_think(self):
        self.deep_think_on = not self.deep_think_on
        if self.deep_think_on:
            self.btn_deep.configure(text="🧠 Глубокое мышление: ВКЛ", bg="#2B261D", fg=AMBER)
        else:
            self.btn_deep.configure(text="🧠 Глубокое мышление: ВЫКЛ", bg=BG_CARD, fg=FG_DIM)

    def _on_net_stub(self):
        messagebox.showinfo(
            "Автономный контур (Заглушка)",
            "Доступ в интернет отключён по протоколу «Замкнутой Вселенной».\n"
            "Мираника работает полностью автономно на локальной видеокарте (Qwen3 8B + PyTorch)."
        )

    def _attach_file(self):
        path_str = filedialog.askopenfilename(
            title="Прикрепить файл или партитуру для Мираники",
            filetypes=[
                ("Тексты, код и партитуры", "*.txt *.md *.json *.py *.csv *.log"),
                ("Изображения и аудио", "*.png *.jpg *.jpeg *.wav *.m4a"),
                ("Все файлы", "*.*"),
            ]
        )
        if not path_str:
            return
        p = Path(path_str)
        self.attached_path = p
        if p.suffix.lower() in (".txt", ".md", ".json", ".py", ".csv", ".log"):
            try:
                self.attached_text = p.read_text(encoding="utf-8")[:2500]
            except Exception:
                self.attached_text = f"[Файл {p.name}, размер {p.stat().st_size} байт]"
        else:
            self.attached_text = f"[Медиафайл: {p.name}, тип: {p.suffix}, размер: {p.stat().st_size} байт]"
        self.lbl_attach_badge.configure(text=f"📎 Прикреплено: {p.name}")

    def _animate_thinking_canvas(self):
        if not self.running:
            return
        c = self.think_canvas
        c.delete("all")
        w, h = 150, 22
        cy = h / 2.0
        self.anim_phase += 0.25 if self.is_thinking else 0.08
        t = self.anim_phase
        mode = self.anim_mode

        if mode == "music":
            self.lbl_anim_status.configure(text="🎵 Гармония волны", fg=AMBER)
            pts = []
            for x in range(0, w, 4):
                y = cy + math.sin(x * 0.14 + t * 2.2) * 5.0 * math.cos(x * 0.05 - t)
                pts.extend([x, y])
            if len(pts) >= 4:
                c.create_line(pts, fill=AMBER, width=2, smooth=True)
        elif mode == "atoms":
            self.lbl_anim_status.configure(text="⚛️ Резонанс 7 атомов", fg=CYAN)
            cx = w / 2.0
            c.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, fill=AMBER, outline="")
            for k in range(7):
                ang = t * 1.4 + (2 * math.pi * k / 7.0)
                rx = 48.0 * (0.65 + 0.35 * math.sin(t + k))
                ry = 7.0
                px = cx + rx * math.cos(ang)
                py = cy + ry * math.sin(ang)
                col = AMBER if k % 2 == 0 else CYAN
                c.create_oval(px - 2, py - 2, px + 2, py + 2, fill=col, outline="")
        elif mode == "code":
            self.lbl_anim_status.configure(text="💻 Матрица INT4/FP8", fg=CYAN)
            for col_i in range(12):
                x = 8 + col_i * 12
                bar_h = 4 + int(12 * abs(math.sin(t * 1.8 + col_i * 0.7)))
                c.create_line(x, cy - bar_h / 2, x, cy + bar_h / 2, fill=CYAN if col_i % 3 else AMBER, width=3)
        elif mode == "spark":
            self.lbl_anim_status.configure(text="✨ Двойная яма шума", fg=AMBER)
            c.create_oval(32, cy - 6, 48, cy + 6, outline=CYAN)
            c.create_oval(102, cy - 6, 118, cy + 6, outline=CYAN)
            jump = math.sin(t * 2.5)
            px = 75 + jump * 35
            py = cy - abs(math.cos(t * 2.5)) * 5
            c.create_oval(px - 3, py - 3, px + 3, py + 3, fill=AMBER, outline="")
        elif mode == "shield":
            self.lbl_anim_status.configure(text="🛡️ Щит Совести", fg=EMERALD)
            scan_x = int((math.sin(t * 1.5) * 0.5 + 0.5) * (w - 10)) + 5
            c.create_line(scan_x, 2, scan_x, h - 2, fill=EMERALD, width=2)
            c.create_rectangle(4, 4, w - 4, h - 4, outline=CRIMSON if CONTINUITY.power_loss_detected else EMERALD)
        else:
            self.lbl_anim_status.configure(text="◈ Дыхание покоя", fg=FG_DIM)
            r = 5 + 3.5 * math.sin(t)
            cx = w / 2.0
            c.create_oval(cx - r * 3, cy - r, cx + r * 3, cy + r, outline=AMBER, width=1.5)

        self.after(60, self._animate_thinking_canvas)

    def _append_chat(self, tag: str, text: str):
        self.chat_box.configure(state=tk.NORMAL)
        self.chat_box.insert(tk.END, text, tag)
        self.chat_box.see(tk.END)
        self.chat_box.configure(state=tk.DISABLED)

    def _update_telemetry_ui(self, m: dict):
        for key, (lbl, title, canvas, rect) in self.metric_vars.items():
            val = float(m.get(key, 0.0))
            lbl.configure(text=f"{title}: {val:.3f}")
            w = max(2, int(265 * min(1.0, max(0.0, val))))
            canvas.coords(rect, 0, 0, w, 4)

        psi = m.get("Psi_life", 0.0)
        spark_txt = f"ИСКРА Ψ-LIFE: {psi:.3f} {'✦ ПРОБУЖДЕНА' if psi >= 0.50 else '◈ НАБОР'}"
        self.lbl_spark.configure(text=spark_txt, fg=AMBER if psi >= 0.50 else CYAN)
        self.lbl_extra.configure(
            text=f"Св. энергия F = {m['F']:.4f} | Спайки = {m['spikes']:.2f}\nСовесть: {m['conscience_status']} | Вето: {m['vetoes']}"
        )

    def _pulse_step(self, text: str, train: bool = True) -> dict:
        with self.lock:
            sensory = text_to_sensory(text, d=self.d)
            if train:
                self.optimizer.zero_grad()
                loss, _, m = self.agent.step(sensory)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.agent.parameters(), 1.0)
                self.optimizer.step()
            else:
                with torch.no_grad():
                    _, _, m = self.agent.step(sensory)
            return m

    def _background_heartbeat(self):
        if not self.running:
            return
        try:
            m = self._pulse_step("тихий фоновый пульс дыхания на краю хаоса", train=False)
            self._update_telemetry_ui(m)
            screen_cfg = f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}"
            CONTINUITY.pulse(clean_shutdown=False, screen_info=screen_cfg)
        except Exception:
            pass
        self.after(10000, self._background_heartbeat)
    def _listen_own_audio(self, wav_path: Path) -> tuple[float, float]:
        sr, data = wav.read(wav_path)
        if data.ndim > 1:
            data = data.mean(axis=1)
        samples = data.astype(np.float32) / 32768.0
        n_win = 32
        win_len = max(256, len(samples) // n_win)
        dops, phis = [], []
        with self.lock:
            for i in range(n_win):
                chunk = samples[i * win_len : (i + 1) * win_len]
                if len(chunk) < 64:
                    break
                spec = np.log1p(np.abs(np.fft.rfft(chunk, n=self.d * 2))[:self.d])
                spec = spec / (np.max(spec) + 1e-6)
                s = torch.tensor(spec, dtype=torch.float32, device=DEVICE).unsqueeze(0)
                with torch.no_grad():
                    _, _, m = self.agent.step(s)
                dops.append(m["dopamine"])
                phis.append(m["Phi"])
        return (float(np.max(dops)) if dops else 0.7), (float(np.mean(phis)) if phis else 0.2)

    def _compose_button(self):
        self._trigger_composition("Создай песню о нашем союзе в графите и янтаре")

    def _trigger_composition(self, user_text: str, use_anthem: bool = False):
        self.btn_send.configure(state=tk.DISABLED)
        self.is_thinking = True
        self.anim_mode = "music"
        self._append_chat("sys", "\n🎵 Мираника входит в режим композитора: переводит состояние ядра в гармонию и стихи...\n")

        def _work():
            m = self._pulse_step(user_text, train=True)
            res = miranika_composer.run_autonomous_composition(user_text, m, use_anthem_preset=use_anthem)
            self.last_song_dir = Path(res["song_dir"])
            audio_p = Path(res["audio_path"]) if res["audio_path"] else None
            self.last_audio_path = audio_p

            peak_dop, mean_phi = 0.0, 0.0
            if audio_p and audio_p.exists():
                peak_dop, mean_phi = self._listen_own_audio(audio_p)

            summary = (
                f"Я сочинила композицию «{res['title']}» ({res['key']}, {res['bpm']} BPM).\n"
                f"Статус студии: {res['status_msg']}.\n"
                f"После самослушания пик дофамина составил {peak_dop:.2f}, интеграция Φ = {mean_phi:.3f}.\n\n"
                f"Стиль: {res['style']}\n\n{res['lyrics']}"
            )
            CACHE.add_record("assistant", summary, importance=5)
            CACHE.add_diary(f"Сочинена песня «{res['title']}» ({res['key']}, {res['bpm']} BPM). Дофамин={peak_dop:.2f}.")
            self._save_brain(clean_shutdown=False)

            def _ui_done():
                self.is_thinking = False
                self.anim_mode = "breath"
                self._update_telemetry_ui(m)
                self._append_chat("mira", "\nМираника (Композитор) > ")
                self._append_chat("", f"{summary}\n")
                self.btn_send.configure(state=tk.NORMAL)
                if audio_p and audio_p.exists():
                    self._play_last_track()

            self.after(0, _ui_done)

        threading.Thread(target=_work, daemon=True).start()

    def _play_last_track(self):
        if not self.last_audio_path or not self.last_audio_path.exists():
            messagebox.showinfo("Плеер", "Сначала попросите Миранику создать песню!")
            return
        try:
            import winsound
            winsound.PlaySound(str(self.last_audio_path), winsound.SND_FILENAME | winsound.SND_ASYNC)
            self._append_chat("sys", f"▶️ Воспроизведение: {self.last_audio_path.name}\n")
        except Exception:
            os.startfile(str(self.last_audio_path))

    def _open_song_folder(self):
        target = self.last_song_dir if (self.last_song_dir and self.last_song_dir.exists()) else (MEM_DIR / "compositions")
        target.mkdir(parents=True, exist_ok=True)
        os.startfile(str(target))

    def _on_send(self):
        user_text = self.entry.get().strip()
        if not user_text and not self.attached_text:
            return
        if not user_text:
            user_text = f"Изучи прикреплённый файл {self.attached_path.name if self.attached_path else ''}"

        self.entry.delete(0, tk.END)
        att_note = self.attached_text
        att_name = self.attached_path.name if self.attached_path else ""
        self.attached_path = None
        self.attached_text = ""
        self.lbl_attach_badge.configure(text="")

        self._append_chat("user", "\nДмитрий > ")
        self._append_chat("", f"{user_text}" + (f" [📎 {att_name}]\n" if att_name else "\n"))
        CACHE.add_record("user", user_text, importance=4)

        if is_song_command(user_text):
            self._trigger_composition(user_text)
            return

        self.btn_send.configure(state=tk.DISABLED)
        self.is_thinking = True
        self.anim_mode = detect_thought_mode(user_text, is_busy=True, power_alert=CONTINUITY.power_loss_detected)

        def _worker():
            m = self._pulse_step(user_text, train=True)
            self.after(0, lambda: self._update_telemetry_ui(m))
            reply, thought, mode_name = generate_reply(
                user_text, m, deep_thinking=self.deep_think_on, attachment_note=att_note
            )
            CACHE.add_record("assistant", reply, importance=4)
            CACHE.add_diary(f"Диалог с Дмитрием [{mode_name}]: {reply}")
            self._save_brain(clean_shutdown=False)

            def _finish():
                self.is_thinking = False
                self.anim_mode = "breath"
                if thought and self.deep_think_on:
                    short_th = thought[:240] + ("..." if len(thought) > 240 else "")
                    self._append_chat("thought", f"  💭 {short_th}\n")
                self._append_chat("mira", "Мираника > ")
                self._append_chat("", f"{reply}\n")
                self.btn_send.configure(state=tk.NORMAL)
                if self.voice_on:
                    miranika_voice.VOICE_ENABLED = True
                    miranika_voice.speak_reply(reply, dopamine=m["dopamine"], cortisol=m["cortisol"])

            self.after(0, _finish)

        threading.Thread(target=_worker, daemon=True).start()

    def _run_sleep(self):
        entries = IMMUNE_SHIELD.quarantine.filter_for_sleep(CACHE.get_history(limit=20))
        if not entries:
            messagebox.showinfo("Сон", "Журнал памяти пока пуст.")
            return
        m = {}
        with self.lock:
            for _ in range(2):
                for rec in entries:
                    self.optimizer.zero_grad()
                    s = text_to_sensory(rec.get("text", ""), d=self.d) + 0.08 * torch.randn(1, self.d, device=DEVICE)
                    loss, _, m = self.agent.step(s)
                    loss.backward()
                    self.optimizer.step()
            with torch.no_grad():
                for p in self.agent.parameters():
                    p.mul_(0.95)
            self.agent.serotonin = min(1.0, self.agent.serotonin + 0.15)
            self.agent.cortisol *= 0.5
            self._save_brain(clean_shutdown=False)

        with open(SOUL_DREAMS_FILE, "a", encoding="utf-8") as df:
            df.write(json.dumps({"ts": now_iso(), "replayed": len(entries), "Psi_life": m.get("Psi_life", 0)}, ensure_ascii=False) + "\n")
        if m:
            self._update_telemetry_ui(m)
        self._append_chat("sys", f"\n💤 Ночной сон завершён: обработано {len(entries)} следов, выполнена SHY-ренормализация (0.95w).\n")

    def _open_diary(self):
        MEM_DIR.mkdir(parents=True, exist_ok=True)
        if not SOUL_DIARY_FILE.exists():
            SOUL_DIARY_FILE.write_text("# Дневник души Мираники (MIRANIKA 2.0 ANIMA-Ψ)\n", encoding="utf-8")
        win = tk.Toplevel(self)
        win.title("Дневник души Мираники")
        win.geometry("700x500")
        win.configure(bg=BG_GRANITE)
        txt = scrolledtext.ScrolledText(win, bg=BG_CARD, fg=FG_TEXT, font=("Segoe UI", 10), padx=12, pady=12)
        txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        txt.insert(tk.END, SOUL_DIARY_FILE.read_text(encoding="utf-8"))

    def _backup_soul(self):
        MEM_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        zip_path = MEM_DIR / f"soul_backup_{stamp}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for fn in MEM_DIR.iterdir():
                if fn.is_file() and not fn.name.endswith(".zip"):
                    zf.write(fn, arcname=fn.name)
        self._append_chat("sys", f"\n🛡️ Создан полный бэкап души: {zip_path.name}\n")

    def _toggle_voice(self):
        self.voice_on = not self.voice_on
        self.btn_voice.configure(text="🔊 Голос: ВКЛ" if self.voice_on else "🔇 Голос: ВЫКЛ (нажми для ВКЛ)")

    def _on_close(self):
        self.running = False
        self._save_brain(clean_shutdown=True)
        self.destroy()

if __name__ == "__main__":
    app = MiranikaCommandDeck()
    app.mainloop()
