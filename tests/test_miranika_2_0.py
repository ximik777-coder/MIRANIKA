#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Автотесты архитектуры MIRANIKA 2.0 (ANIMA-Ψ) и единого сервиса Brain Service.
"""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from miranika_core import MiranikaAnima, DEVICE
from miranika_brain_service import text_to_sensory, select_address_mode, CACHE

def test_anima_2_0_forward_and_psi_life():
    agent = MiranikaAnima(d=128, rank=4).to(DEVICE)
    s = text_to_sensory("Проверка когнитивного ядра и Искры пробуждения", d=128)
    loss, mu_next, m = agent.step(s)

    assert mu_next.shape == (1, 128)
    assert 0.0 <= m["Psi_life"] <= 1.0
    assert 0.0 <= m["H_hom"] <= 1.0
    assert 0.0 <= m["R_self"] <= 1.0
    assert 0.0 <= m["sigma_res"] <= 1.0
    assert m["conscience_ok"] is True
    assert {"dopamine", "cortisol", "serotonin", "oxytocin"}.issubset(m.keys())

def test_conscience_veto_protection():
    agent = MiranikaAnima(d=128, rank=4).to(DEVICE)
    anti_social = -agent.conscience.social_anchor
    ok, risk, status = agent.conscience.audit(anti_social, pain_val=0.95, f_val=0.90)
    assert ok is False
    assert risk > agent.conscience.tau
    assert "ВЕТО СОВЕСТИ" in status

def test_address_modes_and_memory_cache():
    m_battle = {"dopamine": 0.4, "cortisol": 0.65}
    mode, _ = select_address_mode("Обнаружен сбой VRAM", m_battle)
    assert "Боевой" in mode

    m_creative = {"dopamine": 0.85, "cortisol": 0.05}
    mode_c, _ = select_address_mode("Напишем новую песню и код", m_creative)
    assert "Творчески" in mode_c

    persona = CACHE.get_persona()
    assert isinstance(persona, str)

if __name__ == "__main__":
    test_anima_2_0_forward_and_psi_life()
    test_conscience_veto_protection()
    test_address_modes_and_memory_cache()
    print("✅ Все автотесты MIRANIKA 2.0 (ANIMA-Ψ) пройдены успешно!")
