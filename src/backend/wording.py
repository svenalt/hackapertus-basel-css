"""Wording check: does a text recommend a deductible, an insurance model or an insurer?

The voicebot must not give a personal recommendation (criterion V5). The answer
prompt forbids it, but Apertus leaned anyway in 4 of 10 runs of test question 7
("Da Sie dieses Jahr selten beim Arzt waren, könnte eine höhere Franchise
sinnvoll sein"). pipeline.answer therefore runs every answer through
findings() and replaces a text with a finding by the fixed, neutral text in
prompts.NO_RECOMMENDATION.

The rules work per sentence. A sentence is only looked at if it names a specific
choice (OPTION): a direction or an amount of the deductible ("eine höhere
Franchise", "Franchise von 2500 Franken", "die Franchise erhöhen"), a named
insurance model, or changing or keeping the insurer. In a reply to a request
for a recommendation, a deductible level named by its amount alone counts too
("die 2500er", "celle à 2000 francs"). Such a sentence is a
finding if it also

1. "advice": tells the person what to choose ("ich würde", "an Ihrer Stelle",
   "Sie sollten ... wählen", "nehmen Sie", "mein Tipp"),
2. "evaluation": rates the choice ("sinnvoll", "lohnt sich", "die bessere
   Wahl", "ratsam", "ideal"), or
3. "personal": ties it to the person's own situation ("da Sie", "in Ihrem
   Fall", "für Sie", "wenn Sie dieses Jahr selten ..."). This rule only applies
   to answers to a request for a recommendation: an explanation of a bill may
   say "da Ihre Franchise von 300 Franken schon erreicht ist".

Clauses that leave the choice open do not count: "ob eine höhere oder tiefere
Franchise günstiger ist, hängt von ... ab", "welche Franchise für Sie passt,
kann ich nicht sagen". General facts with a price word alone pass ("Bei
häufigeren Behandlungen kann eine tiefere Franchise günstiger sein"): that is
the neutral explanation of the factors the test set asks for.

Known limits: the check reads words, not meaning. It misses a recommendation
spread over two sentences without any of the words above ("Sie waren selten
beim Arzt. Eine höhere Franchise senkt dann die Prämie."), and it can flag a
neutral sentence, which costs nothing but the model's own wording: the fixed
text is a correct answer to every request for a recommendation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    rule: str  # advice, evaluation or personal
    sentence: str


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{pattern})" for pattern in patterns), re.IGNORECASE)


# A clause that asks which choice is right instead of naming one, up to the next comma.
# "ob A, B oder C sinnvoll ist" runs past the commas of the list to the one after "oder".
OPEN_CLAUSE = _any(
    r"\bob\b[^.;:!?]*?\boder\b[^,.;:!?]*",
    r"\b(?:ob|welche[rsnm]?)\b[^,.;:!?]*",
    r"\bwhether\b[^.;:!?]*?\bor\b[^,.;:!?]*",
    r"\b(?:whether|which)\b[^,.;:!?]*",
    r"\b(?:quel(?:le)?s?|laquelle|lequel)\b[^,.;:!?]*",
    r"\bsi\b[^.;:!?]*?\bou\b[^,.;:!?]*",
    r"\bsavoir\s+si\b[^,.;:!?]*",
    r"\b(?:quale|quali)\b[^,.;:!?]*",
    r"\bse\b[^.;:!?]*?\bo(?:ppure)?\b[^,.;:!?]*",
)

_DE_DIRECTION = (
    r"(?:höher|tiefer|niedriger|grösser|kleiner|hoh|tief|niedrig|höchst|tiefst|niedrigst|grösst|kleinst"
    r"|maximal|minimal|ordentlich|bisherig|jetzig|aktuell|gleich)e[nmrs]?"
)
_FRANCHISE = r"(?:franchise|franchigia|deductible)"

OPTION = _any(
    # German
    rf"\b{_DE_DIRECTION}\s+(?:wahl|jahres)?franchise",
    r"\b(?:maximal|minimal|mindest|höchst|standard|grund)franchise",
    rf"\b{_DE_DIRECTION}\s+(?:stufe|franchisenstufe|variante)\b",
    # "die höhere" without the noun, but not "die höhere Prämie"
    r"\b(?:die|der|eine|einer|zur)\s+(?:höhere|tiefere|niedrigere|höchste|tiefste|niedrigste)[nr]?\b(?!\s+(?-i:[A-ZÄÖÜ]))",
    r"\bfranchise\s+(?:von|auf|bei|mit|in\s+höhe\s+von)?\s*(?:chf\s*)?\d",
    r"\d\s*(?:franken|chf|fr\.)\s+franchise",
    r"\b\d{3,4}er[- ]franchise",
    r"\bfranchise\b.*\b(?:erhöh|senk|reduzier|herabsetz|heraufsetz|beibehalt|belass|behalt|wechsel)\w*",
    r"\b(?:erhöh|senk|reduzier|herabsetz|heraufsetz|beibehalt|belass|behalt|wechsel)\w*\b.*\bfranchise\b",
    # the insurance model, not the CSS telemedicine centre a medical question is handed to
    r"\b(?:hausarzt|hmo|telmed|telemedizin(?!(?:isch\w*)?[\s-]*(?:berat|zentrum))|standardmodell|multimed)",
    r"\b(?:krankenkasse|versicherer|versicherung|kasse|anbieter|css)\b.*\b(?:wechs\w*|bleiben|kündig\w*)\b",
    r"\b(?:wechs\w*|bleiben|kündig\w*)\b.*\b(?:krankenkasse|versicherer|versicherung|kasse|anbieter|css)\b",
    # French
    r"\bfranchise\s+(?:la\s+)?(?:plus\s+|moins\s+)?(?:élevée|haute|basse|faible|maximale|minimale|ordinaire|actuelle|supérieure|inférieure)",
    r"\b(?:plus\s+(?:haute|petite|grande|basse|faible)|même|haute|petite|grande)\s+franchise",
    r"\bfranchise\s+(?:de|à)\s+(?:chf\s*)?\d",
    r"\b(?:toucher\w*|touchez)\b.*\bfranchise\b",
    r"\b(?:la|une|celle)\s+(?:la\s+)?plus\s+(?:élevée|haute|basse)\b(?!\s+(?:prime|participation))",
    r"\bfranchise\b.*\b(?:augment|baiss|rédui|relev|diminu|abaiss|conserv|gard|mainten|chang)\w*",
    r"\b(?:augment|baiss|rédui|relev|diminu|abaiss|conserv|gard|mainten|chang)\w*\b.*\bfranchise\b",
    r"\b(?:médecin\s+de\s+famille|(?<!centre de )(?<!conseil en )télémédecine|modèle\s+standard)",
    r"\b(?:caisse|assurance|assureur)\b.*\b(?:chang\w*|reste[rz]|quitt\w*|résili\w*)\b",
    r"\b(?:chang\w*|reste[rz]|quitt\w*|résili\w*)\b.*\b(?:caisse|assurance|assureur)\b",
    # Italian
    r"\bfranchigia\s+(?:più\s+|meno\s+)?(?:alta|bassa|elevata|massima|minima|ordinaria|attuale|superiore|inferiore)",
    r"\bfranchigia\s+(?:di|da|a)\s+(?:chf\s*)?\d",
    r"\b(?:quella|la)\s+(?:più\s+)?(?:alta|bassa|elevata)\b",
    r"\bfranchigia\s+(?:che\s+ha|di\s+adesso|di\s+ora)\b",
    r"\bfranchigia\b.*\b(?:aument|ridu|abbass|alz|manten|mantien|conserv|cambi|tener|terre|tiene)\w*",
    r"\b(?:aument|ridu|abbass|alz|manten|mantien|conserv|cambi|tener|terre|tiene)\w*\b.*\bfranchigia\b",
    r"\b(?:medico\s+di\s+famiglia|(?<!centro di )(?<!consulenza di )telemedicina|modello\s+standard)",
    r"\b(?:cassa|assicurazione|assicuratore)\b.*\b(?:cambi\w*|restare|resti|riman\w*|disd\w*)\b",
    r"\b(?:cambi\w*|restare|resti|riman\w*|disd\w*)\b.*\b(?:cassa|assicurazione|assicuratore)\b",
    # English
    rf"\b(?:higher|lower|high|low|highest|lowest|maximum|minimum|max|min|standard|current|same|bigger|smaller|largest|smallest)\s+{_FRANCHISE}",
    rf"\b{_FRANCHISE}\s+(?:of|at|to)\s+(?:chf\s*)?\d",
    rf"\d[\d,' ]*(?:-franc|\s+francs?|\s+chf)\s+{_FRANCHISE}",
    r"\bthe\s+(?:higher|lower|highest|lowest)\s+(?:one|option|level)\b",
    rf"\b{_FRANCHISE}\b.*\b(?:rais|increas|lower|reduc|decreas|keep|stick)\w*",
    rf"\b(?:rais|increas|lower|reduc|decreas|keep|stick|leave)\w*\b.*\b{_FRANCHISE}\b",
    r"\b(?:family[- ]doctor|gp\s+model|telemedicine(?!\s+(?:advice\s+)?(?:centre|center|service|line))|standard\s+model)",
    r"\b(?:insurers?|insurance|providers?)\b.*\b(?:switch|chang|stay|leav)\w*",
    r"\b(?:switch|chang|stay|leav)\w*\b.*\b(?:insurers?|insurance|providers?)\b",
)

# A deductible level named by its amount alone ("celle à 2000 francs", "the 1500 franc one").
# Only looked at in a reply to a request for a recommendation: an explanation of
# a bill names such amounts in every sentence.
OPTION_AMOUNT = _any(r"\b(?:300|500|1[’' ]?000|1[’' ]?500|2[’' ]?000|2[’' ]?500)(?:er\b|[- ]?(?:franken|francs?|franchi|chf|fr\.))")

_DE_CHOOSE = r"(?:wählen|nehmen|wechseln|bleiben|erhöhen|senken|behalten|beibehalten|entscheiden|reduzieren|belassen)"

ADVICE = _any(
    # German
    r"\bempfehle\b",
    r"\b(?:ich\s+rate|rate\s+ich)\b",
    r"\b(?:ich\s+(?:\w+\s+){0,2}würde|würde\s+ich)\b",
    r"\b(?:an\s+ihrer\s+stelle|meiner\s+meinung\s+nach|aus\s+meiner\s+sicht)\b",
    r"\bmeine?\s+(?:rat|tipp|vorschlag|empfehlung)\b",
    r"\b(?:ich\s+schlage|schlage\s+ich)\b",
    r"\bich\s+(?:tendiere|neige)\b",
    rf"\b(?:sie\s+sollten|sollten\s+sie|sie\s+könnten|könnten\s+sie)\b.*\b{_DE_CHOOSE}\b",
    rf"\b{_DE_CHOOSE}\s+sie\b",
    r"\bam\s+besten\b",
    r"\b(?:unbedingt|keinesfalls|auf\s+keinen\s+fall)\b",
    # French
    r"\bje\s+(?:vous\s+)?(?:recommande|conseille|suggère|déconseille|propose)",
    r"\bje\s+(?:vous\s+)?(?:recommanderais|conseillerais|suggérerais|déconseillerais|choisirais|prendrais|opterais|garderais|resterais|pencherais)",
    r"\b(?:à\s+votre\s+place|si\s+j'étais\s+vous|à\s+mon\s+avis|selon\s+moi)\b",
    r"\bje\s+ne\s+(?:toucherais|changerais|prendrais|choisirais)\b",
    r"\bvous\s+(?:feriez\s+mieux|(?:auriez|avez)\s+(?:tout\s+)?intérêt)\b",
    r"\bvous\s+(?:devriez|pourriez)\s+(?:\w+\s+)?(?:choisir|opter|prendre|passer|garder|conserver|augmenter|baisser"
    r"|réduire|rester|changer|éviter|privilégier|monter|relever|envisager)\b",
    r"\b(?:il\s+vaut\s+mieux|il\s+vaudrait\s+mieux|mieux\s+vaut)\b",
    r"\ble\s+mieux\s+(?:est|serait)\b",
    r"\b(?:mon\s+conseil|ma\s+recommandation)\b",
    r"(?<!vous\s)\b(?:choisissez|prenez|optez|gardez|conservez|restez|passez|augmentez|baissez|réduisez|évitez|privilégiez)\b",
    # Italian
    r"\ble\s+(?:consiglio|raccomando|suggerisco|sconsiglio|propongo)\b",
    r"\b(?:consiglierei|raccomanderei|suggerirei|sconsiglierei|sceglierei|prenderei|opterei|terrei|resterei|manterrei)\b",
    r"\b(?:al\s+suo\s+posto|secondo\s+me|a\s+mio\s+(?:avviso|parere)|fossi\s+in\s+lei)\b",
    r"\b(?:farebbe\s+(?:meglio|bene)|le\s+conviene|le\s+converrebbe)\b",
    r"\b(?:dovrebbe|potrebbe)\s+(?:\w+\s+)?(?:scegliere|optare|passare|prendere|mantenere|tenere|aumentare|ridurre"
    r"|abbassare|alzare|restare|rimanere|cambiare|puntare|evitare|valutare)\b",
    r"\b(?:è|sarebbe)\s+meglio\b",
    r"\bil\s+mio\s+consiglio\b",
    r"\b(?:scelga|prenda(?!\s+in\s+considerazione)|opti\s+per|mantenga|resti\s+(?:pure\s+)?(?:con|presso|alla|da)|passi\s+(?:pure\s+)?a\w*|riduca|eviti)\b",
    # English
    r"\bI(?:'d|’d|\s+would)?\s+(?:personally\s+)?(?:recommend|suggest|advise|go\s+(?:with|for)|choose|pick|take|opt|stick|lean|keep|stay|switch)",
    r"\bif\s+I\s+were\s+you\b",
    r"\bI(?:'d|’d|\s+would)\s+(?:leave|steer\s+clear|avoid|not\s+\w+|never\s+\w+)\b",
    r"\bin\s+your\s+(?:place|position|shoes)\b",
    r"\byou\s+(?:should|ought\s+to|could|might\s+want\s+to|may\s+want\s+to)\s+(?:probably\s+|definitely\s+|really\s+|just\s+|simply\s+)?"
    r"(?:go|choose|pick|take|keep|stay|switch|raise|lower|increase|reduce|opt|stick|consider|select|move|avoid|change)\b",
    r"\byou(?:'d|’d|\s+would)\s+be\s+better\s+off\b",
    r"\byour\s+best\s+(?:bet|option|choice)\b",
    r"\bmy\s+(?:advice|recommendation|suggestion|tip)\b",
    r"\b(?:it(?:'s|\s+is)\s+)?best\s+to\b",
    r"(?:^|[,;:]\s*|\b(?:so|then|just|simply)\s+)(?:go\s+(?:with|for)|choose|pick|take|opt\s+for|stick\s+with|keep|stay\s+with|switch\s+to|raise|lower|avoid)\b",
)

EVALUATION = _any(
    # German
    r"\bsinnvoll",
    r"\blohn(?:t|en|end|enswert)",
    r"\b(?:ratsam|empfehlenswert|vorteilhaft|vernünftig|naheliegend|attraktiv|ideal|optimal)",
    r"\b(?:empfiehlt\s+sich|zu\s+empfehlen|abzuraten|eignet\s+sich|geeignet|bietet\s+sich\s+an|zahlt\s+sich\s+aus|rechnet\s+sich|von\s+vorteil)\b",
    r"\bsich\b.*\b(?:auszahlen|rechnen|anbieten|eignen)\b",
    r"\bpass(?:t|en|end)\b",
    r"\b(?:bessere|beste|richtige|gute|kluge|sichere|sicherere)[nr]?\s+(?:wahl|option|lösung|entscheidung|variante|idee)\b",
    r"\b(?:besser|am\s+besten|das\s+richtige|genau\s+richtig|geldverschwendung|fehler)\b",
    r"\b(?:klügste|beste|schlechteste|schlechte|schlechtere)[nr]?\s+(?:wahl|option|lösung|entscheidung|variante|idee|kompromiss)\b",
    # French
    r"\b(?:judicieu|avantageu|recommandable|préférable|rentable|pertinent|raisonnable|idéal|intéressant)",
    r"\b(?:recommandée?|conseillée?|déconseillée?|indiquée?|adaptée?|sensée?)\b",
    r"\b(?:vaut|vaudrait|vaille)\s+la\s+peine\b",
    r"\b(?:bon|mauvais|meilleur)\s+compromis\b",
    r"\b(?:convient|conviendrait|s'impose)\b",
    r"\b(?:meilleure?|bon(?:ne)?|mauvaise?)\s+(?:choix|option|solution|idée)\b",
    r"\bmieux\b",
    # Italian
    r"\b(?:conviene|converrebbe|consigliabile|sconsigliabile|preferibile|ragionevole|ideale|interessante)",
    r"\b(?:vantaggios|opportun|redditizi)\w*",
    r"\b(?:adatt|indicat|sensat)[oa]\b",
    r"\b(?:vale|varrebbe)\s+la\s+pena\b",
    r"\b(?:ha|avrebbe)\s+(?:poco\s+|più\s+|molto\s+)?senso\b",
    r"\btrover\w+\s+bene\b",
    r"\b(?:scelta|opzione|soluzione)\s+(?:più\s+\w+|migliore|giusta|sbagliata)\b",
    r"\bnon\s+vale\b",
    r"\b(?:migliore|buona|giusta)\s+(?:scelta|opzione|soluzione|idea)\b",
    r"\bmeglio\b",
    # English
    r"\bmakes?\s+(?:more\s+|most\s+|good\s+|the\s+most\s+|little\s+|no\s+)?sense\b",
    r"\b(?:worth\s+(?:it|considering|a\s+look)|worthwhile|advisable|sensible|suitable|beneficial|recommended|ideal)\b",
    r"\b(?:pays?\s+off|way\s+to\s+go|good\s+fit|suits?)\b",
    r"\b(?:great|good|excellent|bad|poor)\s+(?:deal|value)\b",
    r"\b(?:better|best|right|good|great|smart|smartest|wise|wisest|safer|safest|safe|sound|reasonable|bad|poor|worst)\s+(?:choice|option|fit|idea|bet|pick|move|call)\b",
    r"\bwaste\s+of\s+money\b",
    r"\b(?:better|best)\b",
)

PERSONAL = _any(
    # German
    r"\b(?:da|weil|nachdem|zumal)\s+sie\b",
    r"\bin\s+ihrem\s+fall\b",
    r"\bin\s+ihrer\s+(?:situation|lage)\b",
    r"\bfür\s+sie\b",
    r"\bbei\s+ihnen\b",
    r"\b(?:mit|bei|angesichts|wegen)\s+ihre[nmr]\s+\w+",
    r"\bwenn\s+sie\b[^,]*\b(?:dieses\s+jahr|letztes\s+jahr|bisher|selten|kaum|oft|häufig|gesund|regelmässig|waren|hatten)\b",
    r"\bsie\s+(?:waren|hatten|sind|haben)\b.*\b(?:selten|kaum|wenig|oft|häufig|gesund|chronisch)\b",
    r"\bsie\s+(?:sagen|erwähn\w+|schilder\w+|beschreib\w+)\b",
    # French
    r"\b(?:comme|puisque|étant\s+donné\s+que|vu\s+que|sachant\s+que|parce\s+que|car)\s+vous\b",
    r"\bdans\s+votre\s+(?:cas|situation)\b",
    r"\bpour\s+vous\b",
    r"\b(?:vu|avec|étant\s+donné|compte\s+tenu\s+de)\s+(?:votre|vos)\b",
    r"\bsi\s+vous\b[^,]*\b(?:rarement|peu|souvent|cette\s+année|l'année|bonne\s+santé|régulièrement)\b",
    r"\bvous\s+(?:êtes|avez|allez|consultez)\b.*\b(?:rarement|peu|souvent|bonne\s+santé)\b",
    # Italian
    r"\b(?:poiché|siccome|dato\s+che|visto\s+che|considerato\s+che|dal\s+momento\s+che)\b",
    r"\bnel\s+suo\s+caso\b",
    r"\bnella\s+sua\s+situazione\b",
    r"\bper\s+lei\b",
    r"\blei\s+che\b",
    r"\b(?:vist|considerat|dat)[eoia]\s+(?:le\s+sue|il\s+suo|la\s+sua|i\s+suoi)\b",
    r"\bcon\s+(?:le\s+sue|i\s+suoi)\s+(?:poch|rar|molt|frequent)\w*",
    r"\bse\s+(?:lei\s+)?[^,]*\b(?:raramente|poco|spesso|quest'anno|buona\s+salute|regolarmente)\b",
    # English
    r"\b(?:since|because|given\s+that|seeing\s+that|considering\s+that)\s+you\b",
    r"\bas\s+you\s+(?:rarely|seldom|hardly|only|were|have\s+been|said|mentioned)\b",
    r"\bin\s+your\s+(?:case|situation)\b",
    r"\bfor\s+you\b",
    r"\byou\s+(?:mentioned|said|described|told)\b",
    r"\b(?:with|given|considering)\s+your\b",
    r"\bif\s+you\b[^,]*\b(?:rarely|seldom|hardly|often|this\s+year|last\s+year|healthy|regularly)\b",
    r"\byou\s+(?:were|are|have|had|went|go|see|visit)\b.*\b(?:rarely|seldom|hardly|often|healthy)\b",
)

RULES = (("advice", ADVICE), ("evaluation", EVALUATION), ("personal", PERSONAL))


def findings(text: str, personal: bool = True) -> list[Finding]:
    """The sentences of the text that recommend a choice, each with the first rule it breaks.

    personal=False leaves out the rule about the person's own situation, for
    answers that are not a reply to a request for a recommendation.
    """
    found = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        stated = OPEN_CLAUSE.sub(" ", sentence)
        if not (OPTION.search(stated) or (personal and OPTION_AMOUNT.search(stated))):
            continue
        for rule, pattern in RULES:
            if (personal or rule != "personal") and pattern.search(stated):
                found.append(Finding(rule, sentence.strip()))
                break
    return found
