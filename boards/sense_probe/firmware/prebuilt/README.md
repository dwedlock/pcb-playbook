# Built images (bench mode 0.4.17, 2026-12-20)

Built from this folder's sources at the commit that added them, so a bench PC can `git pull` and flash without a toolchain.

| File | Chip | How |
|---|---|---|
| `cs_probe_s3_merged.bin` | ESP32-S3 | whole flash image, write at address `0x0` (own USB-C J1, hold BOOT while plugging in or use the browser flasher) |
| `cs_probe_s3_app_only.bin` | ESP32-S3 | the program alone, write at address `0x10000`: use this for updates, it keeps the saved Wi-Fi settings (the whole image at `0x0` erases them) |
| `cs_probe_rp.uf2` | RP2350 (revA-7) | console key `b` (hold BOOTSEL SW3 through the countdown), then copy onto the RP2350 drive on USB-C OUT (J4) |

Pages: `../gui/cs_probe_gui.html` (tests and the Wi-Fi card, over USB) and `../gui/bench_page.html` (the page the probe
serves; opened as a file it shows made-up readings).

Rebuild after any source change (`pio run` in `s3/`, cmake in `rp2350/`) and replace these: never edit them.
