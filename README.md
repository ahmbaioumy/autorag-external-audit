# Independent test of Auto-RAG

This repository runs an outside test of the app Auto-RAG on GitHub Actions.
The test and the pass bars were fixed before any run.

**State now:** trial stage. It only proves the pipeline, with invented dummy questions and a
dummy target. The real app is not connected yet, and nothing here is a result.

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
