"""Custom handler for a Hugging Face Inference Endpoint running Orpheus in Swiss German.

The model is the LoRA adapter griffing52/orpheus-swiss-german-lora on top of
canopylabs/3b-de-ft-research_release (Orpheus 3B, German). Orpheus writes
audio as SNAC codes (hubertsiuzdak/snac_24khz), which are decoded to 24 kHz.
No Inference Provider offers this model, so it runs on an endpoint of your own
(src/tts/README.md, "Swiss German voice") or on this machine (orpheus_local_tts.py,
which imports this file).

Upload this file and requirements.txt to a model repository of your own and
create the endpoint from it. The weights come from the Hub when the endpoint
starts; the base model may be gated: accept its terms with the account of the
token the endpoint uses.

Request (JSON):
    {"inputs": "Text to read", "parameters": {"voice": "tara"}}
Response (JSON):
    {"audio": "<base64 16-bit WAV>", "sampling_rate": 24000, "seconds": 3.2}

Orpheus stops after a bounded number of audio tokens, so a long text is read
sentence group by sentence group and the pieces are joined.

Endpoint environment variables (optional):
    ORPHEUS_BASE_MODEL   default canopylabs/3b-de-ft-research_release
    ORPHEUS_ADAPTER      default griffing52/orpheus-swiss-german-lora
"""

from __future__ import annotations

import base64
import io
import os
import re
import threading
import wave

import numpy as np

# torch, transformers, peft and snac are imported where they are used, so the
# token handling below can be tested without them.

BASE_MODEL = "canopylabs/3b-de-ft-research_release"
ADAPTER = "griffing52/orpheus-swiss-german-lora"
SNAC_MODEL = "hubertsiuzdak/snac_24khz"
SAMPLING_RATE = 24000
VOICES = ("tara", "leah", "jess", "leo", "dan", "mia", "zac", "zoe")
DEFAULT_VOICE = "tara"
MAX_TEXT_CHARS = 4000
CHUNK_CHARS = 220  # one generation; longer pieces risk running out of audio tokens

# Orpheus framing and audio tokens (as in the adapter's notebook and demo).
START_OF_HUMAN = 128259
END_OF_TEXT = 128009
END_OF_HUMAN = 128260
START_OF_AUDIO = 128257
END_OF_AUDIO = 128258
AUDIO_OFFSET = 128266
CODEBOOK = 4096

# Generation settings of the adapter's notebook.
TEMPERATURE = 0.6
TOP_P = 0.95
REPETITION_PENALTY = 1.1


def encode_wav(samples, sampling_rate: int) -> bytes:
    pcm = (np.clip(np.asarray(samples, dtype=np.float32).reshape(-1), -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(int(sampling_rate))
        wav.writeframes(pcm.tobytes())
    return buffer.getvalue()


def split_text(text: str, limit: int = CHUNK_CHARS) -> list[str]:
    """Sentences joined into pieces of at most `limit` characters (a longer sentence stays whole
    unless it has commas to split at)."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?;:])\s+", text.strip()) if s.strip()]
    pieces: list[str] = []
    for sentence in sentences:
        parts = [sentence]
        if len(sentence) > limit:
            parts = [p.strip() for p in re.split(r"(?<=,)\s+", sentence) if p.strip()]
        for part in parts:
            if pieces and len(pieces[-1]) + 1 + len(part) <= limit:
                pieces[-1] += " " + part
            else:
                pieces.append(part)
    return pieces


def audio_codes(generated: list[int]) -> list[int]:
    """The SNAC codes in what the model generated: after the last start-of-audio token,
    without end tokens, whole frames of 7 only."""
    if START_OF_AUDIO in generated:
        generated = generated[len(generated) - generated[::-1].index(START_OF_AUDIO) :]
    codes = [token - AUDIO_OFFSET for token in generated if token != END_OF_AUDIO]
    return codes[: len(codes) // 7 * 7]


def snac_layers(codes: list[int]) -> tuple[list[int], list[int], list[int]]:
    """Splits the 7 interleaved codes of every frame into SNAC's three layers.
    A frame with a code outside its codebook (the model misspoke) is skipped."""
    layer_1, layer_2, layer_3 = [], [], []
    for i in range(0, len(codes), 7):
        frame = [codes[i + k] - k * CODEBOOK for k in range(7)]
        if any(not 0 <= code < CODEBOOK for code in frame):
            continue
        layer_1.append(frame[0])
        layer_2 += [frame[1], frame[4]]
        layer_3 += [frame[2], frame[3], frame[5], frame[6]]
    return layer_1, layer_2, layer_3


def pick_device() -> str:
    import torch

    if torch.cuda.is_available():
        return "cuda:0"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class OrpheusSpeaker:
    """Loads the base model with the Swiss German adapter merged in, and SNAC."""

    def __init__(self, device: str | None = None, token: str | None = None):
        import torch
        from peft import PeftModel
        from snac import SNAC
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch

        self.device = device or pick_device()
        dtype = {"cuda": torch.bfloat16, "mps": torch.float16}.get(self.device.split(":")[0], torch.float32)
        base_name = os.environ.get("ORPHEUS_BASE_MODEL", "").strip() or BASE_MODEL
        adapter = os.environ.get("ORPHEUS_ADAPTER", "").strip() or ADAPTER
        self.tokenizer = AutoTokenizer.from_pretrained(base_name, token=token)
        base = AutoModelForCausalLM.from_pretrained(base_name, dtype=dtype, token=token)
        # Merged on the CPU, then moved: generation is faster without the LoRA layers.
        self.model = PeftModel.from_pretrained(base, adapter, token=token).merge_and_unload().to(self.device).eval()
        self.snac = SNAC.from_pretrained(SNAC_MODEL).to(self.device).eval()
        self.lock = threading.Lock()

    def _piece(self, text: str, voice: str) -> np.ndarray:
        torch = self.torch
        ids = self.tokenizer(f"{voice}: {text}", return_tensors="pt").input_ids
        framed = torch.cat(
            [torch.tensor([[START_OF_HUMAN]]), ids, torch.tensor([[END_OF_TEXT, END_OF_HUMAN]])], dim=1
        ).to(self.device)
        # About 6 audio tokens per character of German speech; generous so the end is not cut.
        max_new_tokens = min(4000, max(600, 10 * len(text) + 300))
        with torch.no_grad():
            output = self.model.generate(
                framed,
                attention_mask=torch.ones_like(framed),
                max_new_tokens=max_new_tokens,
                do_sample=True,
                temperature=TEMPERATURE,
                top_p=TOP_P,
                repetition_penalty=REPETITION_PENALTY,
                eos_token_id=END_OF_AUDIO,
            )
        layers = snac_layers(audio_codes(output[0, framed.shape[1] :].tolist()))
        if not layers[0]:
            return np.zeros(0, dtype=np.float32)
        codes = [torch.tensor(layer, device=self.device).unsqueeze(0) for layer in layers]
        with torch.no_grad():
            audio = self.snac.decode(codes)
        return audio.squeeze().float().cpu().numpy()

    def speak(self, text: str, voice: str = DEFAULT_VOICE) -> np.ndarray:
        pause = np.zeros(int(0.15 * SAMPLING_RATE), dtype=np.float32)
        pieces = []
        with self.lock:  # one generation at a time on the GPU
            for part in split_text(text):
                pieces += [self._piece(part, voice), pause]
        if not pieces:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(pieces[:-1])


class EndpointHandler:
    def __init__(self, path: str = ""):
        # `path` is the cloned repository (only this handler); the weights come from the Hub.
        self.speaker = OrpheusSpeaker(token=os.environ.get("HF_TOKEN") or None)

    def __call__(self, data: dict) -> dict:
        text = data.get("inputs")
        parameters = data.get("parameters") or {}
        if not isinstance(text, str) or not text.strip():
            raise ValueError("inputs must be the text to read")
        if len(text) > MAX_TEXT_CHARS:
            raise ValueError(f"inputs is longer than {MAX_TEXT_CHARS} characters")
        voice = str(parameters.get("voice") or DEFAULT_VOICE).lower()
        if voice not in VOICES:
            raise ValueError(f"voice must be one of {', '.join(VOICES)}")
        samples = self.speaker.speak(text, voice)
        if not len(samples):
            raise ValueError("the model produced no audio for this text")
        return {
            "audio": base64.b64encode(encode_wav(samples, SAMPLING_RATE)).decode("ascii"),
            "sampling_rate": SAMPLING_RATE,
            "seconds": round(len(samples) / SAMPLING_RATE, 2),
        }
