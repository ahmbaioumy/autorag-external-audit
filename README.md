# Independent test of Auto-RAG

This repository runs an outside test of the app Auto-RAG on GitHub Actions.
The test and the pass bars were fixed before any run.

**State now:** trial stage. The driver operates the real app over small invented practice databases with dummy
questions. Nothing here is a result.

## Method
- See [METHOD.md](METHOD.md) and [BARS.md](BARS.md). Both are shortened; the bar values are identical
  to the locked version. The full locked documents are disclosed after the verdict.
- [LOCK-FINGERPRINT.txt](LOCK-FINGERPRINT.txt) is a fingerprint of the locked test.
  The full lock is disclosed after the verdict.

## Public
- Runner code, method, bars, the lock fingerprint.
- Run logs: a running number and seconds for each question.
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
