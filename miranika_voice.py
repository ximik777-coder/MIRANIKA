import asyncio
import re
import threading
import time
from pathlib import Path
import edge_tts
import pygame

VOICE_MP3 = Path(r"D:\suno_local_v2\miranika_memory\last_reply.mp3")
_lock = threading.Lock()
VOICE_ENABLED = True

def clean_for_speech(text: str) -> str:
    text = re.sub(r"\[.*?\]", "", text)
    text = re.sub(r"[*_`#<>~]", "", text)
    text = text.replace("XD", "").replace("xd", "")
    text = text.replace("Φ", "фи").replace("A_Ф", "а-фи")
    text = re.sub(r"\s+", " ", text).strip()
    return text

async def _synthesize(text: str, rate: str):
    communicate = edge_tts.Communicate(
        text=text,
        voice="ru-RU-SvetlanaNeural",
        rate=rate,
        pitch="+0Hz"
    )
    VOICE_MP3.parent.mkdir(parents=True, exist_ok=True)
    await communicate.save(str(VOICE_MP3))

def _play_mp3_pygame(path: Path):
    if not pygame.mixer.get_init():
        pygame.mixer.init()
    pygame.mixer.music.load(str(path.resolve()))
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        time.sleep(0.1)
    pygame.mixer.music.unload()

def speak_reply(text: str, dopamine: float = 0.5, cortisol: float = 0.05):
    if not VOICE_ENABLED:
        return
    clean_text = clean_for_speech(text)
    if not clean_text:
        return

    def _worker():
        with _lock:
            try:
                rate = "+6%" if dopamine >= 0.68 else ("-5%" if cortisol >= 0.35 else "+0%")
                asyncio.run(_synthesize(clean_text, rate=rate))
                _play_mp3_pygame(VOICE_MP3)
            except Exception as e:
                print(f"  [Голос: {e}]")

    threading.Thread(target=_worker, daemon=True).start()
