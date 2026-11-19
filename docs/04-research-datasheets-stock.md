# Researching parts: datasheets, ratings, stock

## Datasheets

- Prefer the manufacturer's PDF. TI: `https://www.ti.com/lit/ds/symlink/<part>.pdf` (some parts 404: add the `?ts=<millis>` query from the
  product page, or use a mirror such as `download.mikroe.com/documents/datasheets/`). Do not retry a URL that opened a browser save dialog.
- Some vendors sit behind a login or a bot wall (Ezurio DXF, onsemi, Analog Devices, DigiKey/Mouser pages). Do not create accounts. Fetch what
  you can, list the rest as "human to download".
- `pdftotext -layout file.pdf file.txt`, then `grep -n` for the pin table ("Pin Functions", "Table 5-1"), absolute maximums, application circuit,
  register map, ordering table, package drawings. Render figure pages with `pdftoppm -r 130 -f N -l N -png` and read the image
  (component values and pin diagrams often exist only as pictures).
- Keep the PDF and its text extract next to the design (`ref/`) so every claim can be re-checked. Do not commit vendor PDFs to a public repo.

## What to extract for every part (fill the `kb/parts/<id>.json` fields)

Orderable suffix and package (pin numbering can differ by package), pin table, absolute maximums, recommended operating range, the
"typical application" values, any pin that must not float, the I2C/SPI address and ID registers (a read-back test for bring-up), exposed pad
connection, thermal limits, and gotchas from errata/notes.

## Packages: every joint must be visible or reachable (the owner, 2026-10-26)

The owner builds and debugs boards at home with an iron and hot air, so pick packages whose joints he can see and touch up.

- **Never:** BGA, WLCSP/CSP/DSBGA, and TI HotRod (VQFN-HR, WQFN-HR, VSON-HR: flip-chip on a lead frame, no thermal pad,
  long pad fingers under the body). The datasheet gives HotRod away with "-HR" in the package name, or "HotRod" or
  "flip chip on lead" in the text. The owner's colleagues' view: you'd only use one if you were desperate for parts.
- **Fine:** leaded packages (SOT, SC-70, SOIC, MSOP, SSOP, TSSOP, HTSSOP, QFP) and QFN/DFN/SON with every pin at the package
  edge plus a thermal pad. Prefer wettable flanks.
- **Only when nothing else exists, and named at gate A:** modules with pads under the body (ESP32 MINI modules, SAM-M10Q,
  BL5340PA, the XIAO's bottom pads) and LGA sensors and MEMS microphones (no leaded versions exist). Prefer modules with
  castellated or edge pads (ESP32 WROOM, u-blox MAX-M10S) when the board has room.
- **Known swaps** (audit of every board, 2026-10-26; JLC stock that day): BQ25628/BQ25628E charger -> BQ25601RTWR
  (WQFN-24 4 x 4 mm with thermal pad, input only to 13.5 V; C468236), or BQ25619RTWR on battery boards (same RTW land,
  9.5 uA from the cell against the BQ25601's 58 uA, 14.2 V default input OVP, 1.5 A charge; C2864534; cs_cam's pick),
  or BQ24195LRGER for inputs up to 17 V (VQFN-24 4 x 4 mm,
  2.5 A, NVDC, I2C; C417486; cs_core's pick); TPS259470A eFuse -> TPS25942A (WQFN-20 3 x 4 mm, reverse blocking; only
  68 at JLC) on inputs up to 18 V only: its absolute maximum is 20 V (the TPS259470A's is 28 V), so it can't sit on a
  20 V USB PD input, and any input TVS has to clamp below 20 V; TPS63802 buck-boost -> TPS63020DSJR (VSON-14 3 x 4 mm, higher quiescent current;
  C15483); LM61495 buck -> LM73606RNPR (WQFN-30 4 x 6 mm, wettable flanks; C544826). TPS55288/TPS55289 and BQ25798
  come only in HotRod packages: replacing them is a redesign.

## Stock

- Distributor product pages are hard to fetch. Aggregator search pages work through a normal web fetch: `https://www.findchips.com/search/<MPN>`.
  Parse the raw HTML rows (`data-instock`, distributor name, MOQ) rather than trusting a summary. Python's `urllib` failed on 2026-09-28 because that
  site's TLS certificate had expired: do not disable certificate checks; use the harness web-fetch tool or tell the human.
- Record "stock N at distributor D on DATE" next to the MPN. DigiKey and Mouser differ; the human may check one for you.
- Passives from a maker's reference design (e.g. Coilcraft antenna coils) may not appear on aggregators at all: flag as "verify by hand".
- Prefer parts with >1000 in stock and a second source in the same footprint (e.g. BQ25792 for BQ25798).

## Rating arithmetic to always do

For each rail and each protection element: worst-case voltage (surge, hot-plug, load dump, TVS clamp voltage) versus every downstream
absolute maximum; worst-case current versus device rating with thermal derating; startup and reverse-current behaviour (ORing, USB
back-feed). Write the numbers in the design README.

## Human-in-the-loop items to surface (not decide silently)

Anything that spends money, uses an account, changes wiring safety, or picks between products with different trade-offs (antenna variant, battery
chemistry, connector family). Ask once, with a recommendation.
