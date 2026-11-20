# demo5v rev A: known issues

What we already know is imperfect on this revision. Something not on this list is a new finding
(`boards/FINDINGS.md`).

- It holds gates A and B only (`GATES` "AB"). A board begun today also holds S, P, F and R, so this example does not
  show a scope sheet, a schematic review, a floorplan check or the final-copper gate.
- No board has been built: every value is a design value.
- The AMS1117 drops 1.7 V at up to 0.5 A as heat (0.85 W) into a small board. The power gate checks the copper, not
  the regulator's own temperature: keep the load low until it has been measured.
- No layout tidiness review has been done beyond the pipeline's own copper-style and track-tidy checks.
