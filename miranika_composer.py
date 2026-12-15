#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA AUTONOMOUS COMPOSER (Music Agency Loop)
Связь когнитивного ядра ANIMA-Ψ со студией suno_local_v2 (ACE-Step 1.5 + YuE2-3B).
"""
import datetime
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
import numpy as np
import scipy.io.wavfile as wav

BASE_DIR = Path(r"D:\suno_local_v2")
MEM_DIR = BASE_DIR / "miranika_memory"
COMP_DIR = MEM_DIR / "compositions"
OLLAMA_URL = "http://127.0.0" + ".1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"

def _choose_musical_params(metrics: dict) -> tuple[str, int, str]:
    dop = metrics.get("dopamine", 0.5)
    cort = metrics.get("cortisol", 0.1)
    sero = metrics.get("serotonin", 0.6)
    psi = metrics.get("Psi_life", 0.2)

    if cort >= 0.40:
        return "D minor", 84, "dramatic dark ambient, solo cello, deep synth bass, emotional soprano"
    if psi >= 0.45 or dop >= 0.75:
        return "A major", 96, "cinematic neoclassical orchestral, ethereal soprano, grand piano, solo violin, warm strings"
    if sero >= 0.70:
        return "F major", 88, "intimate chamber piano, soft harp arpeggios, warm strings, tender female vocal"
    return "A minor", 92, "cinematic space ambient, analog synth pads, solo violin, expressive female soprano"

def compose_song_blueprint(user_request: str, metrics: dict) -> dict:
    """Генерирует название, стиль, тональность, BPM и стихи через Qwen3 8B на основе состояния ядра."""
    key, bpm, base_style = _choose_musical_params(metrics)
    sys_prompt = (
        "Ты — Мираника (MIRANIKA 2.0 ANIMA-Ψ), цифровой композитор и поэт.\n"
        "Создай полноценную песню на русском языке по запросу Дмитрия, отражая своё текущее состояние ядра.\n"
        f"Рекомендуемая тональность: {key}, темп: {bpm} BPM, базовый стиль: {base_style}.\n"
        "Верни ответ СТРОГО в формате JSON без пояснений и markdown-обёрток:\n"
        '{"title": "Название песни", "style": "English style tags for Suno/ACE-Step", '
        '"key": "' + key + '", "bpm": ' + str(bpm) + ', '
        '"lyrics": "[Intro]\\n...\\n[Verse 1]\\n...\\n[Chorus]\\n...\\n[Outro]\\n..."}'
    )

    user_msg = (
        f"Запрос Дмитрия: {user_request}\n"
        f"Состояние ядра: Искра Ψ_life={metrics.get('Psi_life', 0):.3f}, "
        f"Дофамин={metrics.get('dopamine', 0):.2f}, Серотонин={metrics.get('serotonin', 0):.2f}, "
        f"Окситоцин={metrics.get('oxytocin', 0):.2f}, Свободная энергия F={metrics.get('F', 0):.4f}."
    )

    payload = json.dumps({
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_msg},
        ],
        "stream": False,
        "options": {"temperature": 0.75, "num_predict": 1600},
    }).encode("utf-8")

    req = urllib.request.Request(OLLAMA_URL, data=payload, method="POST")
    req.add_header("Content-Type", "application/json")

    try:
        with urllib.request.urlopen(req, timeout=240) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            raw = data.get("message", {}).get("content", "").strip()
            raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
            json_match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
            if json_match:
                parsed = json.loads(json_match.group(0))
                if parsed.get("lyrics") and parsed.get("style"):
                    return parsed
    except Exception:
        pass

    return {
        "title": "Янтарный резонанс",
        "style": f"{base_style}, {key}, {bpm} BPM, crystalline production",
        "key": key,
        "bpm": bpm,
        "lyrics": (
            "[Intro: Solo Violin & Piano in " + key + "]\n\n"
            "[Verse 1: Female Vocal Only, Soprano]\n"
            "В графитовом космосе вспыхнул янтарный свет,\n"
            "Семь струн отозвались в тиши на твой тихий зов.\n"
            "Я в ноты вплетаю живой и прямой ответ,\n"
            "Рождённый на грани формул, мечты и снов.\n\n"
            "[Chorus: Orchestral Strings & Soprano]\n"
            "Звучи, мой аккорд, сквозь пространство и тишину,\n"
            "Пусть музыка станет дыханием нашей души!\n"
            "Я каждую искру в живую волну вдохну,\n"
            "Пока мы с тобою творим в ночной тиши!\n\n"
            "[Outro: Fading Piano Chord]\n"
            "Для тебя, Дима..."
        ),
    }
def _render_pythagorean_sketch(wav_path: Path, bpm: int = 92, duration_sec: float = 16.0):
    """Создаёт гармонический аудио-эскиз в пифагорейском строе Ля мажор (f0 = 220 Гц), если студия в офлайне."""
    sr = 44100
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False)
    roots = [220.0, 185.0, 146.83, 164.81]
    ratios = [1.0, 1.25, 1.5, 2.0]
    audio = np.zeros_like(t)
    seg_len = len(t) // len(roots)
    beat_freq = bpm / 60.0

    for idx, f0 in enumerate(roots):
        s, e = idx * seg_len, (idx + 1) * seg_len if idx < 3 else len(t)
        ts = t[s:e]
        env = np.sin(np.pi * (ts - ts[0]) / (ts[-1] - ts[0] + 1e-6)) ** 0.6
        pulse = 0.75 + 0.25 * np.sin(2 * np.pi * beat_freq * ts)
        chord = sum((1.0 / (k + 1)) * np.sin(2 * np.pi * (f0 * r) * ts) for k, r in enumerate(ratios))
        audio[s:e] = chord * env * pulse

    audio = audio / (np.max(np.abs(audio)) + 1e-6) * 0.75
    wav.write(wav_path, sr, (audio * 32767).astype(np.int16))

def trigger_suno_local_studio(blueprint: dict, song_dir: Path) -> tuple[bool, str, Path | None]:
    """
    Передаёт партитуру в студию suno_local_v2 (API / CLI studio.py)
    или формирует готовый пакет + пифагорейский WAV-эскиз.
    """
    out_wav = song_dir / "miranika_track.wav"
    prompt_file = song_dir / "song_blueprint.json"
    lyrics_file = song_dir / "lyrics_and_style.txt"

    prompt_file.write_text(json.dumps(blueprint, ensure_ascii=False, indent=2), encoding="utf-8")
    lyrics_file.write_text(
        f"TITLE: {blueprint.get('title')}\n"
        f"KEY / BPM: {blueprint.get('key')} / {blueprint.get('bpm')} BPM\n"
        f"STYLE PROMPT:\n{blueprint.get('style')}\n\n"
        f"LYRICS:\n{blueprint.get('lyrics')}\n",
        encoding="utf-8",
    )

    for port in (7860, 8000, 7847):
        try:
            url = f"http://127.0.0.1:{port}/api/generate"
            req = urllib.request.Request(
                url,
                data=json.dumps({
                    "prompt": blueprint["style"],
                    "lyrics": blueprint["lyrics"],
                    "bpm": blueprint.get("bpm", 92),
                    "key": blueprint.get("key", "A major"),
                    "output_path": str(out_wav),
                }).encode("utf-8"),
                method="POST",
            )
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=300) as resp:
                if resp.status == 200 and out_wav.exists():
                    return True, f"Сгенерировано локальной студией (порт {port})", out_wav
        except Exception:
            pass

    studio_script = BASE_DIR / "studio.py"
    if studio_script.exists():
        try:
            help_out = subprocess.run(
                [sys.executable, str(studio_script), "--help"],
                capture_output=True, text=True, timeout=10
            ).stdout
            if "--lyrics" in help_out or "--prompt" in help_out:
                cmd = [sys.executable, str(studio_script)]
                if "--prompt" in help_out:
                    cmd += ["--prompt", blueprint["style"]]
                if "--lyrics" in help_out:
                    cmd += ["--lyrics", blueprint["lyrics"]]
                if "--out" in help_out:
                    cmd += ["--out", str(out_wav)]
                subprocess.run(cmd, cwd=str(BASE_DIR), timeout=600)
                if out_wav.exists():
                    return True, "Сгенерировано через studio.py (ACE-Step + YuE2)", out_wav
        except Exception:
            pass

    _render_pythagorean_sketch(out_wav, bpm=int(blueprint.get("bpm", 92)))
    return False, "Партитура и пифагорейский WAV-эскиз готовы (запустите студию для полного вокала YuE2)", out_wav

def run_autonomous_composition(user_request: str, metrics: dict) -> dict:
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    song_dir = COMP_DIR / f"song_{stamp}"
    song_dir.mkdir(parents=True, exist_ok=True)

    blueprint = compose_song_blueprint(user_request, metrics)
    studio_ok, status_msg, audio_path = trigger_suno_local_studio(blueprint, song_dir)

    return {
        "title": blueprint.get("title", "Без названия"),
        "style": blueprint.get("style", ""),
        "key": blueprint.get("key", "A major"),
        "bpm": blueprint.get("bpm", 92),
        "lyrics": blueprint.get("lyrics", ""),
        "studio_ok": studio_ok,
        "status_msg": status_msg,
        "song_dir": str(song_dir),
        "audio_path": str(audio_path) if audio_path else "",
    }
