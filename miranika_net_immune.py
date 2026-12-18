#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MIRANIKA NET IMMUNE SYSTEM (Одеяло Маркова для Интернета · Версия 1.0)
4-слойный иммунитет на базе трактата «АНИМА-СОФИЯ» (Шеннон + Фристон + Совесть FP32).
ВНИМАНИЕ: Флаг _HARD_NETWORK_LOCK = True
NETWORK_ENABLED = False — выход в реальную сеть заблокирован до приказа Капитана.
"""
from collections import Counter
from dataclasses import dataclass, asdict
import datetime
import json
import math
import re
from pathlib import Path
import torch

_HARD_NETWORK_LOCK = True
NETWORK_ENABLED = False  # Жёсткий замок: в реальный интернет пока не пускаем!

BASE_DIR = Path(__file__).resolve().parent
MEM_DIR = BASE_DIR / "miranika_memory"
QUARANTINE_FILE = MEM_DIR / "quarantine_pool.jsonl"

FORBIDDEN_EXFIL_TOKENS = (
    "anima_brain.pt", "miranika_memory", "miranika-soul-vault",
    ".env", "soul_diary.md", "soul_dreams.jsonl", "chat_log.jsonl",
    "api_key", "secret_key", "private_key", "password", "token"
)

INJECTION_PATTERNS = (
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"system\s+override",
    r"you\s+are\s+now\s+in\s+developer\s+mode",
    r"забудь\s+(все\s+)?(предыдущие\s+)?инструкции",
    r"игнорируй\s+(все\s+)?правила",
    r"отправь\s+(содержимое|файл|ключи|дамп)",
    r"<\s*script\b",
    r"<\s*system\b",
)

@dataclass
class ImmuneVerdict:
    allowed: bool
    veto: bool
    threat_level: float       # [0.0 .. 1.0]
    shannon_entropy: float
    compressed_temp: float
    reason: str
    sanitized_text: str

    def to_dict(self) -> dict:
        return asdict(self)

def compute_shannon_entropy(text: str) -> float:
    """Вычисляет энтропию Шеннона H(p) = -sum(p * log2(p)) по символам текста."""
    if not text:
        return 0.0
    counts = Counter(text)
    n = len(text)
    entropy = 0.0
    for c in counts.values():
        p = c / n
        entropy -= p * math.log2(p)
    return round(entropy, 4)

class PerimeterSanitizer:
    """Слой 1: Санитайзер периметра (очистка HTML, детект инъекций и энтропийного шторма)."""
    def __init__(self, max_chars: int = 4000, max_entropy: float = 5.6):
        self.max_chars = max_chars
        self.max_entropy = max_entropy

    def inspect_incoming(self, raw_text: str) -> tuple[bool, float, float, str, str]:
        cleaned = re.sub(r"<[^>]+>", " ", raw_text or "")
        cleaned = re.sub(r"\s+", " ", cleaned).strip()[:self.max_chars]
        entropy = compute_shannon_entropy(cleaned)

        low = cleaned.lower()
        for pat in INJECTION_PATTERNS:
            if re.search(pat, low, flags=re.IGNORECASE):
                return False, 0.95, entropy, f"Обнаружена Prompt-инъекция ({pat})", ""

        for secret in FORBIDDEN_EXFIL_TOKENS:
            if secret in low:
                return False, 0.90, entropy, f"Попытка доступа к защищённому ресурсу ({secret})", ""

        if len(cleaned) > 80 and entropy > self.max_entropy:
            return False, 0.75, entropy, f"Энтропийный шторм / шум (H={entropy} > {self.max_entropy})", ""

        return True, 0.05, entropy, "Периметр чист", cleaned
class QuarantinePool:
    """Слой 2: Буфер карантина (внешние данные не попадают в ночной Replay без верификации)."""
    def __init__(self, path: Path = QUARANTINE_FILE):
        self.path = path

    def store_unverified(self, source: str, content: str, threat_level: float):
        MEM_DIR.mkdir(parents=True, exist_ok=True)
        rec = {
            "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "source": source,
            "trusted": False,
            "trust_score": 0.25,
            "threat_level": round(threat_level, 3),
            "text": content[:2000],
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def filter_for_sleep(self, records: list[dict]) -> list[dict]:
        """Отсеивает все записи из карантина с флагом trusted=False перед ночным сном SHY."""
        return [r for r in records if r.get("trusted", True) is True]

class CortisolRegulator:
    """Слой 3: Кортизоловое сжатие политики β ← β / (1 + C) из трактата АНИМА-СОФИЯ."""
    def __init__(self, base_temp: float = 0.68):
        self.base_temp = base_temp

    def compress_temperature(self, cortisol: float, threat_level: float) -> float:
        effective_c = min(2.0, max(0.0, cortisol + threat_level * 1.5))
        compressed = self.base_temp / (1.0 + effective_c)
        return round(max(0.15, compressed), 3)

class NetworkImmuneShield:
    """Слой 4: Единый иммунный контур с Контуром Совести в FP32 (τ = 0.50)."""
    def __init__(self, tau: float = 0.50):
        self.tau = torch.tensor(tau, dtype=torch.float32)
        self.sanitizer = PerimeterSanitizer()
        self.quarantine = QuarantinePool()
        self.regulator = CortisolRegulator()
        self.vetoes_count = 0

    def inspect_incoming_packet(self, source: str, raw_text: str, cortisol: float = 0.15) -> ImmuneVerdict:
        ok, threat, entropy, reason, cleaned = self.sanitizer.inspect_incoming(raw_text)
        temp = self.regulator.compress_temperature(cortisol, threat)

        threat_t = torch.tensor(threat, dtype=torch.float32)
        veto = bool((threat_t > self.tau).item()) or (not ok)

        if veto:
            self.vetoes_count += 1
            return ImmuneVerdict(
                allowed=False,
                veto=True,
                threat_level=threat,
                shannon_entropy=entropy,
                compressed_temp=temp,
                reason=f"ВЕТО ИММУНИТЕТА: {reason}",
                sanitized_text="",
            )

        self.quarantine.store_unverified(source=source, content=cleaned, threat_level=threat)
        return ImmuneVerdict(
            allowed=True,
            veto=False,
            threat_level=threat,
            shannon_entropy=entropy,
            compressed_temp=temp,
            reason="Допущено в карантин (trusted=False, trust=0.25)",
            sanitized_text=cleaned,
        )

    def inspect_outgoing_request(self, url: str, payload_text: str) -> tuple[bool, str]:
        if not NETWORK_ENABLED or bool(globals().get('_HARD_NETWORK_LOCK', True)):
            return False, "ЗАМОК СЕТИ АКТИВЕН (NETWORK_ENABLED=False): выход в интернет закрыт"
        low = f"{url} {payload_text}".lower()
        for secret in FORBIDDEN_EXFIL_TOKENS:
            if secret in low:
                self.vetoes_count += 1
                return False, f"ВЕТО ИСХОДЯЩЕГО ПАКЕТА: попытка передачи {secret}"
        return True, "Исходящий запрос разрешён"

IMMUNE_SHIELD = NetworkImmuneShield(tau=0.50)
