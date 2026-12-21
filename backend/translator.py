"""Automatic language detection (Russian/Cyrillic & others) and resilient multi-provider English translation."""

import re
from typing import Tuple

_CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")


def detect_language(text: str) -> str:
    if not text:
        return "en"
    cyrillic_count = len(_CYRILLIC_RE.findall(text))
    if cyrillic_count >= 5 or (len(text) > 0 and cyrillic_count / max(1, len(text)) > 0.10):
        return "ru"
    return "en"


def _translate_chunk(chunk: str, detected: str) -> Tuple[str, bool]:
    # 1. Try MyMemory (reliable official REST API — free, no Google 429 blocks)
    try:
        from deep_translator import MyMemoryTranslator

        src = "ru-RU" if detected == "ru" else detected
        out = MyMemoryTranslator(source=src, target="en-GB").translate(chunk)
        if out and out.strip():
            return out.strip(), True
    except Exception:
        pass

    # 2. Fallback to GoogleTranslator
    try:
        from deep_translator import GoogleTranslator

        out = GoogleTranslator(source=detected, target="en").translate(chunk)
        if out and out.strip():
            return out.strip(), True
    except Exception:
        pass

    return chunk, False


def translate_to_english(text: str, source_lang: str = "auto") -> Tuple[str, bool]:
    """Translate Russian or non-English job text into clean English with automatic provider fallback."""
    if not text or not text.strip():
        return text, False

    detected = detect_language(text) if source_lang == "auto" else source_lang
    if detected == "en":
        return text, False

    # Chunk at 450 chars so MyMemory's 500-char query limit is always respected cleanly
    chunks = [text[i : i + 450] for i in range(0, len(text), 450)]
    translated_parts = []
    any_ok = False
    for ch in chunks:
        tr, ok = _translate_chunk(ch, detected)
        translated_parts.append(tr)
        if ok:
            any_ok = True

    return " ".join(translated_parts), any_ok
