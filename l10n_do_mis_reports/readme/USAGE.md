**Opening a statement**

1. Go to *Accounting › Reporting › Dominican financial statements*.
2. Choose the company (only companies with the Dominican chart are offered), the
   statement and the end date. The end date proposed is the end of the last closed
   fiscal year.
3. Keep *Comparative column* on to get the same period of the previous year next to the
   current one (statement of financial position, income statement, cash flows).
4. Turn *Show account details* on to list each account under its line.
5. Click *Show*. MIS Builder's preview opens; print it to PDF or export it to Excel with
   MIS Builder's buttons.

The IR-2 annexes A-1 and B-1 cover a whole fiscal year: their end date must be the last
day of a fiscal year of the company. Every DGII box is listed, empty or not, with DGII's
box number and name, so that the working paper can be copied into the IR-2 workbook.
Section 5 of A-1 (accumulated depreciation and provisions) and boxes 1.3 and 1.4 of B-1
(returns and discounts) show negative amounts, so that DGII's totals add up as written.
Box 5 of B-1 shows the accounting cost of sales (class 5); DGII derives the box from
annex D's inventory computation, so check it against annex D before filing.

**Closing entries**

If you post a year-end closing entry that moves the income and expense balances to
33020100, post it in a general journal with *Year-end closing journal* on (journal form,
*Advanced Settings*). The income statement, the cash-flow statement and annex B-1 then
leave the closing entry out, while the balance sheet keeps it. If a company closes a
year into 33020100 and never transfers the amount to 33010100, the line "Profit (loss)
for the year" (and A-1 box 10.5) also includes that older amount; the totals stay right.

**Sending an account to another IR-2 box**

Add to the account the tag `IR-2 A-1 <box>` or `IR-2 B-1 <box>` (for example
`IR-2 B-1 8.1` for rent paid to individuals). The account then goes to that box of that
annex, whatever its code, and leaves the box its code would give. An account can carry
at most one tag per annex. The tags do not change the NIIF statements.

**Variants**

The templates are ordinary MIS Builder templates. To change one, duplicate it in *MIS
Reporting › MIS Report Templates* and edit the copy; module upgrades update the
originals.

**Checks**

The statement of financial position, the cash-flow statement and annex A-1 end with a
check line that is 0.00 when everything adds up; it turns bold red otherwise. Accounts
whose code does not start with 1 to 7 are shown on their own line ("Balances in accounts
outside the chart's classes"; in A-1, below DGII's boxes).
