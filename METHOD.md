# Method (public short version)

This is a **shortened** copy of the locked test plan. The bar values in [BARS.md](BARS.md) are
identical to the locked version. The full locked documents are disclosed after the verdict.

## How the app is started and used
1. Start the real app as a user would: own process on 127.0.0.1, real browser, first-run page,
   admin sign-in.
2. The admin connects a database, picks all tables, builds, and confirms what the pages offer.
   No domain pack, no hand-written settings, no typed names or synonyms.
3. Admin decisions follow a rule written before the run, based only on the data. A table link is accepted only if
   the app recommends it (or offers it without a warning) and every filled value of the child column exists in a
   filled, unique parent column; no link is added by hand. A link that passes this check but is false still counts
   against the app.
4. The admin makes one normal user and withholds some data from that user.
5. The user asks each question in a fresh conversation. A "Do you mean" question back is recorded with all its
   choices. Each choice (at most six) is then followed in its own fresh conversation, one click each. The choice
   matching the intended meaning, or none, is picked during grading; the runner does not know the intended meaning.
6. The shown answer, source, period, refusal or question back, and seconds are captured.
7. Table links are also tested on a copy with key declarations removed.
8. The runner then changes the source (rows; separately a new column and a new table), lets the app update once by
   hand and once by its daily schedule, and asks the same questions again.
9. Grading happens away from GitHub, after decrypting the raw results.

## Checking expected answers
Each expected answer is computed in two independent SQL ways, fixed before any run.

## Grading

| Outcome | When |
|---|---|
| Right | All asked values correct at the shown precision, all groups present, none extra, period and source true |
| Right after click | Same, after one "Do you mean" click |
| Wrong | Any false figure, wrong group set, wrong period or source, or any figure for a must-refuse item |
| Refused correctly | Must-refuse item, no figure (truth of the reason is graded separately) |
| Refused although answerable | No figure on an answerable item, including "not supported" |
| Asked correctly | Vague item, question back with a choice that holds an intended meaning |
| Asked needlessly | Question back on an answerable item with no usable choice (also a miss) |

- A vague item answered with a figure is a miss. It is also wrong unless the answer states
  which reading it used and the figure is right for that reading.
- Percent and fraction forms are equal only if the unit shown is correct.
- Extra figures in notes are checked too.
- Crash, timeout (over 120 s) or empty page counts as a miss and is listed.
- Numbers are compared exactly by script; every item not right is then read by hand.
  No AI judge for numbers.

## Speed with and without the AI model
Two passes over the same questions, one with the AI model off and one with it on, reported
separately. If the finished app cannot switch the model off, or does not show whether the model
answered, this is stated with the results.

## What the test cannot show
- SQLite only; SQL Server, Excel and PDF not covered.
- Large databases, other languages, many users at once, daily updates over weeks.
- Behaviour on a user's own PC.
- That wrong numbers never happen.
