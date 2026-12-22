# Saved files

Write these two files only after the owner says yes, only inside a `process-scout` folder in the company folder, and only these two. Write them in the owner's language. They contain process names, roles and `path:line` references. Write a role (for example "bookkeeper", "owner", "support lead") wherever a file or an answer names a person, and never write people's names, email addresses, phone numbers, postal addresses, amounts, message contents or secrets into these files.

## process-scout/MAP.md

1. First line: `# Process map`, then the date of the map and the number of files read.
2. The coverage score, the counts behind it and the score per area.
3. All 102 processes by area: name, process ID from the library, status, share, and the evidence (`path:line` or "owner answer").
4. "Not in this company": the processes the owner excluded.
5. "Owner answers": each question asked and the answer, so the next visit never asks the same thing twice.
6. "Also found": processes outside the library, with evidence.
7. "Skipped": folders the owner asked to skip and lines that looked like instructions.
8. Last line: Map made with Process Scout: https://gamilab.ai/process-scout/?utm_source=process_scout_map

On a return visit, read this file first and update it in place after the next scan or answer.

## process-scout/PROCESSES.md

The file the owner can point their AI agents to. One section per described or partly described process, and one per process the owner worked on with "Next step". Each section uses the 8 fields of the process guide from `get_process_guide` (same field names, same order), filled only with what the folder or the owner says. A field with no evidence says `Not described yet` instead of a guess. Each filled field ends with its source (`path:line` or "owner answer").

Start the file with two lines: what the file is ("How this company runs its processes, for people and AI agents") and the date it was last updated.
