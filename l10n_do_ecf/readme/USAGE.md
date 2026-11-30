- Create a customer invoice as usual. Its e-CF type is proposed from the fiscal position
  and the customer's fiscal category (31 for taxpayers, 32 for final consumers, 44, 45,
  46); credit notes are type 34 and debit notes type 33.
- *Confirm* numbers, signs and sends the e-CF. The invoice shows its e-NCF, its DGII
  state and its security code; *Print* gives the printed representation with the QR
  code.
- A scheduled action sends documents left waiting (for example while DGII was
  unreachable or the company was in offline mode), checks DGII's verdicts with a
  back-off, delivers accepted documents to electronic buyers and flags documents that
  need review.
- A rejected document whose number DGII did not consume can be reset to draft,
  corrected and posted again with the same e-NCF. Accepted documents are corrected
  with credit or debit notes.
- Unused numbers, and the e-NCF of a signed document that was never sent, are voided
  from *Dominican e-CF > e-NCF voiding (ANECF)* or the invoice's *Void e-NCF* button.
- To replace a series-B NCF issued during a declared contingency, enter the B number
  and its date in the invoice's e-CF tab and use *Issue replacing e-CF*.
- Global discounts and surcharges: a line added by the sales order's *Discount*
  button, or a line whose product has *e-CF adjustment* set to "Global discount" or
  "Global surcharge", is written in the e-CF as a discount or surcharge on the whole
  document (one entry per ITBIS rate or exempt), not as an item. A discount line has
  a negative amount and a surcharge line a positive one. Any other negative line is
  refused: use a discount product, a line discount or a credit note. A negative line
  discount is sent as a line surcharge.
