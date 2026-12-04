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

# The checks in code that changed what the model wrote (pipeline.answer), so the
# evaluation (src/eval) can tell how often each one stepped in:
#   missing_document             the person expects the voicebot to have a document, none came: fixed request to send it, no answer call
#   impossible_deductible        a deductible the ordinance does not provide: fixed clarifying question, no answer call
#   out_of_scope                 no knowledge base entry covers the question: fixed handover, no answer call
#   invented_numbers_rewritten   the first draft named numbers from nowhere and was written again
#   invented_numbers             the second draft still did: replaced by a fixed text (V6)
#   no_source                    a factual answer without a source: replaced by a handover (V6)
#   recommendation               wording.py found a recommendation: replaced by the fixed neutral text (V5)
#   medical_referral             a medical question: fixed handover to the CSS telemedicine centre and 144, type refer
#   personal_data_question       the text asked the person for personal data: those sentences were taken out
Guardrail = Literal[
    "missing_document",
    "impossible_deductible",
    "out_of_scope",
    "invented_numbers_rewritten",
    "invented_numbers",
    "no_source",
    "recommendation",
    "medical_referral",
    "personal_data_question",
    "uncertain_document_amount",
    "conflicting_document_amount",
]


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


class DocumentPart(BaseModel):
    """One page, the text of a Word document, or one picture: where its text came from decides how reliable it is."""

    label: str = Field(description='"page 2", "body", "picture 1" or "image"')
    method: Literal["text", "image"] = Field(
        description="text: PDF text layer or Word XML, exact characters; image: read off a scan or photo by the model"
    )
    text: str


class DocumentText(BaseModel):
    """The text read from an uploaded document; the answer works with this text."""

    filename: str | None = None
    kind: Literal["pdf", "word", "image"]
    pages: int = Field(
        description="Pages read; an image counts as one, a Word document as one plus one per scan read in it"
    )
    pages_total: int | None = Field(None, description="Pages of a PDF in all; more than pages when later ones were left out")
    text: str
    truncated: bool = Field(description="Pages or text beyond the limits were left out")
    # For the prompts (prompts.document_block), not part of the API response.
    parts: list[DocumentPart] = Field(default_factory=list, exclude=True)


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
    guardrails: list[Guardrail] = Field(
        default_factory=list,
        description="Checks in code that changed the model's answer, in the order they stepped in; empty if none",
    )


class AskResponse(BaseModel):
    input_type: Literal["text", "audio"]
    transcript: Transcript | None = Field(None, description="Only set for audio input")
    document: DocumentText | None = Field(None, description="Only set when a document was sent: the text read from it")
    answer: Answer
    timings: dict[str, float] = Field(description="Seconds per processing step")
