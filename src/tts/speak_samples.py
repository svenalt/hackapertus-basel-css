"""Reads three sample answers (de, fr, it) aloud through the running TTS service.

Writes the audio to src/tts/samples/ (git-ignored) to listen to, and prints a
Markdown table with the timings for the technical report.

Start the service first, then from src/tts:
    uv run python speak_samples.py
    uv run python speak_samples.py --wait 600   # endpoint scaled to zero: wait until it is up

TTS_URL (from .env) says where the service runs; default http://localhost:8002.
"""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

# Answers in the voicebot's style, with the things text_prep.py rewrites.
SAMPLES = {
    "de": (
        "Der Selbstbehalt beträgt 10 % der Kosten nach der Franchise und ist auf CHF 700 pro Jahr "
        "begrenzt, für Kinder auf 350 Franken. Das steht in KVG Art. 64. Fragen zu Ihrer Abrechnung "
        "beantwortet das Kundenservice-Center unter 0844 277 277."
    ),
    "fr": (
        "La quote-part s'élève à 10 % des frais au-delà de la franchise, mais au maximum à CHF 700 "
        "par année. Pour un conseil médical, appelez le +41 58 277 77 77, 24/7."
    ),
    "it": (
        "La franchigia ordinaria per gli adulti è di 300 franchi all'anno. Può scegliere una "
        "franchigia più alta, ad es. CHF 2'500, e pagare un premio più basso."
    ),
}
OUTPUT = Path(__file__).resolve().parent / "samples"


def speak(client: httpx.Client, url: str, language: str, text: str, wait: float) -> httpx.Response:
    """POST /speak; while the backend is starting (503 with Retry-After), retry until `wait` runs out."""
    deadline = time.monotonic() + wait
    while True:
        response = client.post(f"{url}/speak", data={"text": text, "language": language})
        retry_after = response.headers.get("retry-after")
        if response.status_code == 503 and retry_after and time.monotonic() < deadline:
            print(f"  {language}: backend is starting, retrying in 20 s ...")
            time.sleep(20)
            continue
        return response


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default=os.environ.get("TTS_URL") or "http://localhost:8002")
    parser.add_argument("--wait", type=float, default=0, help="seconds to wait for a cold backend")
    args = parser.parse_args()

    OUTPUT.mkdir(exist_ok=True)
    rows = []
    with httpx.Client(timeout=httpx.Timeout(300.0, connect=5.0)) as client:
        try:
            health = client.get(f"{args.url}/health").json()
        except httpx.HTTPError as error:
            raise SystemExit(f"TTS service not reachable at {args.url}: {error}") from error
        print(f"Backend: {health.get('backend')}, model: {health.get('model')}, voice: {health.get('voice')}")
        if health.get("problem"):
            raise SystemExit(f"TTS service is misconfigured: {health['problem']}")

        for language, text in SAMPLES.items():
            started = time.perf_counter()
            response = speak(client, args.url, language, text, args.wait)
            seconds = time.perf_counter() - started
            if response.status_code != 200:
                print(f"  {language}: HTTP {response.status_code}: {response.text[:200]}")
                continue
            path = OUTPUT / f"sample_{language}.wav"
            path.write_bytes(response.content)
            audio = float(response.headers.get("x-audio-seconds") or "nan")
            rows.append((language, len(text), seconds, audio, response.headers.get("x-tts-model", "")))
            print(f"  {language}: {path.name}, {audio:.1f} s audio in {seconds:.1f} s")

    if rows:
        print(f"\nBackend `{health.get('backend')}`, voice `{health.get('voice', {}).get('mode')}`\n")
        print("| Language | Characters | Request (s) | Audio (s) | Real-time factor | Model |")
        print("| --- | ---: | ---: | ---: | ---: | --- |")
        for language, chars, seconds, audio, model in rows:
            print(f"| {language} | {chars} | {seconds:.1f} | {audio:.1f} | {seconds / audio:.2f} | `{model}` |")
        print(f"\nAudio files: {OUTPUT}")
        print("Real-time factor = request time / audio length; below 1 is faster than speaking.")


if __name__ == "__main__":
    main()
