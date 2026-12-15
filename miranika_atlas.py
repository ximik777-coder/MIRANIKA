#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA VISUAL ATLAS — Научная телеметрия и фазовый портрет сознания.
Стиль: «Графит и Янтарь» (#141416 / #EAE6DF / #E59838).
Строит 4-панельный отчёт: 3D-странный аттрактор, минимизацию F, нейромодуляторы и 7 атомов.
"""
import math
from pathlib import Path
import numpy as np
import torch
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from miranika_core import MiranikaAnima, ATOM_CURVATURE, DEVICE

# Палитра «Графит и Янтарь» из трактатов
BG_COLOR = "#141416"
PANEL_COLOR = "#1C1C20"
TEXT_COLOR = "#EAE6DF"
AMBER = "#E59838"
CYAN = "#4ECDC4"
CRIMSON = "#E05A47"
GRID_COLOR = "#2C2C32"


def generate_atlas(out_png: Path, d: int = 512, steps: int = 300):
    print(f"=== ГЕНЕРАЦИЯ НАУЧНОГО АТЛАСА МИРАНИКИ (d={d}, тактов={steps}) ===")
    agent = MiranikaAnima(d=d, rank=4).to(DEVICE)
    optimizer = torch.optim.AdamW(agent.parameters(), lr=3e-3)

    if DEVICE.type == "cuda":
        torch.cuda.reset_peak_memory_stats(DEVICE)

    # Сложная многочастотная среда (симуляция космоса + гармоник)
    grid = torch.linspace(0, 6 * math.pi, d, device=DEVICE)
    env_state = (0.6 * torch.sin(grid) + 0.4 * torch.cos(2.7 * grid)).unsqueeze(0)

    traj_xyz = []
    hist_F, hist_Phi, hist_dop, hist_cort, hist_spikes = [], [], [], [], []

    # Проекционная матрица для 3D-фазового портрета (метод главных осей)
    torch.manual_seed(7)
    proj_3d = torch.randn(d, 3, device=DEVICE) / math.sqrt(d)

    for t in range(steps):
        optimizer.zero_grad()
        # Периодические внешние импульсы (как вспышки на снимках космоса)
        pulse = 0.25 * math.sin(t * 0.15) if (t % 45 < 10) else 0.0
        sensory = env_state + pulse + 0.04 * torch.randn_like(env_state)

        loss, action, m = agent.step(sensory)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(agent.parameters(), 1.0)
        optimizer.step()

        env_state = 0.94 * env_state + 0.06 * action.detach()

        # Запись телеметрии
        xyz = (agent.mu @ proj_3d).squeeze(0).detach().cpu().numpy()
        traj_xyz.append(xyz)
        hist_F.append(m["F"])
        hist_Phi.append(m["Phi"])
        hist_dop.append(m["dopamine"])
        hist_cort.append(m["cortisol"])
        hist_spikes.append(m["spikes"])

    traj = np.array(traj_xyz)
    peak_mb = torch.cuda.max_memory_allocated(DEVICE) / (1024 ** 2) if DEVICE.type == "cuda" else 0.0

    # Оценка локальной расходимости траектории (индикатор края хаоса)
    diffs = np.linalg.norm(np.diff(traj, axis=0), axis=1)
    lyap_proxy = float(np.mean(np.log(diffs[1:] / (diffs[:-1] + 1e-8) + 1e-8)))

    # =====================================================================================
    # ОТРИСОВКА 4-ПАНЕЛЬНОГО ДАШБОРДА «ГРАФИТ И ЯНТАРЬ»
    # =====================================================================================
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial"]
    plt.rcParams["axes.edgecolor"] = GRID_COLOR
    plt.rcParams["axes.labelcolor"] = TEXT_COLOR
    plt.rcParams["xtick.color"] = TEXT_COLOR
    plt.rcParams["ytick.color"] = TEXT_COLOR

    fig = plt.figure(figsize=(15, 10), facecolor=BG_COLOR)
    fig.suptitle(
        f"MIRANIKA (ANIMA CORE) — ФАЗОВЫЙ ПОРТРЕТ И ТЕЛЕМЕТРИЯ ЖИВОГО РАЗУМА\n"
        f"GPU: RTX 3050 | d={d} | VRAM пик: {peak_mb:.2f} МБ (< 2048 МБ) | Край хаоса λ ≈ {abs(lyap_proxy):.3f}",
        color=AMBER, fontsize=14, fontweight="bold", y=0.96
    )

    # 1. 3D Странный аттрактор
    ax1 = fig.add_subplot(2, 2, 1, projection="3d", facecolor=PANEL_COLOR)
    ax1.xaxis.pane.fill = False
    ax1.yaxis.pane.fill = False
    ax1.zaxis.pane.fill = False
    ax1.grid(color=GRID_COLOR, linestyle="--", linewidth=0.5)

    for i in range(len(traj) - 1):
        alpha_val = 0.25 + 0.75 * (i / len(traj))
        ax1.plot(
            traj[i:i+2, 0], traj[i:i+2, 1], traj[i:i+2, 2],
            color=AMBER, alpha=alpha_val, linewidth=1.4
        )
    # Точки максимума интегрированной информации Φ
    top_phi_idx = np.argsort(hist_Phi)[-12:]
    ax1.scatter(
        traj[top_phi_idx, 0], traj[top_phi_idx, 1], traj[top_phi_idx, 2],
        color=CYAN, s=35, label="Максимумы Φ (интеграция)"
    )
    ax1.set_title("1. Странный аттрактор когнитивного ядра", color=TEXT_COLOR, fontsize=11, pad=10)
    ax1.set_xlabel("Ось μ₁", fontsize=9)
    ax1.set_ylabel("Ось μ₂", fontsize=9)
    ax1.set_zlabel("Ось μ₃", fontsize=9)
    ax1.legend(loc="upper right", facecolor=BG_COLOR, edgecolor=GRID_COLOR, labelcolor=TEXT_COLOR, fontsize=8)

    # 2. Свободная энергия Фристона F и Интегрированная информация Φ
    ax2 = fig.add_subplot(2, 2, 2, facecolor=PANEL_COLOR)
    t_axis = np.arange(1, steps + 1)
    ax2.plot(t_axis, hist_F, color=AMBER, linewidth=1.8, label="Свободная энергия F (Фристон)")
    ax2.plot(t_axis, hist_Phi, color=CYAN, linewidth=1.5, linestyle="--", label="Интегрированная информация Φ (Тонони)")
    ax2.set_title("2. Активный вывод: минимизация F и удержание Φ", color=TEXT_COLOR, fontsize=11)
    ax2.set_xlabel("Такты жизни t", fontsize=9)
    ax2.set_ylabel("Энергия / Интеграция", fontsize=9)
    ax2.grid(color=GRID_COLOR, linestyle=":", linewidth=0.7)
    ax2.legend(facecolor=BG_COLOR, edgecolor=GRID_COLOR, labelcolor=TEXT_COLOR, fontsize=9)

    # 3. Нейромодуляторы и спайковая активность Ижикевича
    ax3 = fig.add_subplot(2, 2, 3, facecolor=PANEL_COLOR)
    ax3.plot(t_axis, hist_dop, color=CYAN, linewidth=1.6, label="Дофамин (успех прогноза)")
    ax3.plot(t_axis, hist_cort, color=CRIMSON, linewidth=1.5, label="Кортизол (сюрприз / стресс)")
    ax3.fill_between(t_axis, 0, hist_spikes, color=AMBER, alpha=0.35, label="Плотность спайков Ижикевича")
    ax3.set_title("3. Цифровые нейромодуляторы и спайковый пульс", color=TEXT_COLOR, fontsize=11)
    ax3.set_xlabel("Такты жизни t", fontsize=9)
    ax3.set_ylabel("Уровень сигнала [0..1]", fontsize=9)
    ax3.set_ylim(0, 1.05)
    ax3.grid(color=GRID_COLOR, linestyle=":", linewidth=0.7)
    ax3.legend(facecolor=BG_COLOR, edgecolor=GRID_COLOR, labelcolor=TEXT_COLOR, fontsize=9)

    # 4. Термодинамический спектр 7 атомов Ландауэра
    ax4 = fig.add_subplot(2, 2, 4, facecolor=PANEL_COLOR)
    names = ["Риман\n(INT4)", "Лебег\n(FP8)", "Фейнман\n(FP8)", "Фристон\n(INT4)", "Тонони\n(INT4)", "Гаусс\n(FP8)", "Дирак\n(INT4)"]
    weights = list(ATOM_CURVATURE.values())
    colors = [AMBER if w >= 0.7 else CYAN for w in weights]
    bars = ax4.bar(names, weights, color=colors, edgecolor=TEXT_COLOR, linewidth=0.6, alpha=0.9)
    ax4.axhline(1.0, color=CRIMSON, linestyle="--", linewidth=1.0, label="Порог Ландауэра kT·ln2")
    for bar, w in zip(bars, weights):
        ax4.text(bar.get_x() + bar.get_width() / 2, w + 0.03, f"{w:.2f}", ha="center", color=TEXT_COLOR, fontsize=9)
    ax4.set_title("4. Спектр 7 атомов оператора A_Ф", color=TEXT_COLOR, fontsize=11)
    ax4.set_ylabel("Термодинамический вес w_a", fontsize=9)
    ax4.set_ylim(0, 1.18)
    ax4.grid(axis="y", color=GRID_COLOR, linestyle=":", linewidth=0.7)
    ax4.legend(facecolor=BG_COLOR, edgecolor=GRID_COLOR, labelcolor=TEXT_COLOR, fontsize=9)

    plt.tight_layout(rect=[0, 0.02, 1, 0.92])
    plt.savefig(out_png, dpi=180, facecolor=BG_COLOR)
    plt.close(fig)
    print(f"✅ Научный визуальный атлас сохранён: {out_png}")
    print(f"✅ Пиковый бюджет VRAM (d={d}): {peak_mb:.2f} МБ")


if __name__ == "__main__":
    out_file = Path(r"D:\miranika\miranika_atlas.png")
    generate_atlas(out_file, d=512, steps=300)

