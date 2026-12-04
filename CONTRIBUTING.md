# Contributing

Thank you for looking. This is a small project with one maintainer, so replies can take a week or two.

## Ways to help

- **Tell us what happened.** You ran the pipeline or the placer and something failed, confused you or worked: open an
  issue with the form that fits. A board that was built and powered is the most useful report of all.
- **Find a flaw in a board.** Look closely at a board in `boards/` and report what a careful reviewer would mark.
  First reports are credited in `boards/FINDINGS.md`.
- **Add a lesson.** Something cost you a board spin or a day: write it as a section of `docs/02-lessons-learned.md` (what
  went wrong, what to do instead, how it was found: measured, reviewed or suspected) and add its number to a stage in
  `toolkit/lessons_index.py`.
- **Add a verified part.** A `kb/parts/<part>.json` built from the datasheet of the exact orderable part number, with
  the source and the date you checked it. No vendor PDFs in the repo.
- **Fix or improve the code.** For anything bigger than a small fix, open an issue first so the work is not wasted.

## Rules for a pull request

1. **Run the checks** before you push:
   ```
   python tools/privacy_check.py
   python pipeline/pcb.py pipeline/examples/demo5v test
   python toolkit/lessons_index.py --check
   ```
2. **Generated files are never edited by hand.** Change the source or the generator and rerun the stage.
3. **A check that fails is fixed at its cause.** A pull request that loosens a limit or skips a check to get a pass needs
   a reason a reviewer can test.
4. **No personal or machine details**: names, email addresses, home folders, serial numbers, order numbers, photos with
   location data. `tools/privacy_check.py` catches the common ones, inside zips, PDFs and STEP files too; put your own
   names in a git-ignored `tools/privacy_blocklist.txt` so it catches those too. A generated file that fails it is fixed
   in its generator (a PDF carries every part field; a review zip carries what its stage puts in it), then regenerated.
5. **The demo board's gates.** If your change moves the demo's placement or copper, CI says so. Say it in the pull
   request; the maintainer rebuilds the demo and re-records its approvals.
6. **Facts come with a source.** A pin, a rating or a fab limit cites the datasheet or the fab's page and the date.

AI-written contributions are welcome and normal here. You are responsible for what you submit: read it, run it, and say
in the pull request what you checked yourself.

**For the maintainer.** GitHub's merge buttons write the merging account's name and email into the new commit. The
privacy check's history scan skips the name, address and message of a merge commit, so land a pull request with
"Create a merge commit". "Squash and merge" and "Rebase and merge" write an ordinary commit, which the scan does read:
for those, fast-forward main to the reviewed head, or merge from a clone whose git identity is a noreply address.

## Safety claims

Do not describe anything here as safe, certified or compliant. Say what was checked and how (`DISCLAIMER.md`).

## Licence of contributions

By contributing you agree that your work is published under this repository's licences (`LICENSE.md`): MIT for
software, CERN-OHL-P v2 for hardware designs, CC BY 4.0 for writing and pictures.

## Conduct

Be kind and specific. `CODE_OF_CONDUCT.md` applies everywhere in this project.
