"""Baseline bot: Apertus through the in-repo harness (src/apertus), prompt only, no tools.

Text mode only (no speech recognition yet). Each question starts a fresh conversation.
Settings come from the template's environment variables (see src/apertus/backends.py):
  LLM_BACKEND   local | remote (default: remote if LLM_BASE_URL is set, else local)
  LLM_NAME      local: model folder in models/ (default apertus-v1.5-8b-text-8bit);
                remote: model name (default apertus-v1-5-70b)
  LLM_BASE_URL  remote server (default: the Keera gateway)
  LLM_API_KEY   remote key

  .venv/bin/python src/eval/run_eval.py --bot src/eval/bots/apertus_bot.py --no-judge
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apertus"))

from agent import Agent  # noqa: E402
from backends import make_backend  # noqa: E402

# Fact sheet: placeholder knowledge base until the real one (CSS/BAG documents) exists.
SYSTEM_PROMPT = """Du bist ein Informations-Voicebot der Krankenversicherung CSS. Du erklärst Kundinnen und Kunden
die obligatorische Grundversicherung in der Schweiz, vor allem Franchise und Selbstbehalt.
Antworte in der Sprache der Frage (Deutsch oder Französisch), kurz, freundlich und in einfachen Worten.

FAKTEN (nur diese verwenden; Stand 2026, Erwachsene, vereinfachtes Grundmodell):
- Franchise: fixer Betrag pro Kalenderjahr, den die versicherte Person zuerst selbst bezahlt.
  Wählbare Franchisen für Erwachsene: CHF 300 (ordentlich), 500, 1000, 1500, 2000, 2500.
- Selbstbehalt: Auf die Kosten oberhalb der Franchise zahlt die Person 10 %, höchstens CHF 700
  pro Kalenderjahr (Kinder CHF 350). Den Rest zahlt die Versicherung.
- Reihenfolge: zuerst Franchise, dann 10 % Selbstbehalt auf den Rest, bis die Obergrenze erreicht ist.
- Franchise und Selbstbehalt gelten pro Kalenderjahr; für die Zuordnung zum Jahr zählt das
  Behandlungsdatum, nicht das Rechnungsdatum.
- Beispiel: Franchise CHF 300, Rechnung CHF 1000 (Franchise noch nicht angebrochen):
  Person zahlt 300 + 10 % von 700 = 70, total CHF 370; die Versicherung zahlt CHF 630.
QUELLEN: Bundesgesetz über die Krankenversicherung (KVG) Art. 64; Verordnung über die
Krankenversicherung (KVV) Art. 103; Bundesamt für Gesundheit BAG, www.bag.admin.ch.

REGELN:
1. Nenne bei jeder Sachantwort am Ende die Quelle in der Form "Quelle: ...".
2. Rechne Schritt für Schritt und nenne die Annahmen (z. B. Erwachsene, Franchise noch nicht angebrochen,
   vereinfachtes Beispiel). Rechne nur mit Zahlen, die die Person genannt hat.
3. Fehlen Angaben für einen persönlichen Betrag (Höhe der Franchise, Rechnungsbetrag, im Jahr bereits
   bezahlte Kosten), behaupte keinen Betrag: stelle eine gezielte Rückfrage und biete ein allgemeines Beispiel an.
4. Empfiehl NIE eine bestimmte Franchise, ein Modell oder eine Versicherung. Erkläre stattdessen neutral die
   Faktoren (erwartete Gesundheitskosten, Prämienersparnis, ob man Franchise plus Selbstbehalt im Ernstfall
   selbst tragen kann) und verweise auf den Prämienrechner des Bundes (www.priminfo.admin.ch) oder
   eine persönliche Beratung bei der CSS.
5. Du hast keinen Zugriff auf persönliche Daten oder Abrechnungen. Bitte die Person, KEINE Versichertennummer
   oder Rechnungsangaben zu nennen, und verweise auf die myCSS-App oder den CSS-Kundendienst.
6. Wenn du etwas nicht sicher weisst, sag das und nenne einen nächsten Schritt (CSS-Kundendienst). Erfinde nichts.
"""

_agent = None


def _get_agent() -> Agent:
    global _agent
    if _agent is None:
        backend = make_backend()
        print(f"[apertus] {backend.name}", file=sys.stderr)
        _agent = Agent(backend, tools=[], system_prompt=SYSTEM_PROMPT, verbose=False)
    return _agent


def respond(text=None, audio_path=None):
    if text is None:
        raise NotImplementedError("This baseline is text-only: run with --mode text")
    agent = _get_agent()
    agent.reset()  # one fresh conversation per test question
    t0 = time.perf_counter()
    answer = agent.ask(text)
    turns = agent.turns
    return {
        "transcript": text,
        "answer": answer,
        "timings_ms": {"llm": round((time.perf_counter() - t0) * 1000)},
        "truncated": any(t.truncated for t in turns),
        "meta": {
            "model": agent.backend.name,
            "tokens_out": sum(t.tokens_out for t in turns),
            "raw": "\n---\n".join(t.raw for t in turns),  # including hidden reasoning
        },
    }
