from pathlib import Path
from miranika_synesthesia import perceive_and_compose

img = Path("miranika_avatar.png")
if not img.exists():
    print("⚠️ айл miranika_avatar.png не найден! Сохрани портрет в D:\\suno_local_v2\\miranika_avatar.png")
else:
    print("🪞 ираника смотрит на свой портрет и переводит его в музыку...")
    perceive_and_compose(img, Path("miranika_self_portrait.wav"), Path("miranika_self_portrait.abc"))
