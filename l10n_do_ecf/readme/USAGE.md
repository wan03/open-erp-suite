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
- Bills the company documents itself (types 41, 43 and 47) are corrected the same
  way: *Reverse* or *Debit Note* on such a bill gives a type 34 or 33 that follows the
  bill's own rules (buyer data, exempt lines on 43 and 47, withholdings on 41 and 47)
  and is never sent to the supplier. Notes created from a bill received from a
  supplier have no e-CF type and are posted as usual.
- A credit note may not credit more than what is left of the document it modifies
  (its total in the e-CF, less the credit notes already issued on it). Code 1 voids
  that whole remainder. A credit note dated more than 30 days after the document
  returns only the price: a reversal made that late drops the ITBIS taxes from its
  lines, and posting refuses lines that still carry them.
- To give a final consumer an invoice with fiscal value for a sale already invoiced
  as type 32 and accepted by DGII, reverse the consumer invoice with *Issue a
  tax-credit invoice for this sale*, choose the buyer and use *Reverse and Create
  Invoice*: the consumer invoice is voided by a credit note and the draft type 31
  references it with modification code 5.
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
- Down payments: a deposit invoice made by the sales order's invoicing wizard is an
  ordinary e-CF. The later invoice that deducts the down payments (the balance
  invoice) writes each deduction, by default, as a discount on the whole document,
  one entry per ITBIS rate or exempt, described as "Anticipo" and the e-NCF of the
  deposit invoice. The deposit and the balance then declare the order's ITBIS once.
  Before the balance invoice is posted, each deposit invoice it deducts must be
  posted, be for the same buyer and not be rejected or voided. A down payment larger
  than what is left of its ITBIS rate is refused: credit the deposit invoice instead.
  A 0.00 down-payment line is left out.
