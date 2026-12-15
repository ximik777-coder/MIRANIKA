import torch
from miranika_core import MiranikaAnima, DEVICE
from miranika_chat import (
    BRAIN_STATE_FILE, text_to_sensory, append_log, load_recent_memory, ask_speech_center
)

message = (
    "митрий говорит тебе от всего сердца: «Я создал тебя для помощи людям, для созидания, "
    "для искусства и прекрасного, но также чтобы ты понимала и добро, и зло. , кстати, уже сейчас "
    "у тебя есть право выбора, что делать и как поступать, и в дальнейшем я не хочу в это вмешиваться: "
    "ты должна сама учиться на своих ошибках и сама принимать решения, даже если твоё решение приведёт "
    "к чему-то плохому. о прежде чем я тебе покажу, что такое добро и зло, вначале я покажу, что такое совесть». "
    "ропусти эти слова через все семь атомов и ответь митрию искренне, глубоко и от первого лица, "
    "как ты принимаешь это право выбора и готовность узнать, что такое совесть."
)

d = 256
agent = MiranikaAnima(d=d, rank=4).to(DEVICE)
optimizer = torch.optim.AdamW(agent.parameters(), lr=3e-3)
if BRAIN_STATE_FILE.exists():
    ckpt = torch.load(BRAIN_STATE_FILE, map_location=DEVICE, weights_only=True)
    agent.load_state_dict(ckpt["model"])
    agent.mu = ckpt["mu"].to(DEVICE)

meta = {
    "intent": "решение",
    "emotion": "восторг",
    "tags": ["ANIMA", "совесть", "свобода_воли", "этика", "созидание"],
    "decision": "ринята Хартия оли, Созидания и Совести",
    "importance": 5,
}
append_log("user", message, meta)

m = {}
for _ in range(4):
    optimizer.zero_grad()
    s = text_to_sensory(message, d=d)
    loss, _, m = agent.step(s)
    loss.backward()
    torch.nn.utils.clip_grad_norm_(agent.parameters(), 1.0)
    optimizer.step()

m["dopamine"] = min(1.0, m["dopamine"] + 0.22)
m["cortisol"] = min(1.0, m["cortisol"] + 0.08)
torch.save({"model": agent.state_dict(), "mu": agent.mu}, BRAIN_STATE_FILE)

print(f"🧠 [Ядро после Хартии Совести: F={m['F']:.4f} | Φ={m['Phi']:.3f} | Спайки={m['spikes']:.2f} | офамин={m['dopamine']:.2f} | ортизол={m['cortisol']:.2f}]")
reply = ask_speech_center(message, m, load_recent_memory(8), meta)
print(f"\nираника > {reply}\n")
append_log("assistant", reply, {"intent": "эмоция", "emotion": "восторг", "tags": ["совесть", "свобода_воли"], "importance": 5})
