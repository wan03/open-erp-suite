Weekly hours sheets and the Dominican pay for overtime, night work, work on public
holidays and work on the weekly rest, on top of the Dominican payroll
(`l10n_do_payroll`).

- A **hoja de horas** (hours sheet) holds an employee's worked intervals for a week,
  Monday 00:00 to Sunday 24:00 in the company's time zone. It is filled from the
  employee's closed attendances or typed by the payroll officer, and approved by a
  payroll officer.
- Each interval is split into working-week time, public-holiday time and weekly-rest
  time (the 36 hours after the week's last scheduled attendance), and the overtime of
  the week is found from the week's and each day's schedule. The hours over 68 in a week
  are paid at +100 %, the others at +35 %. Night hours (21:00 to 07:00) get +15 %.
- The legal readings the sources leave open are decisions the company answers, with its
  adviser, through `l10n_do_payroll`: D14 (which hours are overtime), D15 (which night
  hours get the increase), D16 (holiday pay) and D17 (weekly-rest pay).
- The regular monthly or fortnightly payslip reads the approved sheets' hours of the
  days of its period and pays them at the hourly rate of the day they were worked, one
  line per rate, as the pay items `DO_HEX35`, `DO_HEX100`, `DO_NOCT`, `DO_NOCT_HEX`,
  `DO_FERIADO` and `DO_DESCANSO`.

The module stays in Alpha until a Dominican labour lawyer and an accountant review the
decisions: each company answers them with its own adviser.

The sheet and the payslip warn when an employee's overtime hours exceed 80 in a calendar
quarter; nothing is blocked. **Nómina › Informes › Horas extraordinarias (DGT-2)**
lists, for a month, each employee with cédula, position and overtime hours per day and
tier, as a printable report and as a spreadsheet.
