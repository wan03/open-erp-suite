1. As payroll manager, open **Nómina › Configuración › Ajustes de nómina dominicana**,
   set the company size, the SRL rate, the date they apply from and the payroll journal,
   and save. The page lists what is still empty.
2. Open **Decisiones legales** and answer the decisions your payslips need, with the
   date the answer applies from and the adviser who gave it.
3. Check **Cifras legales**: add a new version of a figure when the authority publishes
   it, with its start date, state and source.
4. On each employee, fill in the cédula and NSS, and in the tab **Nómina dominicana**
   the additional dependants, the ISR withholding agent and any ISR credit notified by
   the DGII. A cédula must have 11 digits; one whose check digit does not match only
   gives a warning on the payslip, because some real cédulas fail it: compare the number
   with the employee's identity document.
5. Give the employee's version a monthly pay schedule and the structure "Nómina mensual
   RD", then create and compute the month's payslip. A payslip that lacks a figure or a
   decision stops and names every missing item; warnings and notes are in its tab
   **Comprobaciones**.
6. For pay twice a month, give the version the pay schedule "Bimensual" (twice a month)
   and the structure "Nómina quincenal RD", and answer decision D10. Compute and confirm
   the first fortnight (1st to 15th) before computing the second (16th to the end of the
   month): the second settles the month.
7. A confirmed payslip cannot be changed. To correct it, a payroll manager uses
   **Reversar** with a reason, then **Crear nómina corregida** on the reversed payslip.
8. The setup page gives the company's salary rules the accounts of the Dominican chart.
   Check the account of salary advances, flagged there, and choose between one entry per
   payslip and one per pay run. Give each department its analytic account in its form.
9. A payroll officer creates a pay run, generates its payslips, and confirms them with
   **Confirmar nóminas**: those without errors are confirmed and posted, the others are
   listed. A run with more payslips to confirm than one request can take (40 by
   default; system parameter `l10n_do_payroll.run_confirm_limit`) is confirmed in the
   background, 25 payslips at a time (`l10n_do_payroll.run_confirm_batch`): the run
   shows how many are done, and at the end names those it could not confirm and why.
   If the job stops halfway, it goes on from where it stopped; no payslip is confirmed
   twice.
10. Print the pay stub from the payslip's print menu (**Volante de pago**) or send it
    with **Enviar volante**.
11. When the company starts using this payroll during a year, a payroll manager enters
    in **Nómina › Configuración › Historial de salario ordinario** the ordinary salary
    of each earlier month, with its source. A month with a confirmed payslip uses the
    payslip; a month of service with neither stops the computations that need it
    (Christmas salary, average daily wage) and names the month.
12. To pay something between two regular payslips (a commission, or the vacation pay
    with the salary of the coming days), create a payslip with the structure "Nómina
    complementaria RD" and give it its **Fecha de pago**. It shares the TSS and ISR of
    the month of that date with the month's other payslips: each one withholds what
    the month owes so far less what the confirmed ones withheld, so that the month adds
    up to a single payslip. When it pays the salary of days of a coming regular period,
    give those days in **Salario adelantado desde** and **hasta**; that period's payslip
    then deducts it.
