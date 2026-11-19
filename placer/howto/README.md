# How-to guide (to do)

A picture guide for new users: set up one webcam and a phone, load a board, scan a bag, load the spots, skip, undo.

Raw material is in `howto/raw/` (gitignored, not published) from the first real board on 2026-10-16:

| Folder | What |
|---|---|
| `1_setup/` | the two cameras, the focus result, the model check drawing |
| `2_bag_photos/` | phone photos of DigiKey bag labels, including two wrong variants that were rejected |
| `3_window/` | the window just after a scan (module, MSOP, 11-spot capacitor bag, diode, connector, a rejected part), the drawing view |
| `4_placed_closeups/` | camera crops of parts after placing, with pin 1 or the pads marked |
| `5_tests/` | the window rendered by the tests, the button row |

Before anything from `raw/` goes into the guide:

- **Redact the bag labels**: invoice (INV#), sales order (SO#), lot codes and the barcodes that carry them. Use a
  generated label (`test_scan.py` makes one) where the barcode itself must be readable.
- Decide whether the board in the pictures may be shown publicly; otherwise use a public example board.
- Use `--record` on the next session for a full step-by-step set.
