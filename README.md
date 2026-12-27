# Independent test of Auto-RAG

This repository runs an outside test of the app Auto-RAG on GitHub Actions.
The test and the pass bars were fixed before any run.

**State now:** trial stage. The driver operates the real app over small invented practice databases with dummy
questions. Nothing here is a result. The app itself has not been tested yet, and there are no scores.

## Method
- See [METHOD.md](METHOD.md) and [BARS.md](BARS.md). Both are shortened; the bar values are identical
  to the locked version. The full locked documents are disclosed after the verdict.
- [LOCK-FINGERPRINT.txt](LOCK-FINGERPRINT.txt) is a fingerprint of the locked test.
  The full lock is disclosed after the verdict.

## Inputs and modes
Manual start with these inputs:
- `set`: `sample` (invented data, the default) or `main` (the real test). Each has its own encrypted file,
  secret and results key.
- `mode`: `load` (default) proves the protections, decrypts, downloads the sources, checks every hash and stops.
  The app is not started and the result holds only counts. `main` asks the questions once per database.
  `supplement` asks, applies change set 1, clicks "Update now", asks, applies change set 2, waits for the app's own
  daily schedule (time set during setup), and asks again. `links` builds a copy of each database that has the same
  tables, columns, declared types and rows but no primary key, foreign key, unique or index declaration, checks that,
  reads the links, takes the figure step as in `main`, reads all links again and decides on that second list, and
  signs out; no questions. `paths` drives no app: a job without any secret runs the app's own open-questions page code and
  handlers on invented entries, served on 127.0.0.1, and checks each answer path of the driver
  ([tools/prove_paths.py](tools/prove_paths.py)). The case `paths` adds that job to another sample run.
- `extra`: practice only (`set` = `sample`, `links`): `rebuild` builds once more if confirming the columns changed
  nothing about the links; `yes` then presses Yes on links the data supports but the rule refuses for the page's
  warning (the rule's judgment stays as recorded); `ask` creates a user with rights and asks a few invented questions that need a link.
- `ai`: `off` (default) or `on`. The switch on the app's AI model page is set to this, saved and read back, with the
  model's name, size and state. If the page does not show the wanted state (for `on`: no model ready on the runner),
  the job stops as a test fault before asking. For `on` the job fetches, before the protections and before any
  decryption, the model file Qwen3-4B-Q4_K_M.gguf (about 2.5 GB, Apache-2.0) and the llama.cpp server b13269 (MIT),
  each checked against a SHA-256 written in [runner/ai_assets.py](runner/ai_assets.py); the driver presses "Test and
  use this AI" and waits for "Ready". The app's account stays without network. Nothing is simulated.
- `repeat`: places in a job's list to ask again (for example `3,7`), for `main` and `supplement`. The result says it
  is a repeat and keeps the original item numbers; each run has its own artifact.
- `commit`: the app commit, a full 40-character id, always from the same repository.
- `confirm`: a measurement of `main` starts only with the word `MEASURE`, against starting one by accident.

Official benchmark questions are not in this repository, not even encrypted: the encrypted input holds only their
file and position and a SHA-256 of the text, and the job reads the text from the publisher's file.

Table links: the runner accepts a link the app offers only if the app recommends it or offers it without a warning,
and the data supports it (every filled child value exists in a filled, unique parent column), computed from its own
copy of the data. See [runner/admin_rule.py](runner/admin_rule.py). A warning is a reason shown against the link, or
a fold for links that only overlap or cannot be used.
The sentence that the data does not prove a link, said alone under "Please decide", is an open question and not a
warning: the data check decides, and a link accepted that way is marked `asked_only`.
The links are read before the figure step and again after it; the decision is made on the second reading (only what
the one click would confirm against the rule is refused before it). Every listed link is recorded with its state before
and after, its reference on the page and `with_warning`; an entry the rule cannot be applied to (a hidden or composite
column) is left as the app proposes.

Figures: the encrypted setup may hold, per database, a list written beforehand from the data alone: how a column is
used and which date column counts for a table. `sum` and `avg` are set where the app proposes something else. `none`
means never added up or averaged: the column is set to "use" (filter, group, count) where the page offers it. A column
that is not a number, has no entry and waits hidden for a choice is set to "use" too. A number without an entry keeps the app's proposal and is marked. No column of a withheld table is opened.
The page's one button is used for what is recommended. No names or words are typed.

Open questions: after the figure and confirm steps the administrator opens "This is what I understood" by the link the
app offers and answers every question under "Please look at these first", folded ones too. Adding up a column: yes only
if the list says so (`sum`, or `last` for "only the latest value"); for several columns in one question, only those are
ticked. A price times a quantity: yes. Links: the rule above. Day and month: the page offers no answer; what the data
shows is recorded. Other proposals: yes, unless they break the column list or concern a withheld table. Nothing is typed,
With `ai` on, in `main` and `supplement`, "Learn now" is pressed once before the
questions are answered and waited for, at most 60 minutes (recorded: seconds, tables learned, ended or not, open
questions before and after); not finished is recorded and the job goes on. With `ai` off and in `links` it is never
pressed. What the page says about learning is read right before the first question, and after each update the open
questions are only counted. A question the driver cannot answer is recorded as "not answered, driver" and the job goes
on; three in one database are a test fault. Recorded: `understood` (each question's cause, words, answer and clicks; questions left
open; earlier choices changed by an answer) and the admin step `understood` with its own clicks.

Fields beside the earlier ones:
- per question (and per update stage) `reading_page`, when the app answers with its reading or readings: `choices`,
  `first_mark`, `none_of_these`, `seconds_to_choices`, and `followed` (every choice, each in a fresh conversation:
  `index`, `seconds` from click to answer, `outcome`, `evidence`, `answer`; a further question back is not clicked);
- per column `folded_personal` (the app had folded it as possibly personal) and `opened`;
- per admin step `ticks` (table boxes), `clicks` (all other clicks) and `typed`; `column_clicks` apart;
- per answer `model_mark` and `model_used`, from the answer's own "answered with / without AI" line.

## Public
- Runner code, method, bars, the lock fingerprint.
- Run logs: a number and seconds for each question (its place in the job's list; after change set 1 plus 1000, after set 2 plus 2000)
  and for each update (3000 plus).
- Later: the scores.

## Encrypted or never uploaded
- Questions and the database list: encrypted (`data/input.bin`; invented sample: `data/sample.bin`).
- Raw results: uploaded only as encrypted files.
- Expected answers: never uploaded. Grading is done away from GitHub.

## Jobs and protections
One job per database, all in parallel; the number of jobs is an input of the manual start. Before any question is
decrypted, each job proves from inside the app's own Windows account that:
- the app runs as a separate user without administrator rights;
- that user cannot read the runner's files, the question file, the results folder or the memory of the process that
  holds the key;
- it cannot open outgoing connections (IPv4, IPv6, DNS), while 127.0.0.1 works.

If a check fails, the job stops. Limits: system services of the runner are not blocked; the machine's name server is
filtered so that only GitHub's and its storage hosts resolve; the user can read what any user may read in system and
program folders; the runner has no IPv6 internet, so IPv6 is checked against a made-up local route.

The app's code runs only in the app's account (the `paths` job, which has no secret and no encrypted input, is the
exception). The job's install steps only read and copy the app's files; the app's
pinned packages (wheels only, hashes checked, requirement files checked for anything else) are placed by the runner's
own pip, and the one page script is fetched by the runner with a hash kept here. The check runs on the runner's Python,
isolated, and also proves that the app's account cannot add files to it. Not covered: which packages and versions the
app's requirement files name is the builders' choice, and their code runs inside the app's account.

A data source named in the encrypted setup is downloaded by the runner process after the protections are proven (its
address is encrypted until then); the app's account stays blocked and cannot read the download.

All screen steps and selectors are in [runner/screens.py](runner/screens.py).

## Encryption
[PyNaCl](https://pynacl.readthedocs.io/) (libsodium), version and hashes pinned in `requirements.txt`.
- Questions: `SecretBox` (secret key, authenticated). The job gets the key of the chosen set from an Actions secret.
- Results: `SealedBox` to a public key (`data/output.pub`, sample: `data/sample.pub`). The job can only encrypt.
  The private key that opens results never goes to GitHub.
- A changed file is refused on decryption. A sealed box does not prove who wrote it,
  so results are taken only from the run that produced them.

## Running
Manual start only. No push, pull request or schedule trigger.

## No official score
The setup differs from the published benchmarks (see BARS.md).
No official benchmark score is claimed.
