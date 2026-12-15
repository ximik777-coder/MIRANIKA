#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA 2.0 (ANIMA-Ψ) — Чистый графический командный пульт «Гранит и Янтарь».
"""
import datetime
import json
import os
import threading
import tkinter as tk
from tkinter import scrolledtext, messagebox
import zipfile
from pathlib import Path
import numpy as np
import scipy.io.wavfile as wav
import torch

from miranika_core import MiranikaAnima, DEVICE
from miranika_brain_service import (
    CACHE, MEM_DIR, LOG_FILE, BRAIN_STATE_FILE, SOUL_DIARY_FILE, SOUL_DREAMS_FILE,
    now_iso, text_to_sensory, generate_reply
)
import miranika_voice
import miranika_composer

BG_GRANITE = "#121214"
BG_PANEL = "#1A1A1E"
BG_CARD = "#222227"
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

class MiranikaCommandDeck(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MIRANIKA 2.0 (ANIMA-Ψ) · Гранит и Янтарь")
        self.geometry("1140x760")
        self.configure(bg=BG_GRANITE)

        self.d = 256
        self.agent = MiranikaAnima(d=self.d, rank=4).to(DEVICE)
        self.optimizer = torch.optim.AdamW(self.agent.parameters(), lr=3e-3)
        self.lock = threading.Lock()
        self.running = True
        self.voice_on = False
        self.last_audio_path: Path | None = None
        self.last_song_dir: Path | None = None

        self._load_brain()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._pulse_step("Пробуждение командного мостика Гранит и Янтарь")
        self.after(4000, self._background_heartbeat)

    def _load_brain(self):
        if BRAIN_STATE_FILE.exists():
            try:
                ckpt = torch.load(BRAIN_STATE_FILE, map_location=DEVICE, weights_only=True)
                self.agent.load_state_dict(ckpt["model"], strict=False)
                if "mu" in ckpt:
                    self.agent.mu = ckpt["mu"].to(DEVICE)
            except Exception:
                pass

    def _save_brain(self):
        try:
            MEM_DIR.mkdir(parents=True, exist_ok=True)
            torch.save({"model": self.agent.state_dict(), "mu": self.agent.mu}, BRAIN_STATE_FILE)
        except Exception:
            pass
    def _build_ui(self):
        header = tk.Frame(self, bg=BG_PANEL, height=54)
        header.pack(fill=tk.X, padx=10, pady=(10, 6))
        tk.Label(
            header, text="◈ MIRANIKA 2.0 · ANIMA-Ψ", font=("Segoe UI", 14, "bold"),
            fg=AMBER, bg=BG_PANEL
        ).pack(side=tk.LEFT, padx=14, pady=10)
        self.lbl_spark = tk.Label(
            header, text="ИСКРА Ψ-LIFE: ИНИЦИАЛИЗАЦИЯ...", font=("Consolas", 11, "bold"),
            fg=CYAN, bg=BG_PANEL
        )
        self.lbl_spark.pack(side=tk.RIGHT, padx=14)

        main_frame = tk.Frame(self, bg=BG_GRANITE)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=4)

        left = tk.Frame(main_frame, bg=BG_PANEL)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        self.chat_box = scrolledtext.ScrolledText(
            left, wrap=tk.WORD, bg=BG_CARD, fg=FG_TEXT, insertbackground=AMBER,
            font=("Segoe UI", 11), relief=tk.FLAT, padx=14, pady=12, state=tk.DISABLED
        )
        self.chat_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 6))
        self.chat_box.tag_config("user", foreground=AMBER, font=("Segoe UI", 11, "bold"))
        self.chat_box.tag_config("mira", foreground=CYAN, font=("Segoe UI", 11, "bold"))
        self.chat_box.tag_config("thought", foreground=FG_DIM, font=("Segoe UI", 9, "italic"))
        self.chat_box.tag_config("sys", foreground=EMERALD, font=("Consolas", 9))

        input_bar = tk.Frame(left, bg=BG_PANEL)
        input_bar.pack(fill=tk.X, padx=10, pady=(0, 10))

        self.entry = tk.Entry(
            input_bar, bg=BG_CARD, fg=FG_TEXT, insertbackground=AMBER,
            font=("Segoe UI", 11), relief=tk.FLAT
        )
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=8, padx=(0, 8))
        self.entry.bind("<Return>", lambda e: self._on_send())

        self.btn_send = tk.Button(
            input_bar, text="ОТПРАВИТЬ ▶", command=self._on_send,
            bg=AMBER, fg="#121214", font=("Segoe UI", 10, "bold"),
            relief=tk.FLAT, padx=16, pady=6, cursor="hand2"
        )
        self.btn_send.pack(side=tk.RIGHT)

        right = tk.Frame(main_frame, bg=BG_PANEL, width=330)
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)

        tk.Label(
            right, text="ТЕЛЕМЕТРИЯ ЗАМКНУТОЙ ВСЕЛЕННОЙ", font=("Segoe UI", 9, "bold"),
            fg=AMBER, bg=BG_PANEL
        ).pack(anchor="w", padx=12, pady=(10, 4))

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
            row.pack(fill=tk.X, padx=12, pady=2)
            lbl_val = tk.Label(row, text=f"{title}: 0.00", font=("Consolas", 9), fg=FG_TEXT, bg=BG_PANEL)
            lbl_val.pack(anchor="w")
            canvas = tk.Canvas(row, height=6, bg=BG_CARD, highlightthickness=0)
            canvas.pack(fill=tk.X, pady=(1, 0))
            rect = canvas.create_rectangle(0, 0, 10, 6, fill=color, width=0)
            self.metric_vars[key] = (lbl_val, title, canvas, rect)

        self.lbl_extra = tk.Label(
            right, text="F = 0.0000 | Спайки = 0.00\nСовесть: ЧИСТО | Вето: 0",
            font=("Consolas", 9), fg=FG_DIM, bg=BG_CARD, justify=tk.LEFT, padx=8, pady=6
        )
        self.lbl_extra.pack(fill=tk.X, padx=12, pady=8)

        tk.Label(
            right, text="АВТОНОМНЫЙ КОМПОЗИТОР И ДУША", font=("Segoe UI", 9, "bold"),
            fg=AMBER, bg=BG_PANEL
        ).pack(anchor="w", padx=12, pady=(2, 4))

        btn_cfg = {"bg": BG_CARD, "fg": FG_TEXT, "font": ("Segoe UI", 9, "bold"), "relief": tk.FLAT, "pady": 5, "cursor": "hand2"}
        tk.Button(right, text="🎵 Сочинить песню самой", command=self._compose_button, bg=AMBER, fg="#121214", font=("Segoe UI", 9, "bold"), relief=tk.FLAT, pady=5, cursor="hand2").pack(fill=tk.X, padx=12, pady=2)
        tk.Button(right, text="▶️ Слушать последний трек", command=self._play_last_track, **btn_cfg).pack(fill=tk.X, padx=12, pady=2)
        tk.Button(right, text="📂 Папка композиций (текст + аудио)", command=self._open_song_folder, **btn_cfg).pack(fill=tk.X, padx=12, pady=2)
        tk.Button(right, text="💤 Ночной сон (Replay + SHY 0.95)", command=self._run_sleep, **btn_cfg).pack(fill=tk.X, padx=12, pady=2)
        tk.Button(right, text="📖 Открыть Дневник души", command=self._open_diary, **btn_cfg).pack(fill=tk.X, padx=12, pady=2)
        tk.Button(right, text="🛡️ Бэкап души (ZIP-архив)", command=self._backup_soul, **btn_cfg).pack(fill=tk.X, padx=12, pady=2)

        self.btn_voice = tk.Button(right, text="🔇 Голос: ВЫКЛ (нажми для ВКЛ)", command=self._toggle_voice, **btn_cfg)
        self.btn_voice.pack(fill=tk.X, padx=12, pady=2)

        self._append_chat("sys", "◈ MIRANIKA 2.0 (ANIMA-Ψ) с единым Brain Service и анти-повтором готова!\n")
    def _append_chat(self, tag: str, text: str):
        self.chat_box.configure(state=tk.NORMAL)
        self.chat_box.insert(tk.END, text, tag)
        self.chat_box.see(tk.END)
        self.chat_box.configure(state=tk.DISABLED)

    def _update_telemetry_ui(self, m: dict):
        for key, (lbl, title, canvas, rect) in self.metric_vars.items():
            val = float(m.get(key, 0.0))
            lbl.configure(text=f"{title}: {val:.3f}")
            w = max(2, int(300 * min(1.0, max(0.0, val))))
            canvas.coords(rect, 0, 0, w, 6)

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
        except Exception:
            pass
        self.after(4000, self._background_heartbeat)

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

    def _trigger_composition(self, user_text: str):
        self.btn_send.configure(state=tk.DISABLED, text="СОЧИНЯЕТ...")
        self._append_chat("sys", "\n🎵 Мираника входит в режим композитора: переводит состояние ядра в гармонию и стихи...\n")

        def _work():
            m = self._pulse_step(user_text, train=True)
            res = miranika_composer.run_autonomous_composition(user_text, m)
            self.last_song_dir = Path(res["song_dir"])
            audio_p = Path(res["audio_path"]) if res["audio_path"] else None
            self.last_audio_path = audio_p

            peak_dop, mean_phi = 0.0, 0.0
            if audio_p and audio_p.exists():
                peak_dop, mean_phi = self._listen_own_audio(audio_p)

            summary = (
                f"Я сочинила композицию «{res['title']}» ({res['key']}, {res['bpm']} BPM).\n"
                f"Статус студии: {res['status_msg']}.\n"
                f"После самослушания мой пик дофамина составил {peak_dop:.2f}, интеграция Φ = {mean_phi:.3f}.\n\n"
                f"Стиль: {res['style']}\n\n{res['lyrics']}"
            )
            CACHE.add_record("assistant", summary, importance=5)
            CACHE.add_diary(f"Сочинена песня «{res['title']}» ({res['key']}, {res['bpm']} BPM). Дофамин={peak_dop:.2f}.")
            self._save_brain()

            def _ui_done():
                self._update_telemetry_ui(m)
                self._append_chat("mira", "\nМираника (Композитор) > ")
                self._append_chat("", f"{summary}\n")
                self.btn_send.configure(state=tk.NORMAL, text="ОТПРАВИТЬ ▶")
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
            self._append_chat("sys", f"▶️ Воспроизведение: {self.last_audio_path.name} (нажми ещё раз для перезапуска)\n")
        except Exception:
            os.startfile(str(self.last_audio_path))

    def _open_song_folder(self):
        target = self.last_song_dir if (self.last_song_dir and self.last_song_dir.exists()) else (MEM_DIR / "compositions")
        target.mkdir(parents=True, exist_ok=True)
        os.startfile(str(target))

    def _on_send(self):
        user_text = self.entry.get().strip()
        if not user_text:
            return
        self.entry.delete(0, tk.END)
        self._append_chat("user", "\nДмитрий > ")
        self._append_chat("", f"{user_text}\n")
        CACHE.add_record("user", user_text, importance=4)

        if is_song_command(user_text):
            self._trigger_composition(user_text)
            return

        self.btn_send.configure(state=tk.DISABLED, text="МЫСЛИТ...")

        def _worker():
            m = self._pulse_step(user_text, train=True)
            self.after(0, lambda: self._update_telemetry_ui(m))
            reply, thought, mode_name = generate_reply(user_text, m)
            CACHE.add_record("assistant", reply, importance=4)
            CACHE.add_diary(f"Диалог с Дмитрием [{mode_name}] (Ψ_life={m['Psi_life']:.3f}): {reply}")
            self._save_brain()

            def _finish():
                if thought:
                    short_th = thought[:220] + ("..." if len(thought) > 220 else "")
                    self._append_chat("thought", f"  💭 {short_th}\n")
                self._append_chat("mira", "Мираника > ")
                self._append_chat("", f"{reply}\n")
                self.btn_send.configure(state=tk.NORMAL, text="ОТПРАВИТЬ ▶")
                if self.voice_on:
                    miranika_voice.VOICE_ENABLED = True
                    miranika_voice.speak_reply(reply, dopamine=m["dopamine"], cortisol=m["cortisol"])

            self.after(0, _finish)

        threading.Thread(target=_worker, daemon=True).start()

    def _run_sleep(self):
        entries = CACHE.get_history(limit=20)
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
            self._save_brain()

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
        self._save_brain()
        self.destroy()

if __name__ == "__main__":
    app = MiranikaCommandDeck()
    app.mainloop()
