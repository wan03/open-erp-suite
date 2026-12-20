The module has no menu of its own. It adds a *Qty Picked* field to move lines (on the
move line form, and as an optional column of the detailed operations) and to the
operations list of a transfer, where it adds up the picked quantity of the move's lines.

- Type a quantity in *Qty Picked* on a move line: the line is marked as picked and its
  reserved *Quantity* is left alone, unless you pick more than is reserved and the
  move's demand still allows it, in which case the reservation grows to match.
- Tick *Picked* on a line that has no picked quantity: its whole reserved quantity
  counts as picked. Untick it to set the picked quantity back to zero.
- When the transfer is validated, each picked line is done with its picked quantity.

`stock_barcodes` records every scan in this field.
