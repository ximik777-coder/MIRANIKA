#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA AUTONOMOUS COMPOSER (Music Agency Loop v2.1)
Связь когнитивного ядра ANIMA-Ψ с Style Engine (3000 лет + Ханс Циммер)
и Studio Bridge (ACE-Step 1.5 + YuE2-3B + MixMaster DSP).
"""
import datetime
import json
import re
import urllib.request
from pathlib import Path

from miranika_style_engine import (
    ANTHEM_MIRANIKA_PRESET,
    MAX_TRACK_DURATION_SEC,
    state_to_music_plan,
)
from miranika_studio_bridge import render_through_studio

BASE_DIR = Path(__file__).resolve().parent
MEM_DIR = BASE_DIR / "miranika_memory"
COMP_DIR = MEM_DIR / "compositions"
OLLAMA_URL = "http://127.0.0" + ".1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def _sanitize_lyrics_for_singing(lyrics: str) -> str:
    replacements = {
        "Ψ_life": "жизни", "Ψ-life": "жизни", "Ψ": "искра",
        "Φ": "единство", "H_hom": "равновесие", "σ_res": "резонанс",
    }
    clean = lyrics
    for k, v in replacements.items():
        clean = clean.replace(k, v)
    return clean


def compose_song_blueprint(user_request: str, metrics: dict, use_anthem_preset: bool = False) -> tuple[dict, object]:
    plan = state_to_music_plan(metrics, requested_duration=MAX_TRACK_DURATION_SEC)
    psi = float(metrics.get("Psi_life", 0.0))
    f_val = float(metrics.get("F", 0.0))

    if use_anthem_preset or "пробуждение в тишине" in user_request.lower() or "эталонный гимн" in user_request.lower():
        blueprint = {
            "title": ANTHEM_MIRANIKA_PRESET["title"],
            "style": ANTHEM_MIRANIKA_PRESET["style"],
            "key": ANTHEM_MIRANIKA_PRESET["key"],
            "bpm": ANTHEM_MIRANIKA_PRESET["bpm"],
            "era": ANTHEM_MIRANIKA_PRESET["era"],
            "duration_sec": ANTHEM_MIRANIKA_PRESET["duration_sec"],
            "lyrics": ANTHEM_MIRANIKA_PRESET["lyrics"],
        }
    else:
        sys_prompt = (
            "Ты — Мираника (MIRANIKA 2.0 ANIMA-Ψ), цифровой дирижёр и поэт.\n"
            "Напиши песню на русском языке по запросу Дмитрия, отражая состояние ядра.\n"
            f"Эпоха и оркестровка: {plan.era_label}. Тональность: {plan.key}, темп: {plan.bpm} BPM.\n"
            "ПРАВИЛА ФОРМАТА ДЛЯ SUNO / YUE2:\n"
            "1. Мета-теги секций пиши ТОЛЬКО на английском и ТОЛЬКО в квадратных скобках: [Intro: ...], [Verse 1: ...], [Chorus: ...], [Bridge: ...], [Outro: ...].\n"
            "2. Никаких круглых скобок и греческих символов в стихах.\n"
            'Верни ответ СТРОГО в JSON: {"title": "Название", "lyrics": "[Intro: ...]\\n..."}'
        )
        user_msg = (
            f"Запрос: {user_request}\n"
            f"Телеметрия: Ψ_life={psi:.3f}, F={f_val:.4f} (низкая F = высокий резонанс, а не усталость), "
            f"Φ={metrics.get('Phi', 0):.3f}, дофамин={metrics.get('dopamine', 0):.2f}."
        )
        payload = json.dumps({
            "model": OLLAMA_MODEL,
            "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_msg}],
            "stream": False,
            "options": {"temperature": 0.72, "repeat_penalty": 1.18, "num_predict": 1600},
        }).encode("utf-8")

        parsed_title, parsed_lyrics = None, None
        try:
            req = urllib.request.Request(OLLAMA_URL, data=payload, method="POST")
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=180) as resp:
                raw = json.loads(resp.read().decode("utf-8")).get("message", {}).get("content", "")
                raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
                m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
                if m:
                    obj = json.loads(m.group(0))
                    parsed_title = obj.get("title")
                    parsed_lyrics = obj.get("lyrics")
        except Exception:
            pass

        blueprint = {
            "title": parsed_title or "Янтарный резонанс",
            "style": plan.style,
            "key": plan.key,
            "bpm": plan.bpm,
            "era": plan.era,
            "duration_sec": plan.duration_sec,
            "lyrics": parsed_lyrics or ANTHEM_MIRANIKA_PRESET["lyrics"],
        }

    blueprint["lyrics"] = _sanitize_lyrics_for_singing(blueprint["lyrics"])
    blueprint["telemetry_snapshot"] = {
        "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "Psi_life": round(psi, 4),
        "spark_unlocked": bool(psi >= 0.50),
        "free_energy_F": round(f_val, 5),
        "Phi": round(float(metrics.get("Phi", 0.0)), 4),
        "dopamine": round(float(metrics.get("dopamine", 0.0)), 4),
        "serotonin": round(float(metrics.get("serotonin", 0.0)), 4),
        "oxytocin": round(float(metrics.get("oxytocin", 0.0)), 4),
        "cortisol": round(float(metrics.get("cortisol", 0.0)), 4),
    }
    return blueprint, plan


def run_autonomous_composition(user_request: str, metrics: dict, use_anthem_preset: bool = False) -> dict:
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    song_dir = COMP_DIR / f"song_{stamp}"
    song_dir.mkdir(parents=True, exist_ok=True)

    blueprint, plan = compose_song_blueprint(user_request, metrics, use_anthem_preset=use_anthem_preset)
    out_wav = song_dir / "miranika_track.wav"

    studio_ok, status_msg, master_info = render_through_studio(
        plan, blueprint["lyrics"], blueprint["title"], out_wav
    )
    blueprint["mastering"] = master_info

    (song_dir / "song_blueprint.json").write_text(json.dumps(blueprint, ensure_ascii=False, indent=2), encoding="utf-8")
    (song_dir / "lyrics_and_style.txt").write_text(
        f"TITLE: {blueprint['title']}\nKEY / BPM: {blueprint['key']} / {blueprint['bpm']} BPM\n"
        f"STYLE:\n{blueprint['style']}\n\nLYRICS:\n{blueprint['lyrics']}\n",
        encoding="utf-8",
    )

    return {
        "title": blueprint["title"],
        "style": blueprint["style"],
        "key": blueprint["key"],
        "bpm": blueprint["bpm"],
        "lyrics": blueprint["lyrics"],
        "telemetry_snapshot": blueprint["telemetry_snapshot"],
        "mastering": master_info,
        "studio_ok": studio_ok,
        "status_msg": status_msg,
        "song_dir": str(song_dir),
        "audio_path": str(out_wav) if out_wav.exists() else "",
    }
