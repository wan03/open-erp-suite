**Settings**

In *Accounting › Configuration › Settings*, under *Vendor Payments*, an
accounting administrator sets per company:

- *Over-billing tolerance (%)*: share of the received quantity that may be
  billed on top of it (0 by default);
- *Check service lines*: also compare services with the received quantity typed
  on the purchase order line.

**Daily work**

1. Post vendor bills as usual, from the purchase order's *Create Bill* or by
   hand with lines linked to purchase order lines.
2. A bill that charges more than was received shows a red banner and the badge
   *On hold*. Its *Receipt check* tab shows, for each checked line, the ordered,
   received, credited and billed-to-date quantities and the excess.
3. The buyer gets a *Receipt mismatch* activity to chase the vendor. When the
   goods arrive or a credit is posted, the bill becomes *Matched* by itself.
4. To pay a held bill anyway, a member of *Release receipt holds* (accounting
   administrators are) clicks *Release hold* and gives a reason. *Hold again*
   withdraws the release.

The vendor bills list can be filtered on *On receipt hold* and *Receipt hold
released*. *Recheck receipts* (in the action menu, for accounting
administrators) recomputes the check of selected bills after data was changed
outside the application.
