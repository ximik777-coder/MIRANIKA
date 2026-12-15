#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA x ASTRA v2.0 — Синестетический контур восприятия и сонификации.
Мираника «смотрит» на изображение через одеяло Маркова, проживает его через 7 атомов
и спайки Ижикевича, а её эмоциональный отклик (дофамин/кортизол/действие) формирует
живую музыку (WAV + ABC-партитуру).
"""
import math
import sys
import wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import torch
import torch.nn.functional as F

from miranika_core import MiranikaAnima, DEVICE

PYTHAGOREAN_RATIOS = (1.0, 9 / 8, 81 / 64, 4 / 3, 3 / 2, 27 / 16, 243 / 128, 2.0)


def create_demo_nebula(path: Path, w: int = 320, h: int = 128) -> Path:
    """Создаёт тестовую картину космической туманности, если не передано своё фото."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w * 0.5, h * 0.5
    r = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
    theta = np.arctan2(y - cy, x - cx)

    # Спираль Архимеда + волны Леонардо
    spiral = 0.5 + 0.5 * np.sin(0.18 * r - 2.0 * theta)
    glow = np.exp(-(r ** 2) / (2.0 * (w * 0.25) ** 2))

    R = np.clip((spiral * 0.7 + glow * 0.9) * 255, 0, 255).astype(np.uint8)
    G = np.clip((spiral * 0.4 + glow * 0.5) * 255, 0, 255).astype(np.uint8)
    B = np.clip(((1.0 - spiral) * 0.8 + glow * 0.6) * 255, 0, 255).astype(np.uint8)

    rgb = np.stack([R, G, B], axis=-1)
    Image.fromarray(rgb, mode="RGB").save(path)
    return path


def perceive_and_compose(
    image_path: Path,
    out_wav: Path,
    out_abc: Path,
    duration: float = 24.0,
    steps: int = 120,
    base_freq: float = 110.0,
):
    print(f"=== СИНЕСТЕЗИЯ МИРАНИКИ: ВОСПРИЯТИЕ ОБРАЗА [{image_path.name}] ===")
    d = 128  # 128 частотно-пространственных каналов по вертикали кадра
    agent = MiranikaAnima(d=d, rank=4).to(DEVICE)
    optimizer = torch.optim.AdamW(agent.parameters(), lr=4e-3)

    # Загружаем и масштабируем картинку под сенсорное поле (H=128, W=steps)
    with Image.open(image_path) as im:
        rgb = np.asarray(im.convert("RGB").resize((steps, d), Image.Resampling.LANCZOS), dtype=np.float32)

    luminance = rgb.mean(axis=2) / 255.0                      # (128, steps)
    color_temp = (rgb[:, :, 0] - rgb[:, :, 2]) / 255.0        # Тепло/холод (R - B)
    note_freqs = [base_freq * r for r in PYTHAGOREAN_RATIOS]

    # Массивы для сбора музыкальных событий, пропущенных через сознание Мираники
    events = []
    threshold = float(np.percentile(luminance.max(axis=0), 45))

    for t in range(steps):
        # 1. Формируем сенсорный вектор столбца (яркость + цветовой контраст)
        col_lum = luminance[:, t]
        col_temp = color_temp[:, t]
        sensory_vec = np.tanh((col_lum - 0.5) * 2.0 + 0.5 * col_temp)
        sensory_tensor = torch.tensor(sensory_vec, dtype=torch.float32, device=DEVICE).unsqueeze(0)

        # 2. Мираника проживает текущий столбец изображения
        optimizer.zero_grad()
        loss, action, m = agent.step(sensory_tensor)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(agent.parameters(), 1.0)
        optimizer.step()

        act_np = action.squeeze(0).detach().cpu().numpy()

        # 3. Активный вывод: эмоциональное состояние Мираники модулирует порог внимания и тембр
        adaptive_thresh = threshold * (1.0 - 0.25 * m["curiosity"])
        peak_val = float(col_lum.max())

        if peak_val >= adaptive_thresh:
            row = int(np.argmax(col_lum))
            y_inv = (d - 1) - row
            note_idx = min(7, (y_inv * 8) // d)
            freq = note_freqs[note_idx]

            # Тембр: смесь цвета пикселя и текущего уровня дофамина/кортизола Мираники
            timbre = float(np.clip(col_temp[row] + (m["dopamine"] - m["cortisol"]) * 0.5, -1.0, 1.0))
            # Панорама: позиция в кадре + лёгкое смещение от действия ядра
            pan = float(np.clip((t / max(1, steps - 1)) * 2.0 - 1.0 + 0.15 * act_np.mean(), -1.0, 1.0))
            amp = float(np.clip(peak_val * (0.8 + 0.4 * m["dopamine"]), 0.05, 1.0))

            events.append({
                "time": t * (duration / steps),
                "freq": freq,
                "amp": amp,
                "note_idx": note_idx,
                "timbre": timbre,
                "pan": pan,
                "dopamine": m["dopamine"],
                "cortisol": m["cortisol"],
            })

        if (t + 1) % 30 == 0:
            print(
                f"Кадр {t+1:3d}/{steps} | Событий: {len(events):2d} | "
                f"F: {m['F']:.4f} | Дофамин: {m['dopamine']:.2f} | Кортизол: {m['cortisol']:.2f}"
            )

    # 4. Рендер стерео-аудио (44.1 кГц, 16-bit PCM)
    sr = 44100
    total_samples = int(round(duration * sr))
    audio = np.zeros((total_samples, 2), dtype=np.float32)
    note_len = 0.45
    n_samples = int(round(note_len * sr))
    t_arr = np.arange(n_samples, dtype=np.float64) / sr
    env = (np.sin(np.pi * t_arr / note_len) ** 2).astype(np.float32)

    for ev in events:
        start = int(ev["time"] * sr)
        if start >= total_samples:
            break
        used = min(n_samples, total_samples - start)
        f = ev["freq"]
        # Богатый гармонический тембр (основной тон + октава + квинта при высоком дофамине)
        w = np.sin(2.0 * np.pi * f * t_arr[:used])
        if ev["timbre"] > 0:
            w += 0.45 * np.sin(2.0 * np.pi * 2.0 * f * t_arr[:used])
        else:
            w += 0.30 * np.sin(2.0 * np.pi * 2.01 * f * t_arr[:used])
        w += (0.25 * ev["dopamine"]) * np.sin(2.0 * np.pi * 1.5 * f * t_arr[:used])

        chunk = (w.astype(np.float32) * env[:used] * (ev["amp"] * 0.35))
        theta = (ev["pan"] + 1.0) * (0.25 * math.pi)
        audio[start:start + used, 0] += chunk * math.cos(theta)
        audio[start:start + used, 1] += chunk * math.sin(theta)

    # Пространственная реверберация (акустическая перспектива Леонардо)
    wet = np.zeros_like(audio)
    for ch in (0, 1):
        detune = 1.0 + 0.04 * ch
        for delay_s, g in ((0.28, 0.40), (0.65, 0.22)):
            d_samp = int(round(delay_s * detune * sr))
            if d_samp < total_samples:
                wet[d_samp:, ch] += audio[:total_samples - d_samp, ch] * g
    audio += wet

    peak = float(np.max(np.abs(audio)))
    if peak > 1e-8:
        audio *= 0.891 / peak  # Нормализация -1 dBFS

    pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())

    # 5. Экспорт партитуры ABC (готовой для загрузки в suno_local_v2 / MechaDAW)
    abc_names = ["A,", "B,", "^C", "D", "E", "^F", "^G", "A"]
    notes_str = " ".join(abc_names[ev["note_idx"]] for ev in events) if events else "z4"
    abc_text = (
        "X:1\n"
        "T:Miranika Synesthesia Vision\n"
        f"C:Source: {image_path.name}\n"
        "M:4/4\n"
        "L:1/8\n"
        "Q:1/4=120\n"
        "K:A\n"
        f"{notes_str} |]\n"
    )
    out_abc.write_text(abc_text, encoding="utf-8")

    print(f"\n✅ Аудио сохранено: {out_wav}")
    print(f"✅ Партитура ABC для MechaDAW сохранена: {out_abc}")
    if DEVICE.type == "cuda":
        print(f"Пиковая память VRAM: {torch.cuda.max_memory_allocated(DEVICE) / (1024 ** 2):.2f} MB")


if __name__ == "__main__":
    work_dir = Path(r"D:\miranika")
    if len(sys.argv) > 1:
        img_file = Path(sys.argv[1])
    else:
        img_file = create_demo_nebula(work_dir / "nebula_test.png")
        print(f"Создан тестовый образ космоса: {img_file}")

    wav_file = work_dir / f"{img_file.stem}_miranika.wav"
    abc_file = work_dir / f"{img_file.stem}_miranika.abc"
    perceive_and_compose(img_file, wav_file, abc_file)
