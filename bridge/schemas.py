"""Pydantic request models for the bridge API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

FormatName = Literal["ogg", "opus", "mp3", "wav"]


class TTSRequest(BaseModel):
    text: str
    style: str | None = None
    format: FormatName | None = None
    voice_id: str | None = None


class DialogueSegmentModel(BaseModel):
    text: str
    voice_id: str | None = None
    style: str | None = None
    gap_after_ms: int | None = None


class DialogueRequest(BaseModel):
    segments: list[DialogueSegmentModel]
    gap_ms: int | None = None
    format: FormatName | None = None