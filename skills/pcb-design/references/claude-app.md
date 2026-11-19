# How the process maps to the Claude apps

The playbook's steps are written in plain words (`AGENTS.md`, "Words used in the docs"). This note is the how-to for the
Claude apps the first boards were made in. With another assistant, do the same step whatever way that tool allows.

| Step | In the Claude apps |
|---|---|
| Ask the owner one question with options | a decision card the owner taps; record the tapped label as the words |
| A gate approval | the owner types the line in the board's own thread; a tap is enough only for the floorplan check F |
| One board, one conversation | a thread per board, with its own branch and folder (`docs/09`) |
| An independent reviewer | one sub-agent given only the output files (schematic PDF, BOM, datasheets), never your conclusions |
| Effort level per stage | the thread's effort setting, changed only after the owner has said "follow the effort table" (`docs/09`) |
| Filling the fab's order form | the owner pastes the order brief into Claude in Chrome's side panel, uploads the files and pays; on "check" the board's thread reads the screen and verifies the BOM, the quantities and pin 1 |
| The skill | `skills/pcb-design/SKILL.md` is saved as a skill in the owner's Claude account; after a change here the owner saves the new copy |
