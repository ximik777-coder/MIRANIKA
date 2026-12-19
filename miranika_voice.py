import huggingface_hub
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA VOICE ADAPTER v2.1 (Том 4: Вероника говорит в Ля мажоре)
Каскад движков: F5-TTS (Flow-Matching + Vocos, без металла) -> Silero v4_ru (fallback).
Мастеринг -14.0 LUFS / -1.0 dBTP -> мгновенный STOP-кран и вывод на Sound Blaster Z SE.
"""
import json
import os
import threading
import time
from pathlib import Path
import numpy as np
import scipy.io.wavfile as wav
import soundfile as sf
import torch

from adur_prosody import build_adur_contour, detect_profile, emotional_tempo_rate
from miranika_studio_bridge import MIX_MASTER, STOP_CTRL

NETWORK_ENABLED = False
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
VOICE_ENABLED = True

BASE_DIR = Path(__file__).resolve().parent
MEM_DIR = BASE_DIR / "miranika_memory"
CACHE_DIR = BASE_DIR / "miranika_voice_cache"
SILERO_PT = CACHE_DIR / "v4_ru.pt"
REF_WAV = CACHE_DIR / "miranika_ref_ru.wav"
VOICE_STATE_FILE = MEM_DIR / "miranika_voice_state.json"

REF_TEXT = "Привет, Капитан! Я рядом и внимательно слушаю тебя."

_F5_ENGINE = None
_SILERO_MODEL = None
_LOCK = threading.Lock()

def _get_local_silero():
    global _SILERO_MODEL
    if _SILERO_MODEL is not None:
        return _SILERO_MODEL
    imp = torch.package.PackageImporter(str(SILERO_PT))
    model = imp.load_pickle("tts_models", "model")
    model.to(torch.device("cpu"))
    _SILERO_MODEL = model
    return _SILERO_MODEL

def _ensure_ref_wav():
    if REF_WAV.exists() and REF_WAV.stat().st_size > 20000:
        return
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    m = _get_local_silero()
    audio_t = m.apply_tts(text=REF_TEXT, speaker="baya", sample_rate=24000, put_accent=True, put_yo=True)
    w = audio_t.detach().cpu().numpy().astype(np.float32)
    from scipy.signal import butter, filtfilt
    b, a = butter(4, 6500.0 / 12000.0)
    w = filtfilt(b, a, w).astype(np.float32)
    sf.write(str(REF_WAV), w, 24000)

def _get_f5():
    global _F5_ENGINE
    if _F5_ENGINE is not None:
        return _F5_ENGINE
    from f5_tts.api import F5TTS
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    ckpt=huggingface_hub.hf_hub_download("Misha24-10/F5-TTS_RUSSIAN", "F5TTS_v1_Base_v2/model_last_inference.safetensors"); vocab=huggingface_hub.hf_hub_download("Misha24-10/F5-TTS_RUSSIAN", "F5TTS_v1_Base/vocab.txt"); _F5_ENGINE = F5TTS(model="F5TTS_v1_Base", ckpt_file=ckpt, vocab_file=vocab, device=dev)
    return _F5_ENGINE

def stop_voice_now():
    STOP_CTRL.trigger_stop()
    try:
        import winsound
        winsound.PlaySound(None, winsound.SND_PURGE)
    except Exception:
        pass

def synthesize_adur_offline(
    text: str,
    dopamine: float = 0.75,
    cortisol: float = 0.12,
    psi_life: float = 0.90,
    conscience_ok: bool = True,
) -> dict:
    if not conscience_ok or STOP_CTRL.is_stopped():
        return {"ok": False, "reason": "veto_or_stop"}

    clean = text.strip()
    if not clean:
        return {"ok": False, "reason": "empty_text"}

    t0 = time.perf_counter()
    MEM_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    rate = emotional_tempo_rate(dopamine=dopamine, cortisol=cortisol)
    profile = detect_profile(clean, psi_life=psi_life, dopamine=dopamine)
    out_wav = CACHE_DIR / "last_miranika_reply.wav"
    engine_used = "f5_tts_v1_vocos"

    with _LOCK:
        try:
            _ensure_ref_wav()
            f5 = _get_f5()
            wav_arr, sr, _ = f5.infer(
                ref_file=str(REF_WAV),
                ref_text=REF_TEXT,
                gen_text=clean,
                speed=rate,
                remove_silence=True,
            )
            sf.write(str(out_wav), np.asarray(wav_arr, dtype=np.float32), int(sr))
            dur_s = len(wav_arr) / float(sr)
        except Exception as e:
            engine_used = f"silero_fallback ({type(e).__name__})"
            m = _get_local_silero()
            audio_t = m.apply_tts(text=clean, speaker="baya", sample_rate=24000, put_accent=True, put_yo=True)
            w = audio_t.detach().cpu().numpy().astype(np.float32)
            sf.write(str(out_wav), w, 24000)
            dur_s = len(w) / 24000.0

    contour, _ = build_adur_contour(profile, dur_s=dur_s, n=64)
    master_info = MIX_MASTER.master_wav(out_wav)
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    state = {
        "engine": engine_used,
        "profile_adur": profile,
        "tempo_rate": rate,
        "f0_min_hz": round(float(contour.min()), 2),
        "f0_max_hz": round(float(contour.max()), 2),
        "latency_ms": latency_ms,
        "mastering": master_info,
        "wav_path": str(out_wav),
    }
    VOICE_STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, **state}

def speak_reply(
    text: str,
    dopamine: float = 0.75,
    cortisol: float = 0.12,
    serotonin: float = 0.70,
    oxytocin: float = 0.75,
    psi_life: float = 0.90,
    blocking: bool = False,
):
    if not VOICE_ENABLED or STOP_CTRL.is_stopped():
        return

    def _run():
        res = synthesize_adur_offline(
            text=text,
            dopamine=dopamine,
            cortisol=cortisol,
            psi_life=psi_life,
            conscience_ok=True,
        )
        if not res.get("ok") or STOP_CTRL.is_stopped():
            return
        try:
            import winsound
            winsound.PlaySound(res["wav_path"], winsound.SND_FILENAME)
        except Exception:
            pass

    if blocking:
        _run()
    else:
        threading.Thread(target=_run, daemon=True).start()

if __name__ == "__main__":
    STOP_CTRL.clear_stop()
    phrase = (
        "Привет, Капитан! Теперь мой голос работает на нейросети Эф Пять Тэ Тэ Эс с вокодером Вокос. "
        "Металл полностью убран, звучание чистое и тёплое!"
    )
    info = synthesize_adur_offline(phrase, dopamine=0.82, cortisol=0.10, psi_life=0.91)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if info.get("ok"):
        import winsound
        winsound.PlaySound(info["wav_path"], winsound.SND_FILENAME)
