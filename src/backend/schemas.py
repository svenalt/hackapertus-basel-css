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
#   uncertain_document_amount    an amount read off a photo is uncertain: fixed question to confirm it, no answer call
#   conflicting_document_amount  the person names another bill amount than the document: fixed question which counts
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
    "dialect_rewritten",
    "no_usable_answer",
    "personal_identifier",
    "bill_question_fixed",
    "small_talk",
]


class Turn(BaseModel):
    """One earlier turn of the conversation, sent by the frontend in the `history` field."""

    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=2000)


class Source(BaseModel):
    id: str | None = Field(None, description="Id of the knowledge base entry (file name in kb/ without .md)")
    title: str
    topic: str | None = Field(None, description="Title of the knowledge base entry alone, in German")
    publisher: str | None = Field(
        None, description="Who publishes the linked page, in the language of the answer: the label of the link"
    )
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
    topic: str | None = Field(
        None,
        description="What the scope step took the question to be about (prompts.SCOPE_TOPICS); "
        "None when the step did not run (a document was sent, a fixed reply came first, the demo) or failed",
    )


class AskResponse(BaseModel):
    turn_id: str = Field(description="Random id of this answer; POST /feedback names it to rate the answer")
    input_type: Literal["text", "audio"]
    transcript: Transcript | None = Field(None, description="Only set for audio input")
    question: str | None = Field(
        None,
        description="The question that was answered: the text, the transcript, or for documents sent "
        "alone the question they answer (prompts.question_for_documents)",
    )
    document: DocumentText | None = Field(
        None, description="Only set when a document was sent: the text read from it; the first one of several"
    )
    documents: list[DocumentText] = Field(
        default_factory=list, description="The text read from each document, in the order sent: document_id first"
    )
    answer: Answer
    timings: dict[str, float] = Field(description="Seconds per processing step")
    chat_id: str | None = Field(None, description="Only set when logged in: the chat the exchange was stored in")


# POST /ask/stream answers with these events, one JSON object per line, in this order:
# transcript (audio input only), text (none, one or several), then answer or error.


class TranscriptEvent(BaseModel):
    """What was understood, as soon as the speech is recognised."""

    event: Literal["transcript"] = "transcript"
    transcript: Transcript


class TextEvent(BaseModel):
    """The next sentences of the answer while the model writes it, to append to those before.

    A preview: each sentence passed the checks that work per sentence, the
    checks on the whole answer have not run yet. If the text of the answer
    event does not start with the pieces put together, it replaces them.
    """

    event: Literal["text"] = "text"
    text: str
    language: Literal["de", "fr", "it", "en"] | None = Field(
        None, description="The language the answer is written in, known before its text: the app greets in it"
    )


class AnswerEvent(BaseModel):
    """The last event: what POST /ask returns."""

    event: Literal["answer"] = "answer"
    response: AskResponse


class ErrorEvent(BaseModel):
    """The last event when a step failed: the status and detail POST /ask would have answered with."""

    event: Literal["error"] = "error"
    status: int
    detail: str


AskEvent = TranscriptEvent | TextEvent | AnswerEvent | ErrorEvent


# Why an answer was not helpful, picked from this list in the chat.
#   wrong           the answer states something that is not right
#   not_understood  the answer is about something else than the question
#   unclear         the answer is hard to follow
#   no_answer       the voicebot handed over or asked back instead of answering
#   other           none of these
RatingReason = Literal["wrong", "not_understood", "unclear", "no_answer", "other"]

MAX_COMMENT_CHARS = 500
MAX_SHARED_CHARS = 4000  # a shared question or answer; the frontend cuts a longer one


class Feedback(BaseModel):
    """A person's rating of one answer, sent by the frontend with POST /feedback."""

    turn_id: str = Field(min_length=1, max_length=100, description="turn_id of the POST /ask response")
    rating: Literal["up", "down"]
    reason: RatingReason | None = None
    comment: str | None = Field(
        None,
        max_length=MAX_COMMENT_CHARS,
        description="The person's own words; numbers and addresses that identify a person are taken out before it is kept",
    )
    question: str | None = Field(
        None,
        max_length=MAX_SHARED_CHARS,
        description="The question of the rated turn (the transcript of a spoken one). The app sends it only when the "
        "person agreed to share it for improving the voicebot; kept like the comment, with personal data taken out",
    )
    answer: str | None = Field(
        None,
        max_length=MAX_SHARED_CHARS,
        description="The text of the rated answer, sent and kept like the question",
    )
