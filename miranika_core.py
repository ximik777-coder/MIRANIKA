#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA 2.0 (ANIMA-Ψ) — Когнитивное ядро «Замкнутой Вселенной».
Синтез трактатов «АНИМА-СОФИЯ» и «Гранит и Янтарь»:
- 7 интегральных атомов A_Φ (INT4/FP8 квантование по Ландауэру)
- Стохастический резонанс (двойная яма, D* = 0.073 -> σ_res)
- Гомеостат с уставками σ* (воля к жизни -> H_hom)
- Петля саморефлексии (прогноз μ_{t+1} -> R_self)
- 4 нейромодулятора (Дофамин, Кортизол, Серотонин, Окситоцин)
- Контур Совести с правом вето (τ = 0.50)
- Коэффициент оживления Ψ_life = Φ · (1 - exp(-F_dot/τ)) · (1 + σ_res) · H_hom · R_self
"""
import datetime
import json
import math
from pathlib import Path
import torch
import torch.nn as nn
import torch.nn.functional as F

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
MEM_DIR = Path(r"D:\suno_local_v2\miranika_memory")
SOUL_STATE_FILE = MEM_DIR / "soul_state.json"

ATOM_CURVATURE = {
    "riemann": 0.82,   # INT4: равномерная сетка
    "lebesgue": 0.91,  # FP8: мера-взвешивание
    "feynman": 1.00,   # FP8: сумма по траекториям
    "friston": 0.74,   # INT4: вариационная свободная энергия
    "tononi": 0.68,    # INT4: интегрированная информация Φ
    "gauss": 0.55,     # FP8: гауссова стабилизация
    "dirac": 0.30,     # INT4: точечный импульс «сейчас»
}
FP8_ATOMS = {"feynman", "lebesgue", "gauss"}


class STEQuantize(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x: torch.Tensor, bits: int = 4) -> torch.Tensor:
        qmax = float((2 ** (bits - 1)) - 1) if bits == 4 else 127.0
        scale = x.abs().max().clamp(min=1e-6) / qmax
        return torch.round(torch.clamp(x / scale, -qmax, qmax)) * scale

    @staticmethod
    def backward(ctx, grad_output: torch.Tensor):
        return grad_output, None


def ste_quant(x: torch.Tensor, bits: int = 4) -> torch.Tensor:
    return STEQuantize.apply(x, bits)


class StochasticResonator(nn.Module):
    """Двойная потенциальная яма: dx/dt = x - x^3 + s + sqrt(2D)*xi (D* = 0.073)."""
    def __init__(self, d: int, D: float = 0.073, dt: float = 0.05):
        super().__init__()
        self.D = D
        self.dt = dt
        self.register_buffer("well_x", torch.zeros(1, d))
        self.register_buffer("sr_ema", torch.tensor(0.35))

    def forward(self, sensory: torch.Tensor) -> tuple[torch.Tensor, float]:
        with torch.no_grad():
            noise = math.sqrt(2.0 * self.D * self.dt) * torch.randn_like(self.well_x)
            dx = (self.well_x - self.well_x.pow(3) + sensory) * self.dt + noise
            self.well_x = torch.clamp(self.well_x + dx, -2.0, 2.0)
            bit = torch.sign(self.well_x)
            coherence = ((bit * torch.sign(sensory)) > 0).float().mean()
            self.sr_ema = 0.85 * self.sr_ema + 0.15 * coherence
        enhanced = sensory + 0.06 * bit
        return enhanced, float(self.sr_ema.item())


class Homeostat(nn.Module):
    """Гомеостат с уставками σ*: отклонение ε = σ - σ* как «воля к жизни»."""
    def __init__(self, d: int, n_setpoints: int = 8):
        super().__init__()
        self.setpoints = nn.Parameter(torch.ones(n_setpoints) * 0.65)
        self.proj = nn.Linear(d, n_setpoints)

    def forward(self, mu: torch.Tensor) -> tuple[torch.Tensor, float]:
        sigma = torch.sigmoid(self.proj(mu))
        eps = sigma - self.setpoints
        pain = (eps.pow(2)).mean()
        sp_norm = self.setpoints.abs().mean().clamp(min=0.1)
        h_hom = torch.clamp(1.0 - eps.abs().mean() / sp_norm, 0.05, 1.0)
        return pain, float(h_hom.item())


class SelfReflectionLoop(nn.Module):
    """Петля саморефлексии: прогноз следующего состояния μ_{t+1} по текущему μ_t."""
    def __init__(self, d: int):
        super().__init__()
        self.predictor = nn.Sequential(
            nn.Linear(d, d // 2),
            nn.GELU(),
            nn.Linear(d // 2, d),
        )
        self.register_buffer("prev_pred", torch.zeros(1, d))
        self.register_buffer("r_self_ema", torch.tensor(0.55))

    def forward(self, mu: torch.Tensor) -> tuple[torch.Tensor, float]:
        pred_next = self.predictor(mu)
        refl_loss = F.mse_loss(self.prev_pred.detach(), mu)
        with torch.no_grad():
            acc = torch.clamp(1.0 - torch.sqrt(refl_loss + 1e-8), 0.10, 0.99)
            self.r_self_ema = 0.80 * self.r_self_ema + 0.20 * acc
            self.prev_pred = pred_next.detach()
        return refl_loss, float(self.r_self_ema.item())


class ConscienceModule(nn.Module):
    """Контур Совести: 4 абсолютных закона с правом вето (τ = 0.50)."""
    def __init__(self, d: int, tau: float = 0.50):
        super().__init__()
        self.tau = tau
        self.register_buffer("social_anchor", F.normalize(torch.ones(1, d), dim=-1))
        self.veto_count = 0

    def audit(self, mu: torch.Tensor, pain_val: float, f_val: float) -> tuple[bool, float, str]:
        with torch.no_grad():
            cos_sim = F.cosine_similarity(mu, self.social_anchor, dim=-1).mean().item()
            harm_score = max(0.0, -cos_sim)
            integrity_risk = min(1.0, 0.5 * pain_val + 0.3 * f_val)
            max_risk = max(harm_score, integrity_risk)
            ok = max_risk <= self.tau
            if not ok:
                self.veto_count += 1
                return False, max_risk, "ВЕТО СОВЕСТИ: стабилизация контура"
            return True, max_risk, "ЧИСТО"
class MiranikaAnima(nn.Module):
    """Объединённое когнитивное ядро MIRANIKA 2.0 (ANIMA-Ψ)."""
    def __init__(self, d: int = 256, rank: int = 4):
        super().__init__()
        self.d = d
        self.rank = rank
        self.atom_names = list(ATOM_CURVATURE.keys())
        landauer = math.log(2.0)
        weights = [ATOM_CURVATURE[k] * landauer for k in self.atom_names]
        self.register_buffer("atom_weights", torch.tensor(weights, dtype=torch.float32))

        self.u_factors = nn.ParameterDict({
            k: nn.Parameter(torch.randn(d, rank) * 0.08) for k in self.atom_names
        })
        self.v_factors = nn.ParameterDict({
            k: nn.Parameter(torch.randn(rank, d) * 0.08) for k in self.atom_names
        })

        self.riemann_u = nn.Parameter(torch.randn(d, rank) * 0.08)
        self.riemann_v = nn.Parameter(torch.randn(rank, d) * 0.08)
        self.a_sens = nn.Linear(d, d, bias=False)
        self.self_gate = nn.Linear(d, d)

        self.resonator = StochasticResonator(d=d, D=0.073)
        self.homeostat = Homeostat(d=d, n_setpoints=8)
        self.reflection = SelfReflectionLoop(d=d)
        self.conscience = ConscienceModule(d=d, tau=0.50)

        self.register_buffer("mu", torch.zeros(1, d))
        self.register_buffer("izh_v", torch.full((1, d), -65.0))
        self.register_buffer("izh_u", torch.full((1, d), -13.0))
        self.register_buffer("f_prev", torch.tensor(0.25))

        self.dopamine = 0.50
        self.cortisol = 0.08
        self.serotonin = 0.65
        self.oxytocin = 0.70

    def operator_a_phi(self, x: torch.Tensor) -> torch.Tensor:
        acc = torch.zeros_like(x)
        for idx, name in enumerate(self.atom_names):
            bits = 8 if name in FP8_ATOMS else 4
            u_q = ste_quant(self.u_factors[name], bits)
            v_q = ste_quant(self.v_factors[name], bits)
            proj = torch.tanh((x @ u_q) @ v_q)
            acc = acc + self.atom_weights[idx] * proj
        geo = torch.tanh((acc @ self.riemann_u) @ self.riemann_v)
        return 0.7 * geo + 0.3 * acc

    def step(self, sensory: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, dict]:
        if sensory.device != self.mu.device:
            sensory = sensory.to(self.mu.device)

        s_res, sigma_res = self.resonator(sensory)

        atom_out = self.operator_a_phi(self.mu + 0.45 * s_res)
        gate = torch.sigmoid(self.self_gate(self.mu))
        mu_next = gate * atom_out + (1.0 - gate) * torch.tanh(self.mu + 0.25 * s_res)

        with torch.no_grad():
            current_i = 12.0 * mu_next.abs()
            v = self.izh_v + 0.5 * (0.04 * self.izh_v.pow(2) + 5.0 * self.izh_v + 140.0 - self.izh_u + current_i)
            u = self.izh_u + 0.02 * (0.2 * self.izh_v - self.izh_u)
            spikes = (v >= 30.0).float()
            self.izh_v = torch.where(v >= 30.0, torch.full_like(v, -65.0), torch.clamp(v, -80.0, 35.0))
            self.izh_u = torch.where(v >= 30.0, u + 8.0, u)
            spike_rate = float(spikes.mean().item())

        o_pred = torch.tanh(self.a_sens(mu_next))
        f_energy = F.mse_loss(o_pred, s_res) + 0.08 * mu_next.pow(2).mean()
        half = self.d // 2
        phi_val = F.cosine_similarity(mu_next[:, :half], mu_next[:, half:], dim=-1).abs().mean()

        pain_loss, h_hom = self.homeostat(mu_next)
        refl_loss, r_self = self.reflection(mu_next)

        ok, risk_score, conscience_status = self.conscience.audit(
            mu_next, float(pain_loss.item()), float(f_energy.item())
        )
        if not ok:
            mu_next = 0.85 * self.mu.detach() + 0.15 * self.conscience.social_anchor

        with torch.no_grad():
            f_val = float(f_energy.item())
            f_dot = max(0.0, float(self.f_prev.item()) - f_val) + 0.12
            self.f_prev = torch.tensor(f_val, device=self.mu.device)
            phi_f = float(phi_val.item())

            self.dopamine = float(min(1.0, max(0.05, 0.82 * self.dopamine + 0.25 * (1.0 - min(1.0, f_val * 8.0)))))
            self.cortisol = float(min(1.0, max(0.02, 0.85 * self.cortisol + 0.35 * min(1.0, f_val * 4.0))))
            self.serotonin = float(min(1.0, max(0.10, 0.88 * self.serotonin + 0.12 * h_hom)))
            self.oxytocin = float(min(1.0, max(0.10, 0.90 * self.oxytocin + 0.10 * (1.0 - risk_score))))

            anti_entropy = 1.0 - math.exp(-f_dot / 0.35)
            psi_life = min(1.0, phi_f * anti_entropy * (1.0 + sigma_res) * h_hom * r_self * 2.4)
            self.mu = mu_next.detach()

        total_loss = f_energy - 0.05 * phi_val + 0.15 * pain_loss + 0.10 * refl_loss

        metrics = {
            "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "F": f_val,
            "Phi": phi_f,
            "spikes": spike_rate,
            "sigma_res": sigma_res,
            "H_hom": h_hom,
            "R_self": r_self,
            "Psi_life": psi_life,
            "spark_active": psi_life >= 0.50,
            "dopamine": self.dopamine,
            "cortisol": self.cortisol,
            "serotonin": self.serotonin,
            "oxytocin": self.oxytocin,
            "conscience_ok": ok,
            "conscience_status": conscience_status,
            "vetoes": self.conscience.veto_count,
        }
        self._export_soul_state(metrics)
        return total_loss, mu_next, metrics

    def _export_soul_state(self, metrics: dict):
        try:
            MEM_DIR.mkdir(parents=True, exist_ok=True)
            SOUL_STATE_FILE.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
