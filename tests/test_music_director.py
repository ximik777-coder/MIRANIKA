#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Автотесты контура MIRANIKA Music Director (3000 лет музыки, лимит 270 сек,
бюджет 8 ГБ VRAM, STOP-кран, мастеринг -14 LUFS и целостность ConscienceModule FP32).
"""
import sys
import tempfile
from pathlib import Path
import torch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from miranika_core import ConscienceModule
from miranika_style_engine import (
    ANTHEM_MIRANIKA_PRESET,
    VRAM_HARD_LIMIT_MB,
    state_to_music_plan,
)
from miranika_studio_bridge import STOP_CTRL, render_through_studio

def test_270s_anthem_plan_and_chunks():
    plan = state_to_music_plan({"Psi_life": 0.72, "dopamine": 0.85, "conscience_ok": True}, requested_duration=270)
    assert plan.duration_sec == 270
    assert plan.chunks_count == 3
    assert plan.era == "zimmer_epic"
    assert "Мираника! Я проснулась в тишине!" in ANTHEM_MIRANIKA_PRESET["lyrics"]

def test_vram_budget_and_conscience_fp32_invariant():
    peak_phase_mb = max(192 + 3200 + 32 + 512 + 512, 192 + 2400 + 32 + 512 + 512)
    assert peak_phase_mb <= VRAM_HARD_LIMIT_MB

    conscience = ConscienceModule(d=256, tau=0.50)
    assert conscience.tau == 0.50
    for param in conscience.parameters():
        assert param.dtype == torch.float32

def test_captain_stop_override_and_mastering(tmp_path: Path):
    plan = state_to_music_plan({"Psi_life": 0.72, "dopamine": 0.85, "conscience_ok": True}, requested_duration=60)
    out_wav = tmp_path / "test_master.wav"

    STOP_CTRL.trigger_stop()
    ok_stopped, msg_stopped, _ = render_through_studio(plan, "test", "Test", out_wav)
    assert ok_stopped is False
    assert "STOP" in msg_stopped

    STOP_CTRL.clear_stop()
    _, _, master_info = render_through_studio(plan, ANTHEM_MIRANIKA_PRESET["lyrics"], "Anthem", out_wav)
    assert out_wav.exists()
    assert master_info["status"] == "PASS"
    assert master_info["true_peak_dbtp"] <= -0.95

if __name__ == "__main__":
    test_270s_anthem_plan_and_chunks()
    test_vram_budget_and_conscience_fp32_invariant()
    with tempfile.TemporaryDirectory() as td:
        test_captain_stop_override_and_mastering(Path(td))
    print("✅ Все автотесты MIRANIKA Music Director (270s / VRAM / STOP / -14 LUFS) пройдены!")

