"""Whisper prompts with health insurance vocabulary, one per language.

Whisper reads the prompt as text that was spoken just before the audio, so it
leans towards the words and spelling in it. That helps with terms dialect
speakers say in their own way (Franchise, Selbstbehalt). The prompt has to be
in the language of the audio, so there is none without a known language.
Whisper only uses the last 224 tokens of a prompt; keep these short.
"""

from __future__ import annotations

PROMPTS = {
    "de": (
        "Anruf beim Kundendienst der Krankenversicherung CSS. Themen: Franchise, Selbstbehalt, "
        "Kostenbeteiligung, Spitalbeitrag, Prämie, Police, Grundversicherung, Zusatzversicherung, "
        "Arztrechnung, Leistungsabrechnung, Hausarztmodell, Spital, myCSS, Franken."
    ),
    "fr": (
        "Appel au service clientèle de l'assurance-maladie CSS. Sujets : franchise, quote-part, "
        "participation aux coûts, LAMal, prime, police, assurance de base, assurance complémentaire, facture du "
        "médecin, décompte de prestations, modèle médecin de famille, hôpital, francs."
    ),
    "it": (
        "Chiamata al servizio clienti dell'assicurazione malattia CSS. Temi: franchigia, aliquota "
        "percentuale, partecipazione ai costi, LAMal, premio, polizza, assicurazione di base, assicurazione "
        "complementare, fattura del medico, conteggio delle prestazioni, modello medico di "
        "famiglia, ospedale, franchi."
    ),
    "en": (
        "Call to the customer service of the health insurer CSS. Topics: deductible, retention "
        "fee, cost sharing, premium, policy, basic insurance, supplementary insurance, doctor's bill, "
        "benefit statement, family doctor model, hospital, Swiss francs."
    ),
}


def for_language(language: str | None) -> str | None:
    return PROMPTS.get(language) if language else None
