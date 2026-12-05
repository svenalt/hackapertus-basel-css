"""Swiss German Orpheus on the GPU of an Apple-silicon Mac with MLX (ORPHEUS_BACKEND=mlx).

Why MLX: Orpheus is a 3B language model that writes about 86 audio tokens per
second of speech. With PyTorch on MPS (ORPHEUS_BACKEND=local) a Mac makes
about 15-20 tokens a second, five times slower than speaking. MLX with the
model quantized to 4 bits reads far less memory per token, which is what
limits the speed. 3 bits is the default: in a call it starts reading an answer
about a third sooner than 4 bits, and Whisper still understood it (README.md).

The model is prepared once by orpheus_mlx_convert.py (adapter merged into the
base, converted, quantized) into model_path(). SNAC decodes the audio in
blocks while the model goes on writing (FrameDecoder), so little is left to do
when the model stops; /speak returns the whole sentence as WAV.

Needs the "mlx" and "orpheus" extras: uv sync --extra orpheus --extra mlx
"""

from __future__ import annotations

import os
import queue
import threading
from collections.abc import Iterator
from pathlib import Path

import numpy as np

from common import ConfigError, TTSError, Voice, pcm16_to_wav

SAMPLING_RATE = 24000
FRAME_SAMPLES = 2048  # one frame of 7 codes is 2048 samples (85 ms)
PAUSE_SECONDS = 0.15  # between the sentence groups of a long text
REPETITION_CONTEXT = 64
# The model only ever needs to write audio: start and end of audio and the 7 x 4096 codes,
# token ids 128256 and up. Computing the scores for these ~28 700 tokens instead of all
# ~157 000 saves a sixth of the work per token.
AUDIO_VOCAB_START = 128256


def bits_from_env() -> int:
    configured = os.environ.get("ORPHEUS_MLX_BITS", "").strip() or "3"
    if configured not in ("3", "4", "6", "8"):
        raise ConfigError(f"ORPHEUS_MLX_BITS must be 3, 4, 6 or 8, not {configured!r}")
    return int(configured)


def model_path() -> Path:
    """ORPHEUS_MLX_MODEL, else a folder in the Hugging Face cache, outside the repository."""
    configured = os.environ.get("ORPHEUS_MLX_MODEL", "").strip()
    if configured:
        return Path(configured).expanduser()
    cache = Path(os.environ.get("HF_HOME", "").strip() or "~/.cache/huggingface").expanduser()
    return cache / f"orpheus-swiss-german-mlx-{bits_from_env()}bit"


def to_pcm16(samples: np.ndarray) -> bytes:
    return (np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0) * 32767).astype("<i2").tobytes()


class FrameDecoder:
    """Turns frames of 7 codes into audio as they come, in blocks.

    SNAC needs a little context on both sides of a frame for clean joins, so a
    block of frames is decoded together with CONTEXT frames before and after it
    and only the block's own samples are kept. The first block is small, so the
    first sound comes early; later ones are larger, which costs less per frame
    (4 frames take 17 ms on an M5, 10 frames 34 ms).
    """

    CONTEXT = 2
    FIRST_BLOCK = 2
    BLOCK = 6

    def __init__(self, decode):
        self._decode = decode  # list of frames -> float samples
        self.frames: list[list[int]] = []
        self.sent = 0  # frames whose audio has been returned

    def add(self, frame: list[int]) -> np.ndarray | None:
        """The audio of the next block once it has its context after it; else None."""
        self.frames.append(frame)
        block = self.FIRST_BLOCK if self.sent == 0 else self.BLOCK
        if len(self.frames) < self.sent + block + self.CONTEXT:
            return None
        return self._block(self.sent + block)

    def finish(self) -> np.ndarray | None:
        """The audio of the frames not returned yet."""
        if self.sent >= len(self.frames):
            return None
        return self._block(len(self.frames))

    def _block(self, end: int) -> np.ndarray:
        start = max(0, self.sent - self.CONTEXT)
        audio = self._decode(self.frames[start : min(len(self.frames), end + self.CONTEXT)])
        offset = (self.sent - start) * FRAME_SAMPLES
        block = audio[offset : offset + (end - self.sent) * FRAME_SAMPLES]
        self.sent = end
        return block


class Backend:
    name = "orpheus_mlx"

    def __init__(self):
        self._model = None
        self._load_lock = threading.Lock()

    # --- interface of every backend -----------------------------------------------------

    def effective_voice(self, voice: Voice) -> Voice:
        return voice

    def model(self, voice: Voice | None) -> str:
        import orpheus_tts

        return f"{orpheus_tts.MODEL} (MLX {bits_from_env()}-bit)"

    def info(self) -> dict:
        path = model_path()
        info = {"loaded": self._model is not None, "model_folder": path.name, "converted": path.is_dir()}
        if not path.is_dir():
            info["problem"] = "run: uv run python orpheus_mlx_convert.py (in src/tts)"
        return info

    def describe_voice(self) -> dict:
        import orpheus_tts

        return {"mode": "orpheus", "speaker": orpheus_tts.voice_from_env()}

    def synthesize(self, text: str, language: str, voice: Voice) -> bytes:
        pcm = b"".join(self.synthesize_stream(text, language, voice))
        if not pcm:
            raise TTSError("Orpheus produced no audio for this text")
        return pcm16_to_wav(pcm, SAMPLING_RATE)

    def synthesize_stream(
        self, text: str, language: str, voice: Voice, cancel: threading.Event | None = None
    ) -> Iterator[bytes]:
        """16-bit PCM at 24 kHz, piece by piece while it is generated; stops when `cancel` is set."""
        import orpheus_tts

        cancel = cancel or threading.Event()
        speaker = orpheus_tts.voice_from_env()
        parts = self._handler().split_text(text)
        self.preload()
        for index, part in enumerate(parts):
            if index:
                yield to_pcm16(np.zeros(int(PAUSE_SECONDS * SAMPLING_RATE)))
            yield from self._part(part, speaker, cancel)
            if cancel.is_set():
                return

    # --- loading --------------------------------------------------------------------------

    def preload(self) -> None:
        """Loads the model and SNAC (a few seconds); the first request does it otherwise."""
        with self._load_lock:
            if self._model is not None:
                return
            path = model_path()
            if not path.is_dir():
                raise ConfigError(
                    f"the MLX model is not prepared ({path.name} missing): run "
                    "uv run python orpheus_mlx_convert.py in src/tts"
                )
            try:
                import mlx_lm  # noqa: F401
                import torch
                from snac import SNAC
            except ImportError as error:
                raise ConfigError(
                    f"{error.name or 'a package'} is missing: run uv sync --extra orpheus --extra mlx"
                ) from error
            device = "mps" if torch.backends.mps.is_available() else "cpu"
            self._snac = SNAC.from_pretrained(self._handler().SNAC_MODEL).to(device).eval()
            self._torch, self._device = torch, device
            # MLX ties its GPU streams to the thread that made them: one thread loads the
            # model and runs every generation.
            self._jobs: queue.Queue = queue.Queue()
            loaded: queue.Queue = queue.Queue()
            threading.Thread(target=self._mlx_worker, args=(path, loaded), name="orpheus-mlx", daemon=True).start()
            result = loaded.get()
            if isinstance(result, BaseException):
                raise ConfigError(f"the MLX model cannot be loaded: {result}") from result
            self._model = result

    def _handler(self):
        if not hasattr(self, "_handler_module"):
            import orpheus_tts

            self._handler_module = orpheus_tts._handler_module()
        return self._handler_module

    # --- the MLX thread -------------------------------------------------------------------

    def _mlx_worker(self, path: Path, loaded: queue.Queue) -> None:
        try:
            from mlx_lm import load
            from mlx_lm.sample_utils import make_sampler

            handler = self._handler()
            model, tokenizer = load(str(path))
            embedding = model.model.embed_tokens  # tied: it is also the output layer
            if not hasattr(embedding, "scales"):
                raise ValueError("it is not quantized: convert it with orpheus_mlx_convert.py")
            self._head = (
                embedding.weight[AUDIO_VOCAB_START:],
                embedding.scales[AUDIO_VOCAB_START:],
                None if embedding.biases is None else embedding.biases[AUDIO_VOCAB_START:],
                {"group_size": embedding.group_size, "bits": embedding.bits, "mode": getattr(embedding, "mode", "affine")},
            )
            self._tokenizer = tokenizer
            self._sampler = make_sampler(temp=handler.TEMPERATURE, top_p=handler.TOP_P)
        except BaseException as error:  # noqa: BLE001 - reported by preload()
            loaded.put(error)
            return
        loaded.put(model)
        while True:
            prompt, max_tokens, frames, stop = self._jobs.get()
            self._write_frames(model, prompt, max_tokens, frames, stop)

    def _write_frames(self, model, prompt: list[int], max_tokens: int, frames: queue.Queue, stop: threading.Event) -> None:
        """Puts each valid frame of 7 codes into `frames`, then None (or the error, then None)."""
        handler = self._handler()
        codes: list[int] = []
        in_audio = False
        try:
            for token in self._tokens(model, prompt, max_tokens):
                if stop.is_set() or token == handler.END_OF_AUDIO:
                    break
                if token == handler.START_OF_AUDIO:
                    in_audio, codes = True, []
                    continue
                if not in_audio or token < handler.AUDIO_OFFSET:
                    continue
                codes.append(token - handler.AUDIO_OFFSET)
                if len(codes) == 7:
                    if handler.snac_layers(codes)[0]:  # else a code outside its codebook: skipped
                        frames.put(codes)
                    codes = []
        except Exception as error:  # noqa: BLE001 - handed to the caller's thread
            frames.put(error)
        finally:
            frames.put(None)

    def _tokens(self, model, prompt: list[int], max_tokens: int) -> Iterator[int]:
        """Token ids the model writes after `prompt`, scored over the audio tokens only.

        Like mlx_lm's generate_step: the next step is queued on the GPU before the
        current token is read, so the GPU never waits for Python.
        """
        import mlx.core as mx
        from mlx_lm.models.cache import make_prompt_cache

        cache = make_prompt_cache(model)
        weight, scales, biases, quantization = self._head
        penalty = self._handler().REPETITION_PENALTY

        def step(tokens, history):
            hidden = model.model(tokens[None], cache)[:, -1, :]
            logits = mx.quantized_matmul(hidden, weight, scales, biases, transpose=True, **quantization)
            if history is not None:  # repetition penalty over the recent codes, as in mlx_lm
                recent = history[-REPETITION_CONTEXT:]
                chosen = logits[:, recent]
                logits[:, recent] = mx.where(chosen < 0, chosen * penalty, chosen / penalty)
            logprobs = logits - mx.logsumexp(logits, axis=-1, keepdims=True)
            return self._sampler(logprobs)

        token = step(mx.array(prompt), None)
        history = token
        mx.async_eval(token)
        for count in range(max_tokens):
            if count + 1 < max_tokens:
                following = step(token + AUDIO_VOCAB_START, history)
                history = mx.concatenate([history, following])
                mx.async_eval(following)
            yield token.item() + AUDIO_VOCAB_START
            if count % 256 == 255:
                mx.clear_cache()
            if count + 1 < max_tokens:
                token = following

    # --- decoding, in the caller's thread -------------------------------------------------

    def _decode(self, frames: list[list[int]]) -> np.ndarray:
        handler, torch = self._handler(), self._torch
        layers = handler.snac_layers([code for frame in frames for code in frame])
        codes = [torch.tensor(layer, dtype=torch.long, device=self._device).unsqueeze(0) for layer in layers]
        with torch.inference_mode():
            audio = self._snac.decode(codes)
        return audio.squeeze().float().cpu().numpy()

    def _part(self, text: str, speaker: str, cancel: threading.Event) -> Iterator[bytes]:
        handler = self._handler()
        prompt = (
            [handler.START_OF_HUMAN]
            + self._tokenizer.encode(f"{speaker}: {text}")
            + [handler.END_OF_TEXT, handler.END_OF_HUMAN]
        )
        max_tokens = min(4000, max(600, 10 * len(text) + 300))
        frames: queue.Queue = queue.Queue()
        stop = threading.Event()
        self._jobs.put((prompt, max_tokens, frames, stop))
        decoder = FrameDecoder(self._decode)
        try:
            while (frame := frames.get()) is not None:
                if isinstance(frame, Exception):
                    raise TTSError(f"Orpheus (MLX) failed: {frame}") from frame
                if cancel.is_set():
                    return
                audio = decoder.add(frame)
                if audio is not None and len(audio):
                    yield to_pcm16(audio)
            tail = decoder.finish()
            if tail is not None and len(tail) and not cancel.is_set():
                yield to_pcm16(tail)
        finally:
            # The MLX thread stops at its next token; wait for it, so the next text starts clean.
            stop.set()
            while frame is not None:
                frame = frames.get()
