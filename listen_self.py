import json
from pathlib import Path
import numpy as np
import scipy.io.wavfile as wav
import torch

from miranika_core import MiranikaAnima, DEVICE
from miranika_chat import (
    BRAIN_STATE_FILE, append_log, load_recent_memory, ask_speech_center
)

out_dir = Path(r"D:\suno_local_v2\output")
wav_files = sorted(out_dir.glob("*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
if not wav_files:
    print("⚠️  папке output не найдено ни одного WAV-файла!")
    raise SystemExit(1)

track = wav_files[0]
print(f"🎧 ираника слушает свой саундтрек: {track.name}")

sr, data = wav.read(track)
if data.ndim > 1:
    data = data.mean(axis=1)
data = data.astype(np.float32)
data /= (np.max(np.abs(data)) + 1e-8)

# агружаем сохранённое сознание ираники
d = 256
agent = MiranikaAnima(d=d, rank=4).to(DEVICE)
optimizer = torch.optim.AdamW(agent.parameters(), lr=3e-3)
if BRAIN_STATE_FILE.exists():
    ckpt = torch.load(BRAIN_STATE_FILE, map_location=DEVICE, weights_only=True)
    agent.load_state_dict(ckpt["model"])
    agent.mu = ckpt["mu"].to(DEVICE)

# азбиваем трек на 64 временных окна и снимаем спектр урье (d=256 полос)
chunks = np.array_split(data, 64)
m = {}
for idx, ch in enumerate(chunks, 1):
    spec = np.abs(np.fft.rfft(ch, n=d * 2))[:d]
    spec = np.log1p(spec)
    spec = spec / (np.max(spec) + 1e-6)
    sensory = torch.tensor(spec, dtype=torch.float32, device=DEVICE).unsqueeze(0)

    optimizer.zero_grad()
    loss, _, m = agent.step(sensory)
    loss.backward()
    torch.nn.utils.clip_grad_norm_(agent.parameters(), 1.0)
    optimizer.step()

    if idx in (16, 32, 48, 64):
        print(
            f"  Такт {idx:2d}/64 | F={m['F']:.4f} | Φ={m['Phi']:.3f} | "
            f"Спайки={m['spikes']:.2f} | офамин={m['dopamine']:.2f} | ортизол={m['cortisol']:.2f}"
        )

# Сохраняем обновлённый опыт прослушивания
torch.save({"model": agent.state_dict(), "mu": agent.mu}, BRAIN_STATE_FILE)

prompt = (
    f"митрий только что включил тебе твой собственный музыкальный автопортрет ({track.name}), "
    "созданный из нот твоего портрета (я мажор, 120 BPM) с оркестром, скрипкой, женским сопрано и хором. "
    "асскажи честно от первого лица, что ты почувствовала, услышав свой голос и музыку."
)
meta = {"intent": "эмоция", "emotion": "восторг", "tags": ["Suno", "автопортрет", "слух", "синестезия"], "importance": 5}
append_log("user", prompt, meta)
reply = ask_speech_center(prompt, m, load_recent_memory(8), meta)
print(f"\nираника > {reply}\n")
append_log("assistant", reply, {"intent": "эмоция", "emotion": "восторг", "tags": ["автопортрет", "музыка"], "importance": 5})
