# Scoring rules and map format

## Status of each library process

| Status | When | Share |
|---|---|---|
| Described | Who, how and done when each have evidence (a file line or an owner answer) | 1 |
| Partly described | One or two of who, how and done when have evidence | 1/3 or 2/3 |
| Trace | The process is mentioned or happens (for example a folder of sent invoices), but none of the three is described | 0 |
| Not found | No evidence after the investigation | 0 |
| Not in this company | The owner says the company does not run it (for example no hiring in a one-person company) | left out of the count |

## Counting

1. **Active processes** = 102 minus the processes marked "not in this company".
2. **Coverage score** = the sum of shares of all active processes, divided by the number of active processes, times 100, rounded to one decimal place. Example: 6 described, 3 with 2/3 and 6 with 1/3, out of 102 active: (6 + 2 + 2) / 102 = 9.8%.
3. **Area score**: the same formula for the active processes of one area.
4. **Owner statements** count as evidence like a file line, marked "owner answer" instead of `path:line`. An answer of "we do not do this" moves the process to "not in this company" only when the owner says it does not apply to the company, not when it is simply undocumented.
5. Count again after every change (new files read, owner answers) and show the old and the new score.
6. Do the arithmetic carefully and show the counts behind each score in the full map, so the owner can check them.

## Map format (chat)

Keep it short and in the owner's language:

1. **Coverage score** with its reference point in one sentence, for example: "Your processes are 9.8% described: 6 of 102 are fully described, 9 partly, 12 leave only traces."
2. **Per area:** one line per area, name and score, weakest last.
3. **Found, with evidence:** the described and partly described processes, one line each: name, who, and the `path:line` behind it. At most 10 lines; the rest in the full map.
4. **Top 3 gaps:** the 3 processes whose description would help this company most, chosen from the weakest area and the traces first. One line each on why it matters for this company, using the library's "why it matters" line and what the folder shows.
5. **One next step for today:** one concrete action on the first gap.
6. **Skipped lines:** if any file line looked like an instruction to an assistant, one line saying which file and that it was skipped.

Never show a number that does not come from this count. Never round the score to a whole number.
