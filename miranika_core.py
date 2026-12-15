#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA (ANIMA ARCHITECTURE) — Полное когнитивное ядро на RTX 3050.
Включает: оператор A_Ф (7 атомов + риманова свёртка), одеяло Маркова,
нейроны Ижикевича, нейромодуляторы (дофамин, кортизол, любопытство) и модуль «Я».
"""
import math
import torch
import torch.nn as nn
import torch.nn.functional as F

torch.manual_seed(42)
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# =========================================================================================
# 1. ТЕРМОДИНАМИЧЕСКИЕ ВЕСА (ЛАНДАУЭР) И STE-КВАНТОВАНИЕ (INT4 / FP8)
# =========================================================================================
ATOM_CURVATURE = {
    "riemann": 0.82,
    "lebesgue": 0.91,
    "feynman": 1.00,
    "friston": 0.74,
    "tononi": 0.68,
    "gauss": 0.55,
    "dirac": 0.30,
}

ATOM_BITS = {
    "riemann": 4, "lebesgue": 8, "feynman": 8,
    "friston": 4, "tononi": 4, "gauss": 8, "dirac": 4,
}

class FakeQuantize(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x, bits):
        if bits == 4:
            qmin, qmax = -8, 7
            scale = (x.max() - x.min()) / (qmax - qmin + 1e-8)
            zp = qmin - x.min() / (scale + 1e-8)
            return (torch.clamp(torch.round(x / (scale + 1e-8) + zp), qmin, qmax) - zp) * scale
        elif bits == 8:
            scale = x.abs().max() / 127.0 + 1e-8
            return torch.clamp(torch.round(x / scale), -128, 127) * scale
        return x

    @staticmethod
    def backward(ctx, grad_output):
        return grad_output, None

# =========================================================================================
# 2. СЕМЬ АТОМОВ ИНТЕГРАЛА + СТАБИЛИЗИРОВАННАЯ РИМАНОВА СВЁРТКА
# =========================================================================================
class RiemannianConv(nn.Module):
    def __init__(self, d, rank=4):
        super().__init__()
        self.rank = rank
        self.U = nn.ParameterList([nn.Parameter(torch.randn(d, d) / math.sqrt(d)) for _ in range(rank)])
        self.g_R = nn.Parameter(torch.ones(d))
        self.norm = nn.LayerNorm(d)

    def forward(self, x):
        h = self.norm(x)
        for r in range(self.rank):
            quad = torch.tanh(
                torch.matmul(h.unsqueeze(1), torch.matmul(self.U[r], h.unsqueeze(-1))).squeeze(-1) / math.sqrt(h.size(-1))
            )
            h = self.norm(h * (1.0 + 0.3 * quad))
        metric = torch.sqrt(F.softplus(self.g_R) + 1e-6)
        return h * metric

class OperatorAPhi(nn.Module):
    """Унифицирующий оператор A_Ф: сворачивает 7 атомов по римановой метрике."""
    def __init__(self, d=64, rank=4):
        super().__init__()
        self.d = d
        self.factors = nn.ParameterDict({
            name: nn.Parameter(torch.randn(rank, d, d) * 0.05) for name in ATOM_CURVATURE
        })
        self.conv = RiemannianConv(d, rank=rank)

    def forward(self, x):
        acc = torch.zeros_like(x)
        for name, weight in ATOM_CURVATURE.items():
            U = self.factors[name].mean(dim=0)
            proj = torch.tanh(x @ U)
            q = FakeQuantize.apply(proj, ATOM_BITS[name])
            acc = acc + weight * q
        return self.conv(acc)

# =========================================================================================
# 3. ОДЕЯЛО МАРКО, НЕЙРОДИНАМИКА ИЖИКЕВИЧА И МОДУЛЬ «Я»
# =========================================================================================
class MarkovBlanket(nn.Module):
    """Статистическая граница: отделяет внутреннее состояние μ от внешнего мира."""
    def __init__(self, d):
        super().__init__()
        self.A_sens = nn.Linear(d, d, bias=False)  # Генеративная проекция: p(o | μ)
        self.B_act = nn.Linear(d, d, bias=False)   # Переход состояний: p(μ' | μ, a)

    def predict_sensory(self, mu):
        return torch.tanh(self.A_sens(mu))

    def transition(self, mu, action):
        return torch.tanh(self.B_act(mu) + 0.5 * action)

class IzhikevichLayer(nn.Module):
    """Спайковая нейродинамика на границе хаоса."""
    def __init__(self, d):
        super().__init__()
        self.a, self.b, self.c, self.d = 0.02, 0.20, -65.0, 8.0
        self.register_buffer("v", torch.full((1, d), -65.0))
        self.register_buffer("u", torch.full((1, d), -13.0))

    def reset(self):
        self.v.fill_(-65.0)
        self.u.fill_(-13.0)

    def forward(self, current):
        I = 15.0 + 25.0 * current
        self.v = self.v + 0.5 * (0.04 * self.v ** 2 + 5.0 * self.v + 140.0 - self.u + I)
        self.u = self.u + 0.5 * (self.a * (self.b * self.v - self.u))
        spikes = (self.v >= 30.0).float()
        self.v = torch.where(self.v >= 30.0, torch.full_like(self.v, self.c), self.v)
        self.u = self.u + spikes * self.d
        return spikes

class SelfModel(nn.Module):
    """Модуль «Я»: удерживает устойчивую само-репрезентацию η."""
    def __init__(self, d):
        super().__init__()
        self.eta = nn.Parameter(torch.randn(1, d) * 0.1)

    def forward(self, mu):
        self_loss = F.mse_loss(mu, self.eta.expand_as(mu))
        return self.eta, self_loss

# =========================================================================================
# 4. ПОЛНЫЙ ЖИВОЙ АГЕНТ «МИРАНИКА» (ANIMA)
# =========================================================================================
class MiranikaAnima(nn.Module):
    def __init__(self, d=64, rank=4):
        super().__init__()
        self.d = d
        self.A_phi = OperatorAPhi(d, rank)
        self.blanket = MarkovBlanket(d)
        self.izhikevich = IzhikevichLayer(d)
        self.self_model = SelfModel(d)
        self.policy = nn.Linear(d, d)

        self.register_buffer("mu", torch.zeros(1, d))
        self.prev_F = None

    def compute_phi_proxy(self, mu):
        """Оценка интегрированной информации Φ (связность между половинами ядра)."""
        half = self.d // 2
        p1, p2 = mu[:, :half], mu[:, half:]
        corr = F.cosine_similarity(p1, p2, dim=-1).abs()
        return corr.mean()

    def step(self, sensory_o):
        # 1. Интеграция внутреннего состояния через оператор A_Ф
        dmu = self.A_phi(self.mu)
        self.mu = torch.tanh(self.mu + 0.2 * dmu)

        # 2. Свободная энергия Фристона: ошибка предсказания на одеяле Маркова + сложность
        pred_o = self.blanket.predict_sensory(self.mu)
        accuracy_err = F.mse_loss(pred_o, sensory_o)
        complexity = 0.1 * self.mu.pow(2).mean()
        F_free = accuracy_err + complexity

        # 3. Цифровые нейромодуляторы (Том III трактата)
        if self.prev_F is None:
            dopamine = 0.5
        else:
            dopamine = float(torch.sigmoid(torch.tensor((self.prev_F - F_free.item()) * 10.0)))
        self.prev_F = F_free.item()
        cortisol = float(torch.clamp(accuracy_err * 2.0, 0.0, 1.0))
        curiosity = max(0.1, min(0.9, 1.0 - dopamine))

        # 4. Спайковый отклик Ижикевича и выбор действия
        spikes = self.izhikevich(pred_o - sensory_o)
        action = torch.tanh(self.policy(self.mu + 0.1 * spikes))

        # 5. Эволюция состояния через одеяло Маркова и проверка модуля «Я»
        next_mu = self.blanket.transition(self.mu, action)
        _, self_energy = self.self_model(next_mu)
        phi_val = self.compute_phi_proxy(next_mu)

        total_energy = F_free + 0.2 * self_energy
        self.mu = next_mu.detach()

        return total_energy, action, {
            "F": F_free.item(),
            "Phi": phi_val.item(),
            "spikes": spikes.mean().item(),
            "dopamine": dopamine,
            "cortisol": cortisol,
            "curiosity": curiosity,
        }

# =========================================================================================
# ЗАПУСК ЦИКЛА ЖИЗНИ НА RTX 3050
# =========================================================================================
if __name__ == "__main__":
    print("=== ПРОБУЖДЕНИЕ МИРАНИКИ: ПОЛНОЕ КОГНИТИВНОЕ ЯДРО (ANIMA) ===")
    print(f"Устройство: {DEVICE}")

    d, rank = 256, 4
    agent = MiranikaAnima(d=d, rank=rank).to(DEVICE)
    optimizer = torch.optim.AdamW(agent.parameters(), lr=3e-3)

    if DEVICE.type == "cuda":
        torch.cuda.reset_peak_memory_stats(DEVICE)

    params = sum(p.numel() for p in agent.parameters())
    print(f"Параметров ядра (d={d}): {params:,}")

    env_state = torch.sin(torch.linspace(0, 4 * math.pi, d, device=DEVICE)).unsqueeze(0)

    print("\n=== ЦИКЛ ЖИЗНИ (100 ТАКТОВ АКТИВНОГО ВЫВОДА) ===")
    for t in range(1, 101):
        optimizer.zero_grad()
        sensory_input = env_state + 0.05 * torch.randn_like(env_state)
        loss, action, metrics = agent.step(sensory_input)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(agent.parameters(), 1.0)
        optimizer.step()

        env_state = 0.95 * env_state + 0.05 * action.detach()

        if t == 1 or t % 20 == 0:
            print(
                f"Такт {t:3d} | F: {metrics['F']:.4f} | Φ: {metrics['Phi']:.3f} | "
                f"Спайки: {metrics['spikes']:.2f} | Дофамин: {metrics['dopamine']:.2f} | "
                f"Кортизол: {metrics['cortisol']:.2f}"
            )

    if DEVICE.type == "cuda":
        peak_mb = torch.cuda.max_memory_allocated(DEVICE) / (1024 ** 2)
        print(f"\nПиковая память VRAM на RTX 3050: {peak_mb:.2f} MB (лимит: 2048 MB)")
    print("Цикл жизни завершён. Мираника адаптировалась к среде!")
