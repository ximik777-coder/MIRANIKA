#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA A-DUR PROSODY ENGINE (Том 4: Вероника говорит в Ля мажоре)
Пифагорейский строй f0 = 220 Гц (A3..A4), ограничение |dF0/dt| <= 12 Гц/с,
эмоциональное поле p(D, C) и защита от "завывания".
"""
import math
import numpy as np

F0_BASE = 220.0
STEPS = {
    "A3": 1.0,
    "B3": 9.0 / 8.0,
    "C#4": 81.0 / 64.0,
    "D4": 4.0 / 3.0,
    "E4": 3.0 / 2.0,
    "F#4": 27.0 / 16.0,
    "G#4": 243.0 / 128.0,
    "A4": 2.0,
}
MAX_SLOPE = 12.0  # Гц/с против завывания

PROFILES = {
    "statement": ["A3", "C#4", "A3"],
    "question": ["A3", "F#4", "G#4"],
    "list": ["A3", "B3", "C#4", "D4"],
    "warm": ["A3", "C#4", "E4", "C#4"],
    "calm": ["A3", "A3", "A3"],
}


def emotional_tempo_rate(dopamine: float = 0.6, cortisol: float = 0.15) -> float:
    """Формула Тома 4 (гл. 4.3): непрерывное поле скорости речи p(D, C)."""
    def sig(x: float) -> float:
        return 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, x))))
    tau = 0.06
    rate = 1.0 + 0.06 * sig((dopamine - 0.68) / tau) - 0.05 * sig((cortisol - 0.35) / tau)
    return round(float(np.clip(rate, 0.88, 1.12)), 4)


def detect_profile(text: str, psi_life: float = 0.85, dopamine: float = 0.65) -> str:
    if psi_life < 0.50:
        return "calm"
    t = text.strip()
    if t.endswith("?"):
        return "question"
    if t.count(",") >= 2:
        return "list"
    if dopamine >= 0.72 or "!" in t:
        return "warm"
    return "statement"


def build_adur_contour(profile: str, dur_s: float, n: int = 64) -> tuple[np.ndarray, np.ndarray]:
    seq = PROFILES.get(profile, PROFILES["statement"])
    freqs = np.array([F0_BASE * STEPS[s] for s in seq], dtype=np.float32)
    t_knots = np.linspace(0.0, max(0.2, dur_s), len(freqs))
    t = np.linspace(0.0, max(0.2, dur_s), n)
    contour = np.interp(t, t_knots, freqs)
    if n > 1:
        dt = float(t[1] - t[0])
        if dt > 1e-6:
            slope = np.clip(np.diff(contour) / dt, -MAX_SLOPE, MAX_SLOPE)
            contour = np.concatenate([[contour[0]], contour[0] + np.cumsum(slope * dt)])
    return np.clip(contour, F0_BASE, F0_BASE * 2.0), t
