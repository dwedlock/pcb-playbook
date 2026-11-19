# Security and privacy

## Reporting

Report a security or privacy problem privately: the repository's **Security** tab, "Report a vulnerability". Please do
not open a public issue for it. You should hear back within two weeks.

Things worth reporting:

- personal or machine details that slipped into the repository or its history;
- a script that writes outside the board folder, runs something it was not asked to, or sends data anywhere unexpected;
- a way for a file from the internet (a part's footprint data, a Gerber, a BOM) to make a tool here run code.

## What the tools do on the network

- The stock and part-number checks (`pipeline/engine/stock_check.py`, `value_codes.py`, `passives.py`) read public part
  data from JLCPCB, the jlcsearch mirror and LCSC. They send LCSC part numbers and identify themselves honestly in the
  User-Agent. They never sign in.
- `easyeda2kicad` (a separate project) downloads footprint data for the pin-1 checks.
- Nothing here uploads a design, places an order, creates an account or handles a password. The MCP server is read-only
  and uses no network. The placer runs locally and uploads nothing.

## Hardware safety

A design fault is not a security report, but it matters: if a rule or the worked example here could lead someone to build
something dangerous, open an issue marked "safety".
