# Disclaimer: this does not replace an engineer

Read this before you build, power or sell anything made with this repository.

1. **It is not professional engineering advice.** PCB Playbook is a process, a set of scripts and a collection of
   lessons. It helps a person and an AI assistant work carefully. It does not make a design correct, safe or legal, and
   passing every gate here is not a sign-off by anyone.
2. **You are responsible for what you build.** Review the schematic and layout against the datasheets yourself, or have
   a qualified engineer do it. An AI assistant can be confidently wrong; the gates catch only the mistakes they were
   written for.
3. **Follow the rules where you live.** Many places require a licensed electrician or a registered or chartered engineer
   for some work: anything connected to mains or building wiring, vehicles, boats, medical or safety uses, and
   sometimes any electrical product that is sold. Products usually need compliance testing and marks before sale (for
   example electrical safety, EMC and radio approvals, battery transport rules). This repository does none of that for
   you, and nothing in it is certified.
4. **Get professional advice when the stakes are real.** If a failure could hurt someone, start a fire, damage property
   or break a law, talk to a qualified professional before you build, not after.
5. **Hazards to respect even on small boards:** lithium cells and chargers (fire), supplies above about 50 V DC or
   any mains voltage (shock), high currents (burns, fire), radio transmitters (licences and band limits), and anything
   that switches other equipment. The designs here are for low-voltage bench use by people who understand these risks.
6. **No warranty.** Everything here is provided as is, without warranty of any kind, and the authors accept no liability
   for damage, injury or loss from its use (`LICENSE.md` and the licence texts in `LICENSES/`).

The boards in `boards/` and the worked example carry a status. "Verified" means the functions on its bring-up
checklist worked on the boards that were built. It is not a certification and it says nothing about your build.
