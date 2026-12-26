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
  signs out; no questions.
- `extra`: practice only (`set` = `sample`, `links`): `rebuild` builds once more if confirming the columns changed
  nothing about the links; `ask` creates a user with rights and asks a few invented questions that need a link.
- `ai`: `off` (default) or `on`. The app's admin pages are read for an AI model and a switch for one, and what they
  show is recorded. If they offer neither, the result says "not available" for both values; if there is a model screen
  the driver does not know, the job stops as a test fault. Nothing is simulated.
- `repeat`: places in a job's list to ask again (for example `3,7`), for `main` and `supplement`. The result says it
  is a repeat and keeps the original item numbers; each run has its own artifact.
- `commit`: the app commit, a full 40-character id, always from the same repository.
- `confirm`: a measurement of `main` starts only with the word `MEASURE`, against starting one by accident.

Official benchmark questions are not in this repository, not even encrypted: the encrypted input holds only their
file and position and a SHA-256 of the text, and the job reads the text from the publisher's file.

Table links: the runner accepts a link the app offers only if the app recommends it or offers it without a warning,
and the data supports it (every filled child value exists in a filled, unique parent column), computed from its own
copy of the data. See [runner/admin_rule.py](runner/admin_rule.py).
The links are read before the figure step and again after it; the decision is made on the second reading (only what
the one click would confirm against the rule is refused before it). Every listed link is recorded with its state before
and after; an entry the rule cannot be applied to (a hidden or composite column) is left as the app proposes.

Figures: the encrypted setup may hold, per database, a list written beforehand from the data alone: how a column is
used (sum, average, not at all) and which date column counts for a table. Where the app proposes the same, or a column
is not listed, the app's proposal is taken; otherwise the listed choice is set. No names or words are typed.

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

The app's code runs only in the app's account. The job's install steps only read and copy the app's files; the app's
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
