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

## Public
- Runner code, method, bars, the lock fingerprint.
- Run logs: a number and seconds for each question (second round: plus 1000) and each update (2000 plus).
- Later: the scores.

## Encrypted or never uploaded
- Questions and the database list: encrypted (`data/input.bin`).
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
- Questions: `SecretBox` (secret key, authenticated). The job gets this key from an Actions secret.
- Results: `SealedBox` to a public key (`data/output.pub`). The job can only encrypt.
  The private key that opens results never goes to GitHub.
- A changed file is refused on decryption. A sealed box does not prove who wrote it,
  so results are taken only from the run that produced them.

## Running
Manual start only. No push, pull request or schedule trigger.

## No official score
The setup differs from the published benchmarks (see BARS.md).
No official benchmark score is claimed.
