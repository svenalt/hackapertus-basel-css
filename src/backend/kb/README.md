# Knowledge base

One Markdown file per topic. Apertus sees all of them in its system prompt and
cites them by `id`; only cited ids that exist here become `sources` in the API
answer. The format is described in [knowledge.py](../knowledge.py). This file is
not loaded.

## Rules for entries

- Every statement must come from one of the sources below; the law articles are
  named in the text. Nothing from memory.
- Verbatim quotes only from legal texts (KVG, KVV, KLV). Under Art. 5 of the
  Swiss Copyright Act (URG), laws are not protected by copyright. Pages on
  admin.ch, ch.ch and css.ch require written permission before reproduction, so
  the entries restate their content in our own words and link to them.
- No synthetic examples. The challenge's sample bills (`data/synthetic_leistungsabrechnung*.pdf`)
  were cited as if they were sources, so they are not in the knowledge base;
  `tests/test_calculator.py` checks both of them, and the bot works a bill through
  `calculator.py` when the caller names the amounts.
- No recommendations. The CSS rule of thumb on css.ch ("Krankheitskosten unter
  CHF 2'000: Franchise CHF 2'500") is deliberately left out: the bot must not
  recommend a deductible.
- `stand` is the year the stated amounts apply to; check every entry when the
  law changes, at the latest every 1 January.

## Sources (read on 4 December 2026)

| Source | Version |
| --- | --- |
| KVG, SR 832.10, Art. 1a, 7, 8, 16, 16a, 29, 42, 64, 64a ([fedlex](https://www.fedlex.admin.ch/eli/cc/1995/1328_1328_1328/de)) | as of 1 July 2026 |
| KVV, SR 832.102, Art. 36, 90, 93–95, 103–105 ([fedlex](https://www.fedlex.admin.ch/eli/cc/1995/3867_3867_3867/de)) | as of 22 October 2026 |
| KLV, SR 832.112.31, Art. 12e, 38a ([fedlex](https://www.fedlex.admin.ch/eli/cc/1995/4964_4964_4964/de)) | as of 1 August 2026, unchanged on 1 January 2027 |
| BAG: Kostenbeteiligung, Kostenbeteiligung der in der Schweiz versicherten Personen, Prämien und Kostenbeteiligung (FAQ), Wahlfranchisen, Spitalbehandlung, Prämienverbilligung, Differenzierter Selbstbehalt, KVG-Änderung Paket 2 | pages updated 2025–2026 |
| BAG fact sheet "Wechsel der Krankenkasse" | 29 September 2026 |
| priminfo.admin.ch: Prämienrechner, Sparen, Wechsel, FAQ, Prämienverbilligung | release 2026-10-22 |
| ch.ch: Kosten für Krankenkasse; Notfälle und Gefahren (emergency number 144) | updated 30 July 2025; read on 4 December 2026 |
| css.ch: Kostenbeteiligung, Franchise ändern, Kontakt, Frage zur Rechnung, Frage zu Leistungen, myCSS, Medizinische Hilfe, Medizinische Beratung: 24h Rat per Telefon, Kids Line; fact sheet "Berechnung der Kostenbeteiligung" | fact sheet valid from 1 January 2024 |

## Known conflicts and upcoming changes

- **Deadline for changing the deductible.** BAG and css.ch give 30 November for
  a lower and 31 December for a higher deductible. The CSS page "Franchise
  ändern" says the last working day of November and of December, and
  priminfo recommends 15 November. For the change to 2027, the BAG and CSS dates
  are the same (30 November 2026 is a Monday, 31 December 2026 a Thursday).
  Check `franchise-wechsel` again for 2028.
- **Maternity.** From 1 January 2027, pregnant women pay no cost share from the
  start of the pregnancy, not only from week 13 (`mutterschaft`). Remove the
  2026 wording after the turn of the year.
- **Under consultation, not in force:** a higher ordinary deductible
  (Vernehmlassung EDI, March 2026) and a co-payment for emergency-room visits.
  Neither is in the knowledge base.
- **Screening without deductible.** `vorsorge-ohne-franchise` lists the
  cantons with a colorectal cancer programme from KLV Art. 12e. The list is the
  same in the version of 1 January 2027; it has grown with past revisions, so
  check it with every new version of the KLV.
- **Treatment abroad.** The statement that a cost share paid in an EU or EFTA
  state does not count towards the Swiss deductible comes from a BAG page
  written for insured persons who live abroad. It describes treatment with the
  European Health Insurance Card, which is why `leistungen-im-ausland` words it that way.
- **Short-term insurance.** KVV Art. 103 Abs. 5 allows a flat cost share of
  CHF 250 per 90 days for adults insured for less than a calendar year. It is
  not in the knowledge base, and the deductible check in `pipeline.py` treats
  CHF 250 as a deductible that does not exist.
- **Scope step.** Before the answer, `pipeline.py` asks the model whether the
  question is on a topic of the knowledge base, with the titles of the entries
  and a list of topics outside it (`OUT_OF_SCOPE_TOPICS` in `prompts.py`:
  what basic insurance pays for, insurance models, other insurances). A
  question on one of those gets a fixed handover. A new entry on such a topic
  is only used once the topic is taken out of that list and of `SCOPE_SYSTEM`.
- **Publishers and channels.** An answer names who publishes the page of each
  source, and the app labels the link with it. The names are listed by host in
  `PUBLISHERS` in [knowledge.py](../knowledge.py); a test fails for an entry
  that links to a host not listed there. An entry that is a channel a person
  can turn to (a contact, a portal, an office) also belongs in
  `HANDOVER_SOURCES` in `prompts.py`, or a handover written by the model does
  not cite it.
- **File names.** The id of an entry is its file name, and it is the label the
  model cites the entry by: name a new file after its topic.
- **Order of the files.** The model sees the entries in file order and tends to
  cite the first one when no entry fits, for example with a clarifying
  question. With an entry on treatment abroad in first place, it was cited for
  test questions 4 and 8. Keep `css-kostenbeteiligung`, the general entry with
  the worked example, first.
- **Errors in sources:** the second example in the CSS fact sheet miscalculates
  10 % of 1425.25 (prints 145.50), so the knowledge base uses only its first
  example (CHF 450, cost share CHF 315).
