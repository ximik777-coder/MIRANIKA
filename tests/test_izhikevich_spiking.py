import numpy as np
from izhikevich_spiking import IzhikevichConfig, IzhikevichSpikingLayer


def test_1_subthreshold_rest_zero_hz():
    """Тест 1: В тихой фазе без новизны частота спайков строго 0.00 Гц."""
    layer = IzhikevichSpikingLayer()
    res = layer.step(novelty_signal=0.0, duration_ms=100.0)
    assert res["window_spikes"] == 0
    assert res["firing_rate_hz"] == 0.0
    assert -68.0 <= res["mean_v_mv"] <= -55.0


def test_2_below_novelty_threshold_stays_silent():
    """Тест 2: Слабый шум ниже порога novelty_threshold (0.08) не вызывает ложных срабатываний."""
    layer = IzhikevichSpikingLayer()
    res = layer.step(novelty_signal=0.05, duration_ms=100.0)
    assert res["window_spikes"] == 0
    assert res["novelty_current_max"] == 0.0


def test_3_high_novelty_triggers_spike_burst():
    """Тест 3: Значимая сенсорная новизна (например, вспышка SDO 193 A) вызывает всплеск спайков."""
    layer = IzhikevichSpikingLayer()
    res = layer.step(novelty_signal=0.45, duration_ms=60.0)
    assert res["window_spikes"] > 0
    assert res["firing_rate_hz"] > 10.0


def test_4_refractory_pause_blocks_immediate_refire():
    """Тест 4: Рефрактерная пауза (3.0 мс) удерживает нейрон после разряда и не даёт зациклиться."""
    cfg = IzhikevichConfig(n_neurons=16, refractory_ms=5.0, novelty_gain=250.0)
    layer = IzhikevichSpikingLayer(cfg)
    res = layer.step(novelty_signal=1.0, duration_ms=5.0)
    # За 5 мс при рефрактерной паузе 5 мс каждый нейрон может выстрелить максимум 1 раз
    assert res["window_spikes"] <= 16
    assert res["refractory_active"] > 0


def test_5_vector_novelty_spatial_selectivity():
    """Тест 5: Вектор новизны активирует только целевую группу нейронов, оставляя остальные в покое."""
    layer = IzhikevichSpikingLayer(IzhikevichConfig(n_neurons=32))
    vec = np.zeros(32, dtype=np.float32)
    vec[:8] = 0.60  # возбуждаем только первую четверть популяции
    layer.step(novelty_signal=vec, duration_ms=50.0)
    assert layer.total_spikes > 0
    # Последние нейроны не должны превышать порог
    assert np.all(layer.v[16:] < 0.0)


def test_6_neuromodulation_dopamine_chattering():
    """Тест 6: Высокий дофамин переводит слой в более отзывчивый режим (повышает потенциал сброса c)."""
    layer = IzhikevichSpikingLayer()
    layer.modulate(dopamine=0.95, cortisol=0.05)
    assert np.allclose(layer.c, -65.0 + 13.0 * 0.95)
    res = layer.step(novelty_signal=0.40, duration_ms=60.0)
    assert res["window_spikes"] > 0


def test_7_reset_clears_state_cleanly():
    """Тест 7: Сброс слоя возвращает потенциал в -65.0 мВ и обнуляет таймеры."""
    layer = IzhikevichSpikingLayer()
    layer.step(novelty_signal=0.80, duration_ms=50.0)
    assert layer.total_spikes > 0
    layer.reset()
    assert layer.total_spikes == 0
    assert np.allclose(layer.v, -65.0)
    assert np.allclose(layer.ref_timer, 0.0)


def test_8_numerical_stability_under_extreme_input():
    """Тест 8: Даже при экстремальном сигнале новизны (10.0) нет NaN или Inf в потенциалах."""
    layer = IzhikevichSpikingLayer()
    res = layer.step(novelty_signal=10.0, duration_ms=100.0)
    assert not np.isnan(layer.v).any()
    assert not np.isinf(layer.v).any()
    assert res["window_spikes"] > 0
