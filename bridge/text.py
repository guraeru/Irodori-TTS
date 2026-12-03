"""Text chunking shared by single and dialogue synthesis."""

from __future__ import annotations

import re

_SENTENCE_SPLIT = re.compile(r"(?<=[。．！？!?\n])")


def chunk_text(text: str, max_chars: int) -> list[str]:
    """Split text at sentence boundaries, then cap each chunk at ``max_chars``."""
    text = str(text).replace("\r\n", "\n").strip()
    if not text:
        return []
    pieces = [p for p in _SENTENCE_SPLIT.split(text) if p]
    chunks: list[str] = []
    buffer = ""
    for piece in pieces:
        if len(piece) > max_chars:
            if buffer:
                chunks.append(buffer)
                buffer = ""
            chunks.extend(piece[i : i + max_chars] for i in range(0, len(piece), max_chars))
            continue
        if len(buffer) + len(piece) <= max_chars:
            buffer += piece
        else:
            if buffer:
                chunks.append(buffer)
            buffer = piece
    if buffer:
        chunks.append(buffer)
    return [c.strip() for c in chunks if c.strip()]