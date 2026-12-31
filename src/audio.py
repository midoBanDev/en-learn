"""Only authored study texts are eligible for prerecorded audio."""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).parent


def catalog():
    words = json.loads((ROOT / "words.json").read_text(encoding="utf-8"))
    lessons = json.loads((ROOT / "lessons.json").read_text(encoding="utf-8"))
    texts = []
    for word in words:
        texts.append(word["word"])
        texts.extend(i["en"] for i in word["items"])
    texts.extend(s["en"] for l in lessons for s in l["steps"])
    return list(dict.fromkeys(texts))


def filename(text):
    return sha256(text.encode()).hexdigest() + ".mp3"


FILES = {filename(text):text for text in catalog()}


def available(folder):
    if not folder.is_dir():
        return {}
    return {FILES[p.name]:"/voice/"+p.name for p in folder.glob("*.mp3")
            if p.name in FILES and p.is_file() and not p.is_symlink()}
