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


class Turn(BaseModel):
    """One earlier turn of the conversation, sent by the frontend in the `history` field."""

    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=2000)


class Source(BaseModel):
    title: str
    url: str | None = None
    excerpt: str | None = None


class Transcript(BaseModel):
    text: str
    language: str | None = None


class DocumentText(BaseModel):
    """The text read from an uploaded document; the answer works with this text."""

    filename: str | None = None
    kind: Literal["pdf", "image"]
    pages: int = Field(description="Pages read; an image counts as one")
    text: str
    truncated: bool = Field(description="Pages or text beyond the limits were left out")


class Calculation(BaseModel):
    """Cost share of one bill, computed in code (calculator.py), not by the LLM."""

    invoice_chf: float
    deductible_chf: float
    deductible_paid_before_chf: float = Field(description="Already counted this calendar year")
    copay_paid_before_chf: float = Field(description="Already counted this calendar year")
    copay_cap_chf: float
    deductible_part_chf: float
    copay_part_chf: float
    insured_pays_chf: float
    insurer_pays_chf: float
    assumptions: list[str] = Field(
        description="Codes for what the question did not say and the calculation assumed: "
        "nothing_paid_before (no costs counted earlier this year), adult (cap CHF 700, not CHF 350)"
    )


class Answer(BaseModel):
    text: str
    type: ResponseType
    language: Language = Field(description="Language of the text: that of the question, else the app language")
    sources: list[Source] = Field(default_factory=list)
    uncertainty: str | None = Field(None, description="Knowledge limits shown to the user")
    next_step: str | None = Field(None, description="Contact or channel to turn to")
    calculation: Calculation | None = Field(None, description="Only set when the answer works through a bill")


class AskResponse(BaseModel):
    input_type: Literal["text", "audio"]
    transcript: Transcript | None = Field(None, description="Only set for audio input")
    document: DocumentText | None = Field(None, description="Only set when a document was sent: the text read from it")
    answer: Answer
    timings: dict[str, float] = Field(description="Seconds per processing step")
