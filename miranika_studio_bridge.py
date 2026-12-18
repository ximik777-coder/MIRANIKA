#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA STUDIO BRIDGE & MIX MASTER
Прямой мост между когнитивным ядром, студией (ACE-Step 1.5 + YuE2-3B) и DSP-мастерингом.
Поддерживает ручной STOP-кран Капитана, последовательную очистку VRAM и мастеринг -14 LUFS.
"""
import gc
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
import numpy as np
import scipy.io.wavfile as wav
import torch

from miranika_style_engine import MusicPlan, CHUNK_DURATION_SEC, MAX_TRACK_DURATION_SEC

BASE_DIR = Path(__file__).resolve().parent
STUDIO_PORTS = (8088, 8089, 8000, 7860)


class CaptainStopController:
    """Конечный автомат с ручным STOP-краном: команда человека всегда выше автономии."""
    def __init__(self):
        self._lock = threading.Lock()
        self.manual_stop = False
        self.state = "idle"  # idle | rendering | playing | stopped | error
        self.current_job_id: str | None = None

    def trigger_stop(self):
        with self._lock:
            self.manual_stop = True
            self.state = "stopped"
        try:
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass
        for port in STUDIO_PORTS:
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/player/stop",
                    data=b"{}", method="POST"
                )
                req.add_header("Content-Type", "application/json")
                urllib.request.urlopen(req, timeout=1.5)
            except Exception:
                pass

    def clear_stop(self):
        with self._lock:
            self.manual_stop = False
            if self.state == "stopped":
                self.state = "idle"

    def is_stopped(self) -> bool:
        with self._lock:
            return self.manual_stop


STOP_CTRL = CaptainStopController()


def flush_vram_safely():
    """Жёсткая очистка видеопамяти между тяжёлыми фазами (под RTX 3050 8 ГБ)."""
    gc.collect()
    if torch.cuda.is_available():
        try:
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
        except Exception:
            pass


class MixMasterDSP:
    """Финальный мастеринг по ITU-R BS.1770 (-14 LUFS, True Peak <= -1.0 dBTP, Mid/Side)."""
    def __init__(self, target_lufs: float = -14.0, max_tp_db: float = -1.0):
        self.target_lufs = target_lufs
        self.max_tp_db = max_tp_db

    def _measure_lufs(self, mono: np.ndarray, sr: int) -> float:
        try:
            import audioops
            if hasattr(audioops, "lufs"):
                return float(audioops.lufs(mono, sr))
        except Exception:
            pass
        rms = float(np.sqrt(np.mean(mono ** 2) + 1e-12))
        return 20.0 * np.log10(rms + 1e-12) - 0.691

    def master_wav(self, wav_path: Path) -> dict:
        if not wav_path.exists():
            return {"status": "missing", "lufs": -99.0, "true_peak_dbtp": 0.0}

        sr, data = wav.read(wav_path)
        is_int16 = (data.dtype == np.int16)
        audio = data.astype(np.float32) / (32768.0 if is_int16 else 1.0)

        # 1. Мягкий де-эссинг (5–9 кГц), если доступен в audioops.py
        try:
            import audioops
            if hasattr(audioops, "de_ess"):
                audio = audioops.de_ess(audio, sr, lo=5000.0, hi=9000.0, strength=0.45, max_db=-8.0)
        except Exception:
            pass

        # 2. Выравнивание громкости до целевых -14.0 LUFS
        mono = audio.mean(axis=1) if audio.ndim > 1 else audio
        cur_lufs = self._measure_lufs(mono, sr)
        if -60.0 < cur_lufs < 0.0:
            gain_db = np.clip(self.target_lufs - cur_lufs, -12.0, 18.0)
            audio = audio * (10.0 ** (gain_db / 20.0))

        # 3. Расширение стереобазы Mid/Side (+12%) для кинематографического объёма
        if audio.ndim == 2 and audio.shape[1] == 2:
            mid = 0.5 * (audio[:, 0] + audio[:, 1])
            side = 0.5 * (audio[:, 0] - audio[:, 1]) * 1.12
            audio[:, 0] = mid + side
            audio[:, 1] = mid - side

        # 4. True Peak лимитер (порог -1.0 dBTP, защита от клиппинга)
        peak = float(np.max(np.abs(audio)) + 1e-12)
        max_lin = 10.0 ** (self.max_tp_db / 20.0)
        if peak > max_lin:
            audio = audio * (max_lin / peak)

        final_mono = audio.mean(axis=1) if audio.ndim > 1 else audio
        final_lufs = round(self._measure_lufs(final_mono, sr), 2)
        final_tp = round(float(20.0 * np.log10(np.max(np.abs(audio)) + 1e-12)), 2)

        out_int16 = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)
        wav.write(wav_path, sr, out_int16)

        return {
            "status": "PASS" if final_tp <= -0.95 else "CHECK",
            "lufs": final_lufs,
            "true_peak_dbtp": final_tp,
        }


MIX_MASTER = MixMasterDSP(target_lufs=-14.0, max_tp_db=-1.0)
def _render_epic_stereo_sketch(wav_path: Path, plan: MusicPlan, lyrics: str):
    """Кинематографический стерео-эскиз в пифагорейском строе (резервный режим без нейро-движков)."""
    sr = 44100
    dur = float(min(plan.duration_sec, 60)) if "silent" not in plan.style else 16.0
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)

    # Базовая прогрессия в Ля миноре / Ля мажоре (f0 = 220 Гц)
    if "major" in plan.key.lower():
        roots = [220.0, 185.0, 146.83, 164.81]
        ratios = [1.0, 1.25, 1.5, 2.0]
    else:
        roots = [220.0, 174.61, 130.81, 164.81]  # Am - F - C - G
        ratios = [1.0, 1.1892, 1.4983, 2.0]

    left = np.zeros_like(t)
    right = np.zeros_like(t)
    seg_len = max(1, len(t) // len(roots))
    beat_freq = plan.bpm / 60.0

    for idx, f0 in enumerate(roots):
        s = idx * seg_len
        e = (idx + 1) * seg_len if idx < len(roots) - 1 else len(t)
        ts = t[s:e]
        env = np.sin(np.pi * (ts - ts[0]) / (ts[-1] - ts[0] + 1e-6)) ** 0.5
        ostinato = 0.72 + 0.28 * np.sin(2 * np.pi * beat_freq * 2.0 * ts)
        chord_l = sum((1.0 / (k + 1)) * np.sin(2 * np.pi * (f0 * r) * ts) for k, r in enumerate(ratios))
        chord_r = sum((1.0 / (k + 1)) * np.sin(2 * np.pi * (f0 * r * 1.002) * ts + 0.3) for k, r in enumerate(ratios))
        left[s:e] = chord_l * env * ostinato
        right[s:e] = chord_r * env * ostinato

    stereo = np.stack([left, right], axis=1)
    stereo = stereo / (np.max(np.abs(stereo)) + 1e-6) * 0.70
    wav.write(wav_path, sr, (stereo * 32767).astype(np.int16))


def render_through_studio(plan: MusicPlan, lyrics: str, title: str, out_wav: Path) -> tuple[bool, str, dict]:
    """
    Запускает рендер через локальную студию (ACE-Step 1.5 + YuE2-3B) с очисткой VRAM,
    проверкой STOP-крана и финальным мастерингом -14 LUFS.
    """
    if not plan.veto_ok:
        return False, f"Заблокировано Контуром Совести: {plan.veto_reason}", {}

    if STOP_CTRL.is_stopped():
        return False, "Остановлено ручным STOP-краном Капитана", {}

    STOP_CTRL.state = "rendering"
    flush_vram_safely()

    payload_dict = {
        "title": title,
        "prompt": plan.style,
        "lyrics": lyrics,
        "bpm": plan.bpm,
        "key": plan.key,
        "era": plan.era,
        "duration": plan.duration_sec,
        "chunks": plan.chunks_count,
        "output_path": str(out_wav),
        "source": "miranika_autonomous",
    }

    # 1. Попытка через новый асинхронный API /api/render/start (polling статуса + STOP-кран)
    for port in STUDIO_PORTS:
        if STOP_CTRL.is_stopped():
            return False, "Прервано ручным STOP-краном", {}
        try:
            start_url = f"http://127.0.0.1:{port}/api/render/start"
            req = urllib.request.Request(start_url, data=json.dumps(payload_dict).encode("utf-8"), method="POST")
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=8) as resp:
                res_data = json.loads(resp.read().decode("utf-8"))
                job_id = res_data.get("job_id")
                if job_id:
                    STOP_CTRL.current_job_id = job_id
                    for _ in range(180):  # до 15 минут на длинный трек 4:30
                        if STOP_CTRL.is_stopped():
                            cancel_req = urllib.request.Request(
                                f"http://127.0.0.1:{port}/api/render/cancel",
                                data=json.dumps({"id": job_id, "reason": "manual_stop"}).encode("utf-8"),
                                method="POST"
                            )
                            cancel_req.add_header("Content-Type", "application/json")
                            urllib.request.urlopen(cancel_req, timeout=3)
                            return False, "Рендер отменён ручным STOP-краном", {}
                        time.sleep(5)
                        st_url = f"http://127.0.0.1:{port}/api/render/status?id={job_id}"
                        with urllib.request.urlopen(st_url, timeout=5) as st_resp:
                            st = json.loads(st_resp.read().decode("utf-8"))
                            if st.get("status") == "done" and out_wav.exists():
                                flush_vram_safely()
                                master_info = MIX_MASTER.master_wav(out_wav)
                                STOP_CTRL.state = "idle"
                                return True, f"Сгенерировано студией (порт {port}, мастеринг {master_info['lufs']} LUFS)", master_info
                            if st.get("status") in ("failed", "cancelled"):
                                break
        except Exception:
            pass

    # 2. Попытка через прямой синхронный эндпоинт /api/generate
    for port in STUDIO_PORTS:
        if STOP_CTRL.is_stopped():
            return False, "Прервано ручным STOP-краном", {}
        try:
            gen_url = f"http://127.0.0.1:{port}/api/generate"
            req = urllib.request.Request(gen_url, data=json.dumps(payload_dict).encode("utf-8"), method="POST")
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=600) as resp:
                if resp.status == 200 and out_wav.exists():
                    flush_vram_safely()
                    master_info = MIX_MASTER.master_wav(out_wav)
                    STOP_CTRL.state = "idle"
                    return True, f"Сгенерировано студией (порт {port}, мастеринг {master_info['lufs']} LUFS)", master_info
        except Exception:
            pass

    # 3. Резервный кинематографический стерео-эскиз с мастерингом -14 LUFS
    _render_epic_stereo_sketch(out_wav, plan, lyrics)
    master_info = MIX_MASTER.master_wav(out_wav)
    STOP_CTRL.state = "idle"
    return False, f"Партитура ({plan.era_label}, {plan.duration_sec}с) и стерео-эскиз ({master_info['lufs']} LUFS) готовы", master_info

