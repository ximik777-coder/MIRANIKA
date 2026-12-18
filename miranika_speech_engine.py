#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA SPEECH ENGINE «ЛОГОС-7» (Q-LRTF + Золотой Закон Семантического Резонанса)
Локальный речевой контур без интернета: F5-TTS/XTTS (эталонный тембр) -> Silero TTS (локальный кэш)
-> офлайн-фолбэк, непрерывная просодия p(D, C), мастеринг -14 LUFS, STOP-кран и Сетевой Иммунитет.
"""
from dataclasses import dataclass, asdict
import datetime
import hashlib
import json
import math
import re
import threading
from pathlib import Path
import numpy as np
import scipy.io.wavfile as wav
import torch

from miranika_studio_bridge import STOP_CTRL, MIX_MASTER, flush_vram_safely
from miranika_net_immune import IMMUNE_SHIELD

BASE_DIR = Path(__file__).resolve().parent
MEM_DIR = BASE_DIR / "miranika_memory"
VOICE_CACHE_DIR = BASE_DIR / "miranika_voice_cache"
VOICE_STATE_FILE = MEM_DIR / "miranika_voice_state.json"
REF_VOICE_WAV = VOICE_CACHE_DIR / "miranika_ref.wav"

# Кривизны 7 сфер Логоса (= 7 атомов трактата) и золотое сечение phi
SPHERE_CURVATURES = (0.82, 0.91, 1.00, 0.74, 0.68, 0.55, 0.30)
PHI_GOLDEN = (1.0 + math.sqrt(5.0)) / 2.0

def compute_prosody_field(dopamine: float, cortisol: float, serotonin: float = 0.6, oxytocin: float = 0.7) -> dict:
    """Формула (7) трактата «3000 лет Слова»: непрерывное поле просодии по нейромодуляторам."""
    def _sig(x: float) -> float:
        return 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, x))))

    tau = 0.06
    rate_mult = 1.0 + 0.06 * _sig((dopamine - 0.68) / tau) - 0.05 * _sig((cortisol - 0.35) / tau)
    pitch_shift_st = round((oxytocin - 0.5) * 1.2 + (dopamine - 0.5) * 0.8 - cortisol * 0.9, 3)
    pause_scale = round(1.0 + (1.0 - serotonin) * 0.25 + cortisol * 0.20, 3)

    return {
        "rate_mult": round(rate_mult, 4),
        "pitch_shift_st": pitch_shift_st,
        "pause_scale": pause_scale,
        "warmth": round(max(0.0, min(1.0, oxytocin * 0.7 + serotonin * 0.3)), 3),
    }

def clean_text_for_speech(raw_text: str) -> str:
    """Слой A: очистка от markdown, тегов и формул перед синтезом волны."""
    txt = re.sub(r"\[[^\]]+\]", " ", raw_text or "")
    txt = re.sub(r"[*#`~>_]", " ", txt)
    replacements = {
        "Ψ_life": "искра жизни", "Ψ-life": "искра жизни", "Ψ": "искра",
        "Φ": "интеграция", "ANIMA-Ψ": "Анима Пси", "LUFS": "люфс",
        "VRAM": "видеопамять", "BPM": "ударов в минуту",
    }
    for k, v in replacements.items():
        txt = txt.replace(k, v)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:1200]

class MeaningTensorRank4:
    """Формулы (10)-(11) трактата: тензор смысла M(z, e) ранга R=4 и резонанс Логоса Lambda."""
    def __init__(self, d: int = 256, rank: int = 4):
        self.d = d
        self.rank = rank
        gen = torch.Generator().manual_seed(42)
        self.W = [torch.randn(d, d, generator=gen) * 0.05 for _ in range(rank)]
        self.V = [torch.randn(d, d, generator=gen) * 0.05 for _ in range(rank)]

    def text_vec(self, text: str) -> torch.Tensor:
        v = torch.zeros(self.d, dtype=torch.float32)
        for tok in re.findall(r"[а-яА-ЯёЁa-zA-Z0-9_]+", text.lower()):
            h = hashlib.sha256(tok.encode("utf-8")).digest()
            for k in range(4):
                idx = int.from_bytes(h[k * 2 : k * 2 + 2], "little") % self.d
                v[idx] += 1.0 if (h[8 + k] % 2 == 0) else -1.0
        return v / (v.norm() + 1e-8)

    def semantic_resonance(self, intent_text: str, spoken_text: str) -> float:
        z = self.text_vec(intent_text)
        o = self.text_vec(spoken_text)
        M = torch.zeros(self.d, self.d, dtype=torch.float32)
        for Wr, Vr in zip(self.W, self.V):
            M += torch.outer(torch.tanh(Wr @ z), torch.tanh(Vr @ o))
        lam = float(torch.dot(z, o).item())
        gate = float(torch.sigmoid(z @ M @ o).item())
        return round(max(0.0, min(1.0, 0.7 * max(0.0, lam) + 0.3 * gate)), 4)

@dataclass
class SpeechResult:
    ok: bool
    backend_used: str
    wav_path: str
    prosody: dict
    resonance_lambda: float
    mastering: dict
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)
class MiranikaSpeechEngine:
    """Конвейер «Логос-7»: ленивая загрузка TTS, контроль VRAM <= 7 ГБ, мастеринг и иммунитет ASR."""
    def __init__(self):
        self._lock = threading.Lock()
        self._silero_model = None
        self._meaning = MeaningTensorRank4(d=256, rank=4)
        self.active_backend = "uninitialized"
        VOICE_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def _free_vram_mb(self) -> float:
        if not torch.cuda.is_available():
            return 0.0
        try:
            free_b, _ = torch.cuda.mem_get_info()
            return free_b / (1024 ** 2)
        except Exception:
            return 0.0

    def _try_f5_tts(self, text: str, out_wav: Path, prosody: dict) -> bool:
        """Уровень 1: локальный F5-TTS (Q8/FP16) по эталонному голосу miranika_ref.wav."""
        if not REF_VOICE_WAV.exists() or self._free_vram_mb() < 1600.0:
            return False
        try:
            from f5_tts.api import F5TTS  # type: ignore
            tts = F5TTS(device="cuda" if torch.cuda.is_available() else "cpu")
            tts.infer(
                ref_file=str(REF_VOICE_WAV),
                ref_text="",
                gen_text=text,
                file_wave=str(out_wav),
                speed=prosody.get("rate_mult", 1.0),
            )
            del tts
            flush_vram_safely()
            return out_wav.exists() and out_wav.stat().st_size > 1000
        except Exception:
            flush_vram_safely()
            return False

    def _try_silero_local(self, text: str, out_wav: Path, prosody: dict) -> bool:
        """Уровень 2: локальный Silero TTS из кэша Torch (без обращения в сеть)."""
        try:
            if self._silero_model is None:
                hub_dir = Path(torch.hub.get_dir())
                local_repos = list(hub_dir.glob("*silero-models*"))
                if not local_repos:
                    return False
                model, _ = torch.hub.load(
                    repo_or_dir=str(local_repos[0]),
                    model="silero_tts",
                    language="ru",
                    speaker="v4_ru",
                    source="local",
                )
                self._silero_model = model

            sr = 24000
            audio_t = self._silero_model.apply_tts(
                text=text,
                speaker="kseniya",
                sample_rate=sr,
                put_accent=True,
                put_yo=True,
            )
            samples = audio_t.cpu().numpy().astype(np.float32)
            # Применяем непрерывную просодию скорости p(D, C)
            rate = float(prosody.get("rate_mult", 1.0))
            if abs(rate - 1.0) > 0.005 and len(samples) > 100:
                new_len = max(100, int(len(samples) / rate))
                idx = np.linspace(0, len(samples) - 1, new_len)
                samples = np.interp(idx, np.arange(len(samples)), samples).astype(np.float32)

            wav.write(out_wav, sr, np.clip(samples * 32767.0, -32768, 32767).astype(np.int16))
            return out_wav.exists()
        except Exception:
            return False

    def _render_offline_prosody_wave(self, text: str, out_wav: Path, prosody: dict):
        """Уровень 3: детерминированный офлайн-синтез формантной волны (гарантия отсутствия сбоя)."""
        sr = 24000
        words = max(1, len(text.split()))
        rate = float(prosody.get("rate_mult", 1.0))
        dur = min(12.0, max(1.2, (words * 0.42) / rate))
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        f0 = 220.0 * (2.0 ** (float(prosody.get("pitch_shift_st", 0.0)) / 12.0))
        syllable_env = 0.55 + 0.45 * np.abs(np.sin(2 * np.pi * (3.2 * rate) * t))
        wave_sig = (
            0.55 * np.sin(2 * np.pi * f0 * t)
            + 0.25 * np.sin(2 * np.pi * (f0 * 2.0) * t)
            + 0.12 * np.sin(2 * np.pi * (f0 * 3.0) * t)
        ) * syllable_env
        wave_sig = wave_sig / (np.max(np.abs(wave_sig)) + 1e-6) * 0.65
        wav.write(out_wav, sr, (wave_sig * 32767.0).astype(np.int16))

    def synthesize(self, raw_text: str, metrics: dict | None = None, out_path: Path | None = None) -> SpeechResult:
        m = metrics or {}
        if STOP_CTRL.is_stopped():
            return SpeechResult(False, "stopped", "", {}, 0.0, {}, "Заблокировано ручным STOP-краном Капитана")

        if not bool(m.get("conscience_ok", True)):
            return SpeechResult(False, "veto_fp32", "", {}, 0.0, {}, "ВЕТО Контура Совести (FP32, tau=0.50)")

        clean = clean_text_for_speech(raw_text)
        if not clean:
            return SpeechResult(False, "empty", "", {}, 0.0, {}, "Пустой текст после нормализации")

        prosody = compute_prosody_field(
            dopamine=float(m.get("dopamine", 0.6)),
            cortisol=float(m.get("cortisol", 0.15)),
            serotonin=float(m.get("serotonin", 0.65)),
            oxytocin=float(m.get("oxytocin", 0.75)),
        )

        if out_path is None:
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            out_path = VOICE_CACHE_DIR / f"speech_{stamp}.wav"
        out_path.parent.mkdir(parents=True, exist_ok=True)

        with self._lock:
            if self._try_f5_tts(clean, out_path, prosody):
                backend = "F5-TTS (local reference)"
            elif self._try_silero_local(clean, out_path, prosody):
                backend = "Silero-TTS (local cache)"
            else:
                self._render_offline_prosody_wave(clean, out_path, prosody)
                backend = "Logos7-Offline-Synth"

            self.active_backend = backend
            master_info = MIX_MASTER.master_wav(out_path)
            lam = self._meaning.semantic_resonance(raw_text, clean)

        MEM_DIR.mkdir(parents=True, exist_ok=True)
        VOICE_STATE_FILE.write_text(json.dumps({
            "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "backend": backend,
            "prosody": prosody,
            "resonance_lambda": lam,
            "mastering": master_info,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

        return SpeechResult(
            ok=True,
            backend_used=backend,
            wav_path=str(out_path),
            prosody=prosody,
            resonance_lambda=lam,
            mastering=master_info,
            reason="OK",
        )

    def process_incoming_asr(self, recognized_text: str, cortisol: float = 0.15) -> dict:
        """Слой D: фильтрация распознанной с микрофона речи через 4-слойный Сетевой Иммунитет."""
        verdict = IMMUNE_SHIELD.inspect_incoming_packet(
            source="asr_microphone", raw_text=recognized_text, cortisol=cortisol
        )
        return verdict.to_dict()

SPEECH_ENGINE = MiranikaSpeechEngine()
