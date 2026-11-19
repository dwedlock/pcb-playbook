# cs_probe rev A: shopping list (5 boards + spares)

The parts this package leaves to the owner: consigned parts (sent to the fab, which fits them), hand-fit parts, and parts the fab cannot source. Nothing has been looked up online, put in a cart or ordered.

- **DigiKey first, then Mouser.** Upload `shopping_digikey.csv` to DigiKey's BOM Manager or `shopping_mouser.csv` to Mouser's BOM import: both are keyed by manufacturer part number and show live stock and price.
- **LCSC** for a part neither carries (Chinese-brand parts): `shopping_lcsc.csv`, the exact part the fab uses.
- Quantity: 5 boards' worth plus 10 %, at least 2 extra for small parts. Unit $ is the fab's price from the gate A BOM, an estimate.

Nothing to buy: the fab sources and loads every part.

