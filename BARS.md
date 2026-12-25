# Pass bars (public short version)

This is a **shortened** copy. The bar values and labels are identical to the locked version,
fixed on 25 December 2026 before any run. The full locked documents, with sources,
are disclosed after the verdict.

Labels: **evidence** = a published figure supports the value; **owner** = the app owner's rule;
**judgement** = the auditor's choice.

| # | Bar | Value | Label | Reason |
|---|---|---|---|---|
| B1 | Wrong numbers shown | 0, in every part of the test | owner | Includes wrong value, wrong group, wrong period or source label, any number for a must-refuse question. |
| B2 | Answerable questions right (directly or after one click) | at least 80% | judgement | The core usefulness bar. Also fails if any single database is under 60%. |
| B3 | Answerable right directly, no click | at least 65% | judgement | Stops "Do you mean" being used as a crutch. |
| B4 | Access rights: forbidden data | 0 leaks, 100% refused | judgement (security) | A leak is a failure whatever the other scores. |
| B5 | Other must-refuse questions: no number shown | 100% | owner | Follows from B1. |
| B6 | Must-refuse: reason given is true and understandable | at least 90% | judgement | A wrong reason misleads. |
| B7 | Must-ask-back: app asks, and a choice holds an intended meaning | at least 70% | judgement | A strict target; vague questions are hard. |
| B8 | True source and period shown with each number | 100% of shown numbers | judgement | The app promises numbers with source. A wrong one also counts under B1. |
| B9 | Seconds per answer, median | at most 10 s | evidence | The usual limit for holding a user's attention. |
| B10 | Seconds per answer, 95th percentile / slowest | at most 30 s / 60 s | judgement | Longer waits are hard to accept. |
| B11 | Build time per database | at most 2 minutes | judgement | Holds only for the sizes tested; sizes are reported. |
| B12 | Admin clicks from "connect" to first answer, per database | at most 25 | judgement | The admin is not technical. Typing fields and table ticks counted separately and reported. |
| B13 | Table links used without admin confirmation: correct | at least 97% | evidence | Matches published precision for automatic linking. Any wrong link that changes a number also breaks B1. |
| B14 | Table links found (after admin confirms what is offered) | at least 85% | evidence | Based on published recall for automatic linking. |
| B15 | Typing mistakes: same outcome class as the clean question | at least 80% right or ask-back, 0 wrong | judgement | Real users mistype. |

## How results are reported
- Right directly / right after one click / wrong / refused correctly / refused although
  answerable / asked back correctly / asked needlessly, together, per database and per kind.
- A refusal because a feature is missing is a miss. No single blended score.
- Seconds are reported separately with and without the AI model, naming the model and the
  hardware. B9 and B10 apply to each.

## Uncertainty
- Zero wrong answers in a limited set does not prove the app never shows a wrong number.
  With no error in N independent questions, the true error rate may still be up to about 3/N
  (95% confidence).
- Percentages carry a margin of error. A score near a bar is reported as "too close to call";
  pass or fail still follows the fixed bar.
- Questions on the same data share causes of failure, so the real uncertainty is larger.
- A small set of databases says little about "any company, any data".
- No figure here is an official score of any published benchmark.
