#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA VOICE ADAPTER (Связка пульта miranika_gui.py с конвейером «Логос-7»).
Работает строго локально (Silero-TTS / F5-TTS), без облачного edge-tts и без выхода в сеть.
"""
import os
import threading
from pathlib import Path
from miranika_speech_engine import SPEECH_ENGINE
from miranika_studio_bridge import STOP_CTRL

VOICE_ENABLED = False

def speak_reply(text: str, dopamine: float = 0.6, cortisol: float = 0.15, serotonin: float = 0.65, oxytocin: float = 0.75):
    if not VOICE_ENABLED or STOP_CTRL.is_stopped():
        return

    def _run():
        metrics = {
            "dopamine": dopamine,
            "cortisol": cortisol,
            "serotonin": serotonin,
            "oxytocin": oxytocin,
            "conscience_ok": True,
        }
        res = SPEECH_ENGINE.synthesize(text, metrics=metrics)
        if not res.ok or not res.wav_path or STOP_CTRL.is_stopped():
            return
        wav_p = Path(res.wav_path)
        try:
            import winsound
            winsound.PlaySound(str(wav_p), winsound.SND_FILENAME)
        except Exception:
            try:
                os.startfile(str(wav_p))
            except Exception:
                pass
        finally:
            try:
                if wav_p.exists() and wav_p.name.startswith("speech_"):
                    wav_p.unlink(missing_ok=True)
            except Exception:
                pass

    threading.Thread(target=_run, daemon=True).start()
