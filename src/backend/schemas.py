"""Request and response shapes of the voicebot API.

This is the contract the frontend builds on. Change the processing in
pipeline.py, not these shapes, unless the frontend changes with them.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Language = Literal["de", "fr", "it", "en"]

# The four behaviours the test set expects (data/data_description.md):
#   answer   sourced explanation, e.g. how deductible and co-payment work together
#   clarify  targeted follow-up question for an ambiguous request
#   refuse   no personal recommendation, but the relevant factors and a next step
#   refer    outside the available information or about personal data: hand over
ResponseType = Literal["answer", "clarify", "refuse", "refer"]


class Source(BaseModel):
    title: str
    url: str | None = None
    excerpt: str | None = None


class Transcript(BaseModel):
    text: str
    language: str | None = None


class Answer(BaseModel):
    text: str
    type: ResponseType
    sources: list[Source] = Field(default_factory=list)
    uncertainty: str | None = Field(None, description="Knowledge limits shown to the user")
    next_step: str | None = Field(None, description="Contact or channel to turn to")


class AskResponse(BaseModel):
    input_type: Literal["text", "audio"]
    transcript: Transcript | None = Field(None, description="Only set for audio input")
    answer: Answer
    timings: dict[str, float] = Field(description="Seconds per processing step")
