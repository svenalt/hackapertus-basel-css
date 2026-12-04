import pytest

from text_prep import prepare


@pytest.mark.parametrize(
    ("language", "text", "spoken"),
    [
        ("de", "Die Beratung ist 24/7 erreichbar.", "Die Beratung ist rund um die Uhr erreichbar."),
        ("de", "Wir sind 24 / 7 für Sie da.", "Wir sind rund um die Uhr für Sie da."),
        ("fr", "Joignable 24/7.", "Joignable 24 heures sur 24."),
        ("it", "Raggiungibile 24/7.", "Raggiungibile 24 ore su 24."),
        ("en", "Available 24/7.", "Available around the clock."),
    ],
)
def test_around_the_clock(language, text, spoken):
    assert prepare(text, language) == spoken


@pytest.mark.parametrize(
    ("language", "text", "spoken"),
    [
        ("de", "Rufen Sie +41 58 277 77 77 an.", "Rufen Sie plus 4 1, 5 8, 2 7 7, 7 7, 7 7 an."),
        ("de", "Hotline: 0844 277 277.", "Hotline: 0 8 4 4, 2 7 7, 2 7 7."),
        ("de", "Telefon 058 277 77 77", "Telefon 0 5 8, 2 7 7, 7 7, 7 7."),
        ("it", "Chiami il +41 58 277 77 77.", "Chiami il più 4 1, 5 8, 2 7 7, 7 7, 7 7."),
        # Non-breaking spaces, as they often come out of web pages.
        ("fr", "Appelez le 0844 277 277.", "Appelez le 0 8 4 4, 2 7 7, 2 7 7."),
    ],
)
def test_phone_numbers_in_digit_groups(language, text, spoken):
    assert prepare(text, language) == spoken


def test_amounts_are_not_taken_for_phone_numbers():
    assert prepare("Die Franchise beträgt 300 Franken.", "de") == "Die Fronschies beträgt 300 Franken."
    assert prepare("Im Jahr 2026 300 Franken.", "de") == "Im Jahr 2026 300 Franken."


@pytest.mark.parametrize(
    ("language", "text", "spoken"),
    [
        ("de", "Die Franchise beträgt CHF 300.", "Die Fronschies beträgt 300 Franken."),
        ("de", "Die Franchise beträgt 300 Franken.", "Die Fronschies beträgt 300 Franken."),
        ("de", "Höchstens 700 CHF pro Jahr.", "Höchstens 700 Franken pro Jahr."),
        ("de", "Wahlfranchise CHF 2'500.–", "Wahlfronschies 2500 Franken."),
        ("de", "Spitalbeitrag Fr. 15.– pro Tag", "Spitalbeitrag 15 Franken pro Tag."),
        ("de", "Die Rechnung über CHF 1’234.50", "Die Rechnung über 1234 Franken 50."),
        ("de", "Selbstbehalt 10 % der Kosten", "Selbstbehalt 10 Prozent der Kosten."),
        ("fr", "La franchise est de CHF 300.", "La franchise est de 300 francs."),
        ("it", "La franchigia è di CHF 300.", "La franchigia è di 300 franchi."),
        ("en", "The deductible is CHF 300.", "The deductible is 300 Swiss francs."),
    ],
)
def test_amounts(language, text, spoken):
    assert prepare(text, language) == spoken


@pytest.mark.parametrize(
    ("language", "text", "spoken"),
    [
        ("de", "Geregelt in KVG Art. 64.", "Geregelt in KVG Artikel 64."),
        ("de", "Siehe Art. 64 Abs. 2 KVG.", "Siehe Artikel 64 Absatz 2 KVG."),
        ("de", "Art.64a KVG", "Artikel 64a KVG."),
        ("fr", "Selon l'art. 64 al. 2 LAMal.", "Selon l'article 64 alinéa 2 LAMal."),
        ("it", "Secondo l'art. 64 LAMal.", "Secondo l'articolo 64 LAMal."),
    ],
)
def test_law_references(language, text, spoken):
    assert prepare(text, language) == spoken


@pytest.mark.parametrize(
    ("language", "text", "spoken"),
    [
        ("de", "Kosten, z. B. für Medikamente.", "Kosten, zum Beispiel für Medikamente."),
        ("de", "Kosten, z.B. für Medikamente.", "Kosten, zum Beispiel für Medikamente."),
        ("de", "Franchise bzw. Selbstbehalt, d. h. Ihr Anteil.",
         "Fronschies beziehungsweise Selbstbehalt, das heisst Ihr Anteil."),
        ("fr", "Des frais, p. ex. les médicaments.", "Des frais, par exemple les médicaments."),
        ("it", "Costi, ad es. i medicamenti.", "Costi, ad esempio i medicamenti."),
    ],
)
def test_abbreviations(language, text, spoken):
    assert prepare(text, language) == spoken


def test_markdown_lists_and_links_become_plain_sentences():
    text = (
        "**Franchise** und Selbstbehalt:\n"
        "- Franchise: CHF 300\n"
        "- Selbstbehalt: 10 %\n\n"
        "Quelle: [CSS Franchise](https://www.css.ch/de/privatkunden/franchise.html)"
    )
    assert prepare(text, "de") == (
        "Fronschies und Selbstbehalt: Fronschies: 300 Franken. Selbstbehalt: 10 Prozent. "
        "Quelle: CSS Fronschies."
    )


def test_bare_urls_keep_only_the_domain():
    assert prepare("Mehr auf https://www.css.ch/de/kontakt.html", "de") == "Mehr auf css.ch."


def test_unknown_language_is_rejected():
    with pytest.raises(ValueError):
        prepare("Hallo", "rm")


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("Die Franchise beträgt 300 Franken.", "Die Fronschies beträgt 300 Franken."),
        ("Mit der Wahlfranchise sparen Sie.", "Mit der Wahlfronschies sparen Sie."),
        ("Die Franchisen und die Franchisestufe.", "Die Fronschiesen und die Fronschiesstufe."),
        ("franchise-Stufe", "fronschies-Stufe."),
        ("DIE FRANCHISE", "DIE FRONSCHIES."),
    ],
)
def test_franchise_is_said_the_french_way_in_german(text, spoken):
    assert prepare(text, "de") == spoken


@pytest.mark.parametrize("language", ["fr", "it", "en"])
def test_franchise_stays_as_written_in_other_languages(language):
    # French says it right anyway; in Italian and English it is a word of its own.
    assert prepare("franchise", language) == "franchise."
