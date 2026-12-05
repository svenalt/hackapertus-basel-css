# Mock users and data

Demo accounts with past chats and statements of benefits. The API adds them to its
database when it first uses it (`__init__.py`, called from `db.py`), unless `NO_MOCK_DB`
is set to any value but `0`, `false` or `no`. A user whose insurance number is already in
the database is left as it is, so restarts add nothing twice and changes made in the app
stay.

These credentials are public. Set `NO_MOCK_DB=1` on any installation that real people use.

## Logins

Log in at `/login` in the app with the insurance number and the password.

| Name | Insurance number | Password | Email | Deductible | Statements |
| --- | --- | --- | --- | --- | --- |
| Sven Sven | `1111` | `password` | sven@example.ch | 300 | 2 |
| Joaquin Joaquin | `2222` | `password` | joaquin@example.ch | 1'500 | 4 |
| Alba Alba | `3333` | `password` | alba@example.ch | 500 | 3 |
| Reto Reto | `4444` | `password` | reto@example.ch | 2'500 | 2 |
| Daniele Daniele | `5555` | `password` | daniele@example.ch | 1'000 | 2 |

All use German, except Alba (`3333`), who uses French, and Daniele (`5555`), who uses Italian:
their chats and statements are in that language too. If a login fails, someone registered that insurance number before the mock
users were added: delete that user, or the database (in Docker the `api-storage` volume),
and restart the API.

## What each user has

- Two past chats about cost sharing (deductible, own share, hospital, bills, treatment
  abroad), written by hand from the knowledge base (`conversations.py`).
- Their statements of benefits as documents CSS sent them (`origin` `insurer`, "From CSS"
  in "My documents"), dated the day they were issued. The PDFs themselves are neutral and
  marked synthetic; only the app says they came from CSS. The statements cover one
  calendar year: each uses up what is left of the user's deductible and of the 700 francs
  of own share.
- A chat for each statement but the newest, which is still unread: the user asked about
  it two days after it arrived. The answer is the one the voicebot gives for a statement
  (`statement.py`, `explanation.py`). The unread one can be asked about with "Ask" in
  "My documents" or from the chat's attach menu.

The PDFs are in `invoices/<insurance number>/` and can also be uploaded by hand in the
chat: the voicebot works out their amounts exactly.

## Files

| File | What it holds |
| --- | --- |
| `__init__.py` | Adds the users, chats and statements to the database |
| `users.py` | The users: login, name, address, deductible |
| `conversations.py` | Their past chats |
| `make_invoices.py` | Script that writes the statements |
| `invoices/`, `invoices.json` | The statements, and which user and chat question each belongs to |
| `add_user.py` | Script that adds one more user by hand |

## Writing the statements: `make_invoices.py`

Writes 2 to 5 statements per user, picked at random, in the layout of
`data/synthetic_leistungsabrechnung.pdf` that `statement.py` reads, with the split of
`calculator.py`. A statement is in the user's language: German, French
(`decompte_prestations_<date>.pdf`) or Italian (`conteggio_prestazioni_<date>.pdf`),
with labels `statement.py` reads as well; English gets German. Each one is marked as synthetic, and practices and amounts are made up.
Run it after changing the users, the services or the layout, then commit `invoices/` and
`invoices.json`. From `src/backend` (fpdf2 is needed only for this script):

```bash
uv run --with fpdf2 python -m mock.make_invoices
```

`--seed` picks other statements (default `2026`; the same seed gives the same files):

```bash
uv run --with fpdf2 python -m mock.make_invoices --seed 7
```

Users already in a database keep their old statements: delete them first to see new ones.

## Adding one user: `add_user.py`

Adds a user with the given details; without options, Anna Demo (`100.000.001`). A user with
the same insurance number or email is left as it is. From `src/backend`:

```bash
uv run python -m mock.add_user
```

```bash
uv run python -m mock.add_user --insurance-number 100.000.002 --password anderes-passwort --first-name Max
```

Options: `--insurance-number`, `--password`, `--first-name`, `--last-name`, `--email`,
`--language`.
