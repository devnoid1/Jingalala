"""Split text into passages small enough to embed well and quote in a prompt."""

from __future__ import annotations

import re

MAX_CHARS = 900
MAX_PIECES = 6          # a posting or profile section beyond this adds noise, not answers


def clean(text: str | None) -> str:
    return re.sub(r"[ \t]+", " ", re.sub(r"\r\n?| ", "\n", text or "")).strip()


def chunk_text(text: str, *, max_chars: int = MAX_CHARS, max_pieces: int = MAX_PIECES) -> list[str]:
    """Paragraph-aware: pack whole paragraphs up to max_chars; hard-split a paragraph only when it is longer."""
    text = clean(text)
    if not text:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n(?=[-*•]\s)", text) if p.strip()]
    pieces: list[str] = []
    cur = ""
    for paragraph in paragraphs:
        rest = paragraph
        while len(rest) > max_chars:                    # one huge paragraph: cut at a sentence end if possible
            cut = rest.rfind(". ", 0, max_chars)
            cut = cut + 1 if cut > max_chars // 2 else max_chars
            if cur:
                pieces.append(cur)
                cur = ""
            pieces.append(rest[:cut].strip())
            rest = rest[cut:].strip()
        if cur and len(cur) + len(rest) + 1 > max_chars:
            pieces.append(cur)
            cur = rest
        else:
            cur = f"{cur}\n{rest}".strip()
    if cur:
        pieces.append(cur)
    return pieces[:max_pieces]
