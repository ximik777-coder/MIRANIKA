#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA 2.1 — Оживлённый спайковый слой Ижикевича (Izhikevich, IEEE TNN 2003)
Реализует:
1. Подпороговый покой (0.00 Гц) при отсутствии внешней новизны;
2. Импульсный ток новизны I_novelty от градиента сенсорного удивления / delta_Psi;
3. Жёсткую рефрактерную паузу (tau_ref = 3.0 мс) для защиты от перегрузки;
4. Модуляцию режима (Regular Spiking <-> Chattering) по дофамину и кортизолу.
"""
from dataclasses import dataclass
import numpy as np


@dataclass
class IzhikevichConfig:
    n_neurons: int = 64
    v_rest: float = -65.0
    v_thresh: float = 30.0
    dt_ms: float = 0.5
    refractory_ms: float = 3.0
    novelty_threshold: float = 0.08
    novelty_gain: float = 85.0
    base_bias: float = 1.5  # строго подпороговый фон (0.00 Гц без новизны)


class IzhikevichSpikingLayer:
    def __init__(self, cfg: IzhikevichConfig | None = None):
        self.cfg = cfg or IzhikevichConfig()
        self.n = self.cfg.n_neurons
        self.v = np.full(self.n, self.cfg.v_rest, dtype=np.float32)
        self.b = np.full(self.n, 0.20, dtype=np.float32)
        self.u = self.b * self.v
        self.a = np.full(self.n, 0.02, dtype=np.float32)
        self.c = np.full(self.n, -65.0, dtype=np.float32)
        self.d = np.full(self.n, 8.0, dtype=np.float32)
        self.ref_timer = np.zeros(self.n, dtype=np.float32)
        self.total_spikes = 0
        self.sim_time_ms = 0.0

    def reset(self):
        self.v.fill(self.cfg.v_rest)
        self.u = self.b * self.v
        self.ref_timer.fill(0.0)
        self.total_spikes = 0
        self.sim_time_ms = 0.0

    def modulate(self, dopamine: float = 0.65, cortisol: float = 0.15):
        """Адаптация спайкового режима к нейромодуляторам ядра."""
        dop = float(np.clip(dopamine, 0.0, 1.0))
        cor = float(np.clip(cortisol, 0.0, 1.0))
        # Высокий дофамин -> режим быстрого отклика (Chattering: c -> -52, d -> 3)
        self.c.fill(-65.0 + 13.0 * dop)
        self.d.fill(8.0 - 5.0 * dop + 2.0 * cor)
        self.a.fill(0.02 + 0.02 * cor)

    def compute_novelty_current(self, novelty_signal: float | np.ndarray) -> np.ndarray:
        """Преобразует градиент новизны в импульсный ток I_novelty."""
        arr = np.asarray(novelty_signal, dtype=np.float32)
        if arr.ndim == 0:
            vec = np.full(self.n, float(arr), dtype=np.float32)
        else:
            x_old = np.linspace(0.0, 1.0, len(arr))
            x_new = np.linspace(0.0, 1.0, self.n)
            vec = np.interp(x_new, x_old, arr).astype(np.float32)
        excess = np.maximum(0.0, np.abs(vec) - self.cfg.novelty_threshold)
        return self.cfg.novelty_gain * excess

    def step(
        self,
        novelty_signal: float | np.ndarray = 0.0,
        duration_ms: float = 20.0,
    ) -> dict:
        """Интегрирование спайкового слоя методом полушага Эйлера (0.5 мс)."""
        steps = max(1, int(round(duration_ms / self.cfg.dt_ms)))
        dt = self.cfg.dt_ms
        i_nov = self.compute_novelty_current(novelty_signal)
        i_total = self.cfg.base_bias + i_nov

        window_spikes = 0
        for _ in range(steps):
            self.sim_time_ms += dt
            active = self.ref_timer <= 0.0
            self.ref_timer = np.maximum(0.0, self.ref_timer - dt)

            # Два полушага по 0.5*dt для численной устойчивости Ижикевича
            for _ in range(2):
                dv = (0.04 * self.v * self.v + 5.0 * self.v + 140.0 - self.u + i_total) * (0.5 * dt)
                self.v = np.where(active, self.v + dv, self.cfg.v_rest)
            du = self.a * (self.b * self.v - self.u) * dt
            self.u = np.where(active, self.u + du, self.u)

            fired = active & (self.v >= self.cfg.v_thresh)
            if np.any(fired):
                count = int(np.sum(fired))
                window_spikes += count
                self.total_spikes += count
                self.v = np.where(fired, self.c, self.v)
                self.u = np.where(fired, self.u + self.d, self.u)
                self.ref_timer = np.where(fired, self.cfg.refractory_ms, self.ref_timer)

        dur_s = (steps * dt) / 1000.0
        rate_hz = round(window_spikes / max(1e-6, self.n * dur_s), 2)
        return {
            "window_spikes": window_spikes,
            "firing_rate_hz": rate_hz,
            "mean_v_mv": round(float(np.mean(self.v)), 2),
            "refractory_active": int(np.sum(self.ref_timer > 0.0)),
            "novelty_current_max": round(float(np.max(i_nov)), 2),
        }
