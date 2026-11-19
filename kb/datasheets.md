# Datasheet sources (URLs only - do not commit vendor PDFs)

Status is from 2026-09-28. "worked" = a PDF was downloaded and parsed with `pdftotext`. Try candidates in order; URLs rot.

| Part | Source | Status |
|---|---|---|
| BQ25798 | `https://www.ti.com/lit/ds/symlink/bq25798.pdf?ts=1745473145694` (plain symlink 404s), mirror `https://download.mikroe.com/documents/datasheets/BQ25798_datasheet.pdf` | worked (rev June 2026) |
| BQ25792 | `https://download.mikroe.com/documents/datasheets/BQ25792_datasheet.pdf` (TI symlink 404) | worked |
| LM61495 (also LM61480/LM62460) | `https://www.ti.com/lit/ds/symlink/lm61495.pdf` | worked; land pattern is a vector page (page 62) |
| TPS16630 (TPS1663x family) | `https://www.ti.com/lit/ds/symlink/tps1663.pdf` (add `?ts=` if it 404s) | worked |
| LM74700-Q1 | `https://www.ti.com/lit/ds/symlink/lm74700-q1.pdf` | worked |
| INA226 | `https://www.ti.com/lit/ds/symlink/ina226.pdf` | worked |
| INA228 | `https://www.ti.com/lit/ds/symlink/ina228.pdf` | worked (but 0 stock at DigiKey that day) |
| TPS62A02 | `https://www.ti.com/lit/ds/symlink/tps62a02.pdf` | worked |
| TPS2121 | `https://www.ti.com/lit/ds/symlink/tps2121.pdf` | worked (rejected: 4.5 A limit) |
| SN74AHCT1G125 | `https://www.ti.com/lit/ds/symlink/sn74ahct1g125.pdf` | worked |
| AS3935 | `https://www.sciosense.com/wp-content/uploads/documents/AS3935-Data-Sheet.pdf` (also `.../2023/12/AS3935-Data-Sheet.pdf`) | worked; figure 21 (application circuit) is on PDF page 17 |
| MA5532-AE antenna coil | `https://www.coilcraft.com/getmedia/df53f62b-d229-48dc-aca7-27a25052f1de/ma5532.pdf` (mirrors: mouser `datasheet/2/597/MA5532-1074841.pdf`) | worked; land pattern 1.3 x 3.2 mm pads, 8.0 mm gap |
| SK6812-EC20 | `https://www.normandled.com/upload/202003/SK6812-EC20%20LED%20Datasheet.pdf` | worked (Normand, NOT the Xinglight part) |
| BL5340PA | `https://connectivity-staging.s3.us-east-2.amazonaws.com/2025-06/EZ-DS-BL5340PA_v2_1.pdf` | worked (v2.1); DXF/Altium footprint needs an Ezurio login |
| ME25LS03 | `https://store.minewsemi.com/wp-content/uploads/2025/12/ME25LS03_nRF54L15SX1262LLCC68_Datasheet_K_EN.pdf` | worked |
| SAM-M10Q | `https://content.u-blox.com/sites/default/files/documents/SAM-M10Q_DataSheet_UBX-22013293.pdf` | worked (used on NAV54) |
| Raspberry Pi HAT+ specification | `https://datasheets.raspberrypi.com/hat/hat-plus-specification.pdf` | worked |
| Raspberry Pi 5 mechanical drawing | `https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-mechanical-drawing.pdf` | worked |
| Bourns SRP7028A | `https://www.bourns.com/docs/Product-Datasheets/SRP7028A.pdf` | worked |
| Vishay IHLP-2525CZ-01 | `https://www.vishay.com/docs/34291/ihlp2525cz01.pdf` and other candidates | FAILED (all candidates); values from Vishay's product page/aggregator |
| LTC4359 | `https://www.analog.com/media/en/technical-documentation/data-sheets/ltc4359.pdf` | FAILED (connection reset / 403 / browser save dialog) - do not retry |
| CAT24C32 | `https://www.onsemi.com/pdf/datasheet/cat24c32-d.pdf`, mouser `datasheet/2/308/CAT24C32-D-1811329.pdf` | FAILED (403) - standard 24Cxx pinout used |
| TPS16632 | (same TI family sheet as TPS16630) | worked; rejected because of the fixed 39 V clamp |

Fetch recipe: browser-like User-Agent, follow redirects, check the first bytes are `%PDF`, then `pdftotext -layout`. If a download opens a browser
save dialog or returns HTML, stop and ask the human.
