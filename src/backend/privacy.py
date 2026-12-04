"""Personal data check: does a text ask the person for personal data?

The voicebot must not ask for or take personal data (criterion V6). The answer
prompt forbids it, but Apertus asked anyway when a question depended on the
person's circumstances: to a question about the premium reduction it replied
"Wie hoch ist Ihr steuerbares Einkommen und Ihr Vermögen, und wie viele Personen
leben in Ihrem Haushalt?". pipeline.answer therefore runs the answer through
without_requests() and drops the sentences that ask.

The rules work per sentence. A sentence is a finding if it names personal data
(DATA): a number that identifies the person, name and contact details, age and
date of birth, children and household, income and assets, or health data. And
if it asks for it: it is a question, or it tells the person to give it ("Nennen
Sie mir Ihre Versichertennummer", "Ich brauche Ihr Geburtsdatum") without a
negation in the same clause ("Bitte nennen Sie keine Versichertennummer").

The amounts the calculation needs are not personal data in this sense: the bill
amount, the deductible and what was counted this year may be asked for. So may
whether a bill is for a child or an adult.

Known limits: the check reads words, not meaning. A question that only
mentions such data is dropped too ("Hängt das vom Einkommen ab?"), which costs
one sentence. It misses a request it has no word for, and one spread over two
sentences ("Ich brauche noch eine Angabe. Ihr Geburtsjahr."). The whole
sentence goes, also the part of it that asks for something else.
"""

from __future__ import annotations

import re


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{pattern})" for pattern in patterns), re.IGNORECASE)


DATA = _any(
    # Numbers that identify the person
    r"(?:versicherten|kunden|policen?|vertrags|sozialversicherungs|ahv)[\s-]*(?:nummer|nr\b)",
    r"\bahv\b",
    r"\bnum[ée]ro\s+(?:d['’]\s*assur[ée]e?|d['’]\s*assurance|de\s+client|de\s+police|de\s+contrat|avs)",
    r"\bnumero\s+(?:d['’]\s*assicurat[oa]|di\s+assicurat[oa]|(?:di\s+|del\s+)?cliente|di\s+polizza|di\s+contratto|avs)",
    r"\b(?:insurance|insured|customer|client|policy|contract|member|social\s+security)\s+(?:number|no\b)",
    # Name and contact details
    r"\b(?:vor|nach|familien)?namen?\b",
    r"\bwie\s+heissen\s+sie\b",
    r"\b(?:wohn)?adresse\b",
    r"\b(?:telefon|handy|natel)nummer\b",
    r"\be-?mail",
    r"\b(?:pré)?nom\b",
    r"\bcomment\s+vous\s+appelez",
    r"\bnuméro\s+de\s+(?:téléphone|portable)\b",
    r"\b(?:cog)?nome\b",
    r"\bcome\s+si\s+chiama\b",
    r"\bindirizzo\b",
    r"\bnumero\s+di\s+(?:telefono|cellulare)\b",
    r"\b(?:first|last|full|your)\s+name\b",
    r"\baddress\b",
    r"\bphone\s+number\b",
    # Age and date of birth
    r"\bgeburts(?:datum|jahr|tag)",
    r"\bjahrgang\b",
    r"\bgeboren\b",
    r"\bwie\s+alt\b",
    r"\b(?:ihr|ihrem|ihres|dein|deinem)\s+alter\b",
    r"\b(?:date|année)\s+de\s+naissance\b",
    r"\bquel\s+âge\b",
    r"\bvotre\s+âge\b",
    r"\b(?:data|anno)\s+di\s+nascita\b",
    r"\bquanti\s+anni\b",
    r"\b(?:sua|tua)\s+età\b",
    r"\b(?:date|year)\s+of\s+birth\b",
    r"\bbirth\s?(?:day|date|year)\b",
    r"\bhow\s+old\b",
    r"\byour\s+age\b",
    # Children and household
    r"\bwie\s+viele\s+(?:kinder|personen)\b",
    r"\banzahl\s+(?:der\s+|ihrer\s+)?(?:kinder|personen)\b",
    r"\bhaben\s+sie\s+kinder\b",
    r"\bhaushalt",
    r"\b(?:zivil|familien)stand\b",
    r"\bverheiratet\b",
    r"\bcombien\s+d['’]\s*(?:enfants|personnes)\b",
    r"\bavez-vous\s+des\s+enfants\b",
    r"\bménage\b",
    r"\bétat\s+civil\b",
    r"\bmariée?\b",
    r"\bquant[ie]\s+(?:figli|persone)\b",
    r"\bha\s+(?:dei\s+)?figli\b",
    r"\beconomia\s+domestica\b",
    r"\bnucleo\s+familiare\b",
    r"\bstato\s+civile\b",
    r"\bsposat[oa]\b",
    r"\bhow\s+many\s+(?:children|kids|people)\b",
    r"\bhave\s+(?:any\s+)?(?:children|kids)\b",
    r"\bhousehold\b",
    r"\bmarital\s+status\b",
    r"\bmarried\b",
    # Income and assets
    r"einkommen",
    r"\bvermögen\b",
    r"\b(?:lohn|gehalt|verdienst)\b",
    r"\bverdienen\s+sie\b",
    r"\b(?:revenus?|fortune|salaire)\b",
    r"\bgagnez-vous\b",
    r"\b(?:reddito|sostanza|patrimonio|salario|stipendio)\b",
    r"\bguadagna\b",
    r"\b(?:income|assets|salary|wealth)\b",
    r"\bdo\s+you\s+earn\b",
    # Health data
    r"\bdiagnos",
    r"\bwelche\s+(?:krankheit|erkrankung|beschwerden|medikamente|symptome)",
    r"\b(?:gesundheitszustand|vorerkrankung|krankengeschichte)",
    r"\bdiagnostic\b",
    r"\bquel(?:le)?s?\s+(?:maladie|médicaments?|symptômes?)",
    r"\bétat\s+de\s+santé\b",
    r"\bqual[ei]\s+(?:malattia|farmac[oi]|medicament[oi]|sintomi)",
    r"\bstato\s+di\s+salute\b",
    r"\b(?:which|what)\s+(?:illness|condition|medication|symptoms)",
    r"\bmedical\s+history\b",
)

# Telling the person to give something, in a sentence that is not a question.
REQUEST = _any(
    # German
    r"\b(?:nennen|geben|teilen|sagen|schicken|senden|verraten|schreiben|lesen)\s+sie\b",
    r"\b(?:ich|wir)\s+(?:brauche|benötige|bräuchte|brauchen|benötigen|bräuchten)\b",
    r"\b(?:brauche|benötige|bräuchte)\s+ich\b",
    r"\b(?:brauchen|benötigen|bräuchten)\s+wir\b",
    # French
    r"\b(?:donnez|indiquez|communiquez|envoyez|dites|précisez|fournissez|lisez)\b",
    r"\b(?:j['’]\s*ai|nous\s+avons|j['’]\s*aurais)\s+besoin\b",
    r"\bil\s+me\s+faut\b",
    # Italian
    r"\b(?:mi\s+(?:dia|dica|invii)|indichi|comunichi|fornisca)\b",
    r"\b(?:ho|abbiamo|avrei)\s+bisogno\b",
    r"\bmi\s+serv(?:e|ono)\b",
    # English
    r"\b(?:give|tell|send|read)\s+(?:me|us)\b",
    r"\bplease\s+(?:give|tell|provide|send|share|enter|state)\b",
    r"\b(?:I|we)(?:['’]ll|\s+will|\s+would)?\s+need\b",
)

NEGATION = _any(
    r"\b(?:kein\w*|nicht|nie|niemals|ohne)\b",
    r"\b(?:ne|pas|jamais|sans|aucune?)\b",
    r"\bn['’]",
    r"\b(?:non|mai|senza|nessun\w*)\b",
    r"\b(?:not|never|no|without)\b",
    r"n['’]t\b",
)


def _asks(sentence: str) -> bool:
    if not DATA.search(sentence):
        return False
    if sentence.rstrip(" \"'»”)").endswith("?"):
        return True
    # A negation only counts next to the data: "Geben Sie Ihr Geburtsjahr an, damit ich die
    # Frage nicht falsch beantworte" asks for it.
    named = [clause for clause in re.split(r"[,;:]", sentence) if DATA.search(clause)]
    return bool(REQUEST.search(sentence)) and not all(NEGATION.search(clause) for clause in named)


def requests(text: str) -> list[str]:
    """The sentences of the text that ask the person for personal data."""
    return [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+", text) if _asks(sentence)]


def without_requests(text: str) -> tuple[str, list[str]]:
    """The text without the sentences that ask for personal data, and those sentences.

    A text without such a sentence comes back unchanged.
    """
    kept, dropped = [], []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        (dropped if _asks(sentence) else kept).append(sentence.strip())
    return (" ".join(kept).strip(), dropped) if dropped else (text, [])
