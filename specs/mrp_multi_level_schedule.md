---
module: mrp_multi_level_schedule
status: draft
spec_session: 790c1605-a3fd-437d-8bab-4d90ce82a3d9
date: 2026-11-30
---

# Demand schedule: a period-by-product forecast grid on OCA multi-level MRP (mrp_multi_level_schedule)

## Purpose

A manufacturer that plans ahead, for seasonal products or for components with long lead
times, wants one screen with a row block per product and a column per week, month or
quarter. On it the planner types the expected demand for each period, sees what is
already confirmed (sales, transfers, component needs of manufacturing orders), what is
already coming in, what the planning run proposes to buy or make, and the stock that
results at the end of each period. From the same screen the planner launches the
purchase and manufacturing orders the plan calls for.

OCA's `mrp_multi_level` already does the planning (netting, lot sizing, bill of
materials explosion, planned orders) and `mrp_multi_level_estimate` already feeds it
demand estimates (`stock.demand.estimate`). What is missing is the planner's screen.
This module adds that screen and nothing that duplicates the OCA engine. It is backlog
item P12 of `specs/oca-replacements.md` §6 (feature I4).

Users:

- **Planner**: a Manufacturing administrator (`mrp.group_mrp_manager`). Chooses the
  products on the schedule, types forecasts, sets row parameters.
- **Production or purchasing user** (`mrp.group_mrp_user`): reads the schedule and
  launches the orders it proposes.
- **MRP runner**: a user in `mrp_multi_level.group_mrp_multi_level_run` (OCA group "Run
  MRP Manually"). Recomputes the plan.

### Terms used in this spec

- **Area**: an `mrp.area` of `mrp_multi_level` (a warehouse and a stock location). One
  schedule is shown per area.
- **Row**: a `product.mrp.area` record (one product in one area) that is on the
  schedule. A row is a block of several lines on screen (R14).
- **Period**: a date interval `[start, end]`, both days included, as defined in R2.
- **Horizon**: the consecutive periods the schedule shows, period 1 first.
- **Today**: the date returned by the area's `_datetime_to_date_tz()` (mrp_multi_level:
  today in the time zone of the warehouse's working calendar, or the user's time zone if
  the warehouse has none).
- **Run**: one execution of `mrp.multi.level.run_mrp_multi_level()` (from the OCA menu,
  the OCA daily scheduled action, or the Recompute button of R18). A run deletes and
  rebuilds the area's `mrp.move`, non-fixed `mrp.planned.order` and `mrp.inventory`
  records.
- **Estimate**: a `stock.demand.estimate` record of OCA `stock_demand_estimate`.
- **Entered forecast**: the forecast quantity of a row and period, computed from the
  estimates (R9). This is what the planner types.
- **Counted forecast**: the forecast demand the last run actually used for that row and
  period: the `mrp.move` records with `mrp_origin = "fc"`. It differs from the entered
  forecast for period 1 (a run counts only the days from today on), when the estimates
  changed after the run, and through `mrp_multi_level_estimate`'s per-day rounding.
- **Quantity precision**: the decimal precision "Product Unit" (2 digits in Community
  19.0). "Rounded" means
  `float_round(..., precision_digits=<that precision>, rounding_method="HALF-UP")`, and
  two quantities are "equal" when `float_compare` with that precision returns 0.
- "(our design)" marks a choice no source prescribes.

## 0. Survey and decision (read on 2026-11-30)

### 0.1 What OCA provides on 19.0

| Module                         | Repository                | 19.0 state          | Licence | What it does                                                                                                                                                                                                                                                                             |
| ------------------------------ | ------------------------- | ------------------- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `mrp_multi_level`              | manufacture               | released 19.0.1.0.5 | LGPL-3  | MRP areas, per product-and-area parameters (safety stock, min/max/multiple order quantity, grouping days), a run that writes demand and supply lines (`mrp.move`), planned orders, and a time-phased projection (`mrp.inventory`); a wizard that turns planned orders into procurements. |
| `mrp_multi_level_estimate`     | manufacture               | released 19.0.1.0.0 | LGPL-3  | Turns estimates into forecast demand lines during a run; a per-area strategy for how estimates and other demand coexist; "group days of estimates" per product and area. Auto-installs with the two modules it depends on.                                                               |
| `stock_demand_estimate`        | stock-logistics-warehouse | released 19.0.1.1.1 | LGPL-3  | The estimate record: product, location, dates, quantity, daily quantity, and a helper that prorates an estimate over any date interval.                                                                                                                                                  |
| `mrp_warehouse_calendar`       | manufacture               | released 19.0.1.0.0 | LGPL-3  | Dependency of `mrp_multi_level` (working calendar per warehouse).                                                                                                                                                                                                                        |
| `stock_demand_estimate_matrix` | stock-logistics-warehouse | released 19.0.1.0.1 | AGPL-3  | A one-shot wizard: pick a location, products and a type of date range, edit a product-by-date-range matrix of estimates, save. Depends on `date_range` (LGPL-3) and `web_widget_x2many_2d_matrix` (AGPL-3).                                                                              |

Correction to the survey: `specs/oca-replacements.md` row I4 says there is no editable
period-by-product grid. `stock_demand_estimate_matrix` is one, for entering estimates.
It does not show confirmed demand, supply, planned orders or projected stock, does not
stay open as a planning screen, and does not launch orders (Q3).

### 0.2 What is missing (filled by this spec)

1. A persistent planning screen per area that shows, per product and period, the
   forecast next to what the MRP run made of it.
2. Typing a forecast into a cell, stored as an estimate that `mrp_multi_level_estimate`
   already consumes.
3. Filling forecasts from past deliveries.
4. Telling the planner that the plan is stale, and recomputing it for one area.
5. Launching the planned orders of a cell, or all orders due now, through the existing
   OCA procurement wizard.

### 0.3 Decision

Build one new module, `mrp_multi_level_schedule`, LGPL-3, depending on
`mrp_multi_level_estimate` (which brings `mrp_multi_level` and `stock_demand_estimate`).
The grid is our own client action (OWL). It does **not** depend on
`web_widget_x2many_2d_matrix` or `stock_demand_estimate_matrix`, which are AGPL-3 and
would make the module AGPL-3 (`standards/licences.md`); see Q2. It coexists with
`stock_demand_estimate_matrix`: estimates made there show in the grid (R9, R10).

### 0.4 Behaviour of the OCA engine this spec relies on (not re-specified)

Read in `OCA/manufacture` 19.0 at `d59454fa89c2b8e78422092123e21490eff248a3` and
`OCA/stock-logistics-warehouse` 19.0 at `c2fc6261228e444730ab08fcfdcf5ff285f601f5`.

1. A run creates, for each applicable product-and-area (storable products), demand lines
   (`mrp_type = "d"`, negative `mrp_qty`) and supply lines (`mrp_type = "s"`, positive
   `mrp_qty`), each with a date `mrp_date` and an origin `mrp_origin`: `fc` (estimate),
   `mv` (a stock move not linked to a purchase or a manufacturing order), `po`
   (purchase: confirmed lines through their moves, and lines of RFQs in draft, sent or
   to-approve state), `mo` (moves of a manufacturing order: finished product as supply,
   components as demand), `mrp` (component demand from exploding the bill of materials
   of a planned order). Dates in the past are moved to today.
2. Netting walks the lines in date order and creates planned orders
   (`mrp.planned.order`: `due_date`, `order_release_date`, `mrp_qty`, `qty_released`,
   `fixed`) to keep stock at or above the safety stock (`mrp_minimum_stock`), using the
   min/max/multiple order quantities. Planned orders of manufactured products are
   exploded into `mrp` demand for their components (lower levels run after).
3. A run deletes the area's `mrp.move`, `mrp.inventory` and **non-fixed** planned orders
   first. Planned orders made by a run are non-fixed. Fixed planned orders (made by
   hand) survive but are **not** counted as supply by the netting.
4. `mrp_multi_level_estimate` turns each estimate whose `date_to` is today or later and
   whose location is the area location or below it into forecast demand lines, starting
   at the later of the estimate start and today, one line per "group days of estimates"
   (default 1, so one line per day), each `daily_qty × days`, rounded HALF-UP to the
   unit's rounding. Its per-area strategy (`estimate_demand_and_other_sources_strat`)
   can drop other outgoing demand: `all` (default, keep everything),
   `ignore_others_if_estimates`, `ignore_overlapping`, `ignore_estimates`.
5. The procurement wizard `mrp.inventory.procure`, opened with
   `active_model = "mrp.planned.order"`, lists the selected planned orders that are not
   kits and not fully released, and on Execute runs procurements (RFQ or manufacturing
   order by the product's routes) and adds the quantities to `qty_released`.
6. `stock.demand.estimate`: `date_from`/`date_to` come from `manual_date_from` and
   `manual_date_to` (or a date range of `stock_demand_estimate_matrix`); `product_qty`
   is the quantity in the product's unit; `daily_qty = product_qty / duration`;
   `get_quantity_by_date_range(start, end)` returns `daily_qty × days of overlap`.
   Inventory users read estimates, Inventory administrators create, change and delete
   them; a multi-company rule applies.

## 1. Module facts

| Item                 | Value                                                                       |
| -------------------- | --------------------------------------------------------------------------- |
| Technical name       | `mrp_multi_level_schedule` (no clash on PyPI or in OCA/manufacture 19.0)    |
| Version              | `19.0.1.0.0`                                                                |
| Licence              | LGPL-3 (every dependency is LGPL-3 or Community, see 0.1)                   |
| Depends              | `mrp_multi_level_estimate`                                                  |
| `development_status` | `Alpha`                                                                     |
| Distribution         | Optional manufacturing add-on, not in the `inventory` profile (survey R10). |
| Upstream             | Written to OCA conventions so it can be offered to OCA/manufacture.         |

## Behaviour

### A. Periods

- **R1.** Each area gets two settings (our design): the period kind, one of `week`,
  `month`, `quarter` (default `month`), and the number of periods, an integer from 1 to
  104 (default 12). A value outside 1–104 is refused with a validation error.
- **R2.** Period 1 is the period that contains today. Weeks run Monday to Sunday; months
  are calendar months; quarters start on 1 January, 1 April, 1 July and 1 October. Each
  following period starts the day after the previous one ends. Labels (our design):
  weeks `W<ISO week> <ISO year>` (for example `W10 2027`), months the abbreviated month
  name in the user's language and the year (`Mar 2027` in English), quarters
  `Q<n> <year>`. Each column also exposes its start and end dates (tooltip).
- **R3.** Changing the period kind or count changes no stored data; the grid only groups
  the same data differently.

### B. Rows

- **R4.** Each `product.mrp.area` gets a flag "on schedule" (default off) and a sequence
  (default 10). The rows of an area are its active `product.mrp.area` records with the
  flag on, ordered by sequence, then product internal reference, product name, id.
- **R5.** **Add products.** A dialog takes an area, one or more products, and an option
  "with components" (default off). For each product it finds or creates the
  `product.mrp.area` of that product and area and turns its flag on. With the option, it
  also does this for every component, at every level: the components of the bill of
  materials that `mrp.bom._bom_find` returns for the product (for the area's company),
  then their own, recursively, each product once. A component whose bill is a kit gets a
  `product.mrp.area` in the area (without the flag), because the run stops exploding a
  bill at any component that has none (`_exclude_from_mrp`); its components are added as
  rows. Components that are not storable are skipped. A product the user picked that R6
  refuses is skipped and named in the result. The dialog reports how many rows it put on
  the schedule (records whose flag it turned on).
- **R6.** A product cannot be put on the schedule if it is not storable
  (`type = "consu"` and `is_storable`) or if its supply method in that area is `phantom`
  (kit). Turning the flag on for such a record raises a validation error naming the
  product.
- **R7.** **Remove.** Removing a row turns its flag off. It deletes nothing: the
  `product.mrp.area`, its estimates and its planned orders stay.
- **R8.** **Row settings.** A dialog edits the existing `mrp_multi_level` parameters of
  the row's `product.mrp.area`: safety stock, minimum, maximum and multiple order
  quantity, grouping days (`mrp_nbr_days`), group days of estimates, sequence. It shows
  read-only the supply method, main supplier and lead time. The module adds no planning
  parameter of its own (our design: one source of truth, the OCA record).

### C. Forecast cells

- **R9.** The entered forecast of a row and period is the sum, over the active estimates
  of the row's product whose location is the area location or below it, whose company is
  the area's company, and whose dates overlap the period, of
  `estimate.get_quantity_by_date_range(period start, period end)`, rounded. It is in the
  product's unit.
- **R10.** A forecast cell is **mixed** unless the overlapping estimates of R9 are
  either none, or exactly one whose `date_from` is the period start, `date_to` is the
  period end, location is the area location itself, and unit is the product's unit or
  empty. A mixed cell is read-only and shows the R9 value, with a tooltip saying that
  estimates not matching the period exist and a link to the list of those estimates (our
  design). A cell is **editable** when it is not mixed and the user may edit forecasts
  (R25).
- **R11.** **Typing a forecast.** Saving value `v` in an editable cell:

  1. `v` must be a number ≥ 0, else a user error and nothing changes; `v` is rounded;
  2. no estimate and `v > 0`: create an estimate with the product, the area location,
     the area's company, `manual_date_from` = period start, `manual_date_to` = period
     end, the product's unit, quantity `v`;
  3. no estimate and `v = 0`: nothing;
  4. the matching estimate and `v > 0`: set its quantity to `v`;
  5. the matching estimate and `v = 0`: delete it;
  6. after 2, 4 or 5, the area is marked as needing a run (R17).

  The server checks R10 again; saving into a mixed cell raises a user error.

- **R12.** **Set forecast in bulk.** An action on selected rows (all rows when none is
  selected) opens a dialog: first and last period of the horizon to fill (default the
  whole horizon), a basis (`fixed`, `same period last year`, `average of last 30 days`,
  `average of last 90 days`, `average of last 365 days`), a quantity (for `fixed`) and a
  percentage (default 100). Applying computes, for each row and each period in the
  range, `round(basis quantity × percentage / 100)`, negative results set to 0, and
  saves it as in R11. Mixed cells are skipped. The result message gives the number of
  cells written and the number skipped.
- **R13.** **History bases.** "Net deliveries" of a product over a date interval is: the
  sum of `product_qty` of `done` stock moves of the product whose source location is
  under the area warehouse's view location and whose destination location has usage
  `customer`, minus the same sum for `done` moves from a `customer` location to a
  location under the warehouse's view location (returns). A move belongs to the interval
  when its `date`, converted to the area's time zone, falls in it.
  - `same period last year`: net deliveries over `[start − 1 year, end − 1 year]`
    (calendar shift with `relativedelta(years=1)`; 29 February becomes 28 February).
  - `average of last N days`: net deliveries over `[today − N days, today − 1 day]`,
    divided by N, times the number of days of the period.

### D. Figures from the last run

- **R14.** For each row and period the grid shows these lines (labels are ours; the sign
  shows how a line acts on stock). Each `mrp.move` and planned order counts in the
  period that contains its date (`mrp_date`, `due_date`); a date before period 1 counts
  in period 1; a date after the last period is not shown.

  1. **Opening stock** `O(p)`: for period 1, the row's stored opening quantity (R16);
     for later periods, `X(p−1)`.
  2. **− Forecast**: the entered forecast `F(p)` (R9), editable per R10–R11. When the
     counted forecast `Fc(p)` (minus the sum of `mrp_qty` of the row's demand lines with
     origin `fc`) is not equal to `F(p)`, the cell also shows `Fc(p)` as a secondary
     figure, labelled as the quantity the run counted.
  3. **− Confirmed demand** `D(p)`: minus the sum of `mrp_qty` of demand lines whose
     origin is not `fc`, `mo` or `mrp`.
  4. **− Component demand** `K(p)`: minus the sum of `mrp_qty` of demand lines with
     origin `mo` or `mrp`. This line is shown only if the product is a component of a
     bill of materials (`llc > 0` after the run) or `K(p) ≠ 0` for some period.
  5. **+ Incoming** `I(p)`: the sum of `mrp_qty` of supply lines.
  6. **+ Planned orders** `P(p)`: the sum of `mrp_qty − qty_released` of the row's
     planned orders, fixed or not, due in the period.
  7. **= Closing stock** `X(p) = O(p) − Fc(p) − D(p) − K(p) + I(p) + P(p)`.

  Every figure is rounded. Forecast, demand, incoming and planned order lines also have
  a **Total** column over the horizon (our design).

- **R15.** **Highlights.**

  1. A closing stock cell is flagged **below safety** when `X(p)` is less than the row's
     safety stock (`mrp_minimum_stock`).
  2. A planned orders cell is **to release** when at least one of its planned orders has
     `mrp_qty − qty_released > 0` and `order_release_date` on or before today;
     **planned** when it has such orders but all release later; otherwise **none**.
  3. A forecast cell is flagged **exceeded** when `D(p)` is greater than `F(p)`.

  Each flag is part of the data of R27 and is shown with a colour and a text or icon
  (not by colour alone).

- **R16.** **Opening snapshot.** At the end of every run, for each `product.mrp.area` of
  the areas the run covered, the module stores the opening quantity the run used
  (`qty_available` in the area's locations at that moment; 0 for kits) and the time of
  the run; it also stores the time on the area. A row with no snapshot, or whose
  snapshot is older than the area's last run, is shown as **not computed**: its forecast
  line works, its other lines hold `None` for each period (shown empty), and R15 flags
  are off. Stock moves done after the run do not change the grid until the next run (our
  design: the grid shows one consistent plan).

### E. Staleness and recompute

- **R17.** Each area has a flag "needs a run" (true for a new area). It is set when:

  1. a forecast is saved through R11 or R12;
  2. an estimate is created, deleted, or has its quantity, unit, dates, location,
     product or active flag changed, and its location (old or new) is the area location
     or below it, whatever the screen;
  3. a row is added (R5) or its settings saved (R8);
  4. planned orders of the area are released through the procurement wizard (R22).

  It is cleared at the end of a run that covers the area: a run with that area in
  `mrp_area_ids`, or a run with `mrp_area_ids` empty (all areas, as the OCA scheduled
  action does).

- **R18.** **Recompute.** Users in `mrp_multi_level.group_mrp_multi_level_run` see a
  Recompute button. It runs `mrp.multi.level` with `mrp_area_ids` set to the shown area
  only, then reloads the grid. Other users do not see it, and the server refuses the
  call with an access error.
- **R19.** When the area needs a run, or has never run, the grid shows a notice above
  the table with the time of the last run (in the user's time zone) or "never", saying
  the figures may not reflect the latest forecast.

### F. Ordering

- **R20.** **Order a cell.** A planned orders cell in state to release or planned has an
  Order action. It opens the OCA procurement wizard (`mrp.inventory.procure`) with
  `active_model = "mrp.planned.order"` and `active_ids` = the row's planned orders due
  in the period with `mrp_qty − qty_released > 0`.
- **R21.** **Order what is due.** A toolbar action for the selected rows (all rows when
  none is selected) opens the same wizard with the planned orders of those rows that
  have `mrp_qty − qty_released > 0` and `order_release_date` on or before today. If
  there are none, it shows a notification and opens nothing.
- **R22.** When the wizard's Execute succeeds for planned orders of an area, that area
  is marked as needing a run. What the wizard creates and how it updates `qty_released`
  is `mrp_multi_level`'s behaviour, unchanged.

### G. Screen, access, companies

- **R23.** A menu item **Demand schedule** under Manufacturing > Planning (the menu of
  `mrp_multi_level`), for `mrp.group_mrp_user`, opens the grid client action.
- **R24.** The grid has: an area selector (the areas of the user's allowed companies;
  default: the first area of the current company by name, then id; the choice is kept in
  the action's URL state); a search on product name or internal reference; filters "to
  release", "below safety", "forecast exceeded" (a row matches when any period of the
  horizon has the flag); a period kind and count control writing R1's settings (planner
  only); per-row actions: settings (R8), remove (R7), open the row's planned orders,
  open the OCA projection (`mrp.inventory`) of the row; toolbar actions: add products
  (R5), set forecast (R12), order what is due (R21), recompute (R18). The row header
  shows the product's display name, unit, safety stock and supply method, and marks rows
  excluded from MRP (`mrp_exclude`). In a forecast cell, Enter or leaving the cell
  saves, Escape cancels, Tab moves to the next cell of the line. The area strategy of
  `mrp_multi_level_estimate` is shown read-only in the header, because it decides
  whether forecast and confirmed demand are both counted.
- **R25.** **Access.**
  - Read the grid: `mrp.group_mrp_user`.
  - Save forecasts (R11, R12), add or remove rows, save row settings, change period
    settings: `mrp.group_mrp_manager`. The module grants this group create, read, write
    and delete on `stock.demand.estimate` (Inventory administrators already have them).
    For other users every forecast cell is read-only, and the module's own server
    methods for these actions (R27 and the dialogs) refuse with an access error. The ORM
    rights `mrp_multi_level` gives on `product.mrp.area` are not changed.
  - Recompute: R18. Order: `mrp.group_mrp_user` (existing access to the wizard).
- **R26.** **Companies.** The OCA company rules on areas, product-and-area records, MRP
  lines, planned orders and estimates apply. Estimates created by R11 carry the area's
  company. An area of a company the user may not access cannot be opened.
- **R27.** **Data method.** All grid data comes from one server method on `mrp.area`,
  `schedule_get_data(search=None, filters=None)`, so that tests can check it without a
  browser. It returns a dict with:

  - `area`: id, name, period kind and count, needs-run flag, last run time, strategy,
    whether the user may edit, recompute;
  - `periods`: list of `{index, start, end, label}`;
  - `rows`: list, in R4 order, of
    `{product_mrp_area_id, product_id, name, uom, safety_stock, supply_method, excluded, computed, show_component_line, lines, totals, cells}`,
    where `lines` maps `opening`, `forecast`, `forecast_counted`, `confirmed`,
    `component`, `incoming`, `planned`, `closing` to a list with one number per period,
    `totals` maps the summed lines to a number, and `cells` gives per period
    `forecast_editable`, `forecast_mixed`, `exceeded`, `below_safety`, `planned_state`
    (`to_release`, `planned`, `none`).

  The other server entry points, also used by tests:

  - `product.mrp.area.schedule_set_forecast(period_start, quantity)` (R11), where
    `period_start` must be the start of a horizon period of the area, otherwise a user
    error;
  - `product.mrp.area.schedule_action_order(period_start)` (R20) returns the wizard
    action;
  - `mrp.area.schedule_action_order_due(product_mrp_area_ids=None)` (R21) returns the
    wizard action or a notification action (`display_notification`);
  - `mrp.area.schedule_recompute()` (R18).

- **R28.** **Load cost.** The number of SQL queries made by `schedule_get_data` does not
  grow with the number of rows: for an area with 20 rows it is at most 2 more than for
  the same area with 2 rows, with the same horizon.
- **R29.** **Documentation.** `readme/USAGE.md` explains, in our own words, how to add
  products, type forecasts, recompute and order, and why the area strategy matters (with
  `all`, a forecast and the sales it anticipates are both counted).

## Data

All additions extend `mrp_multi_level` and `stock_demand_estimate` models; no new
persistent model (our design).

| Model                   | Addition                                         | Notes                                        |
| ----------------------- | ------------------------------------------------ | -------------------------------------------- |
| `mrp.area`              | `schedule_period` (selection week/month/quarter) | R1, default `month`.                         |
| `mrp.area`              | `schedule_period_count` (integer)                | R1, default 12, 1–104.                       |
| `mrp.area`              | `schedule_needs_run` (boolean)                   | R17, default true.                           |
| `mrp.area`              | `schedule_run_at` (datetime)                     | R16, time of the last run covering the area. |
| `product.mrp.area`      | `schedule_active` (boolean, "on schedule")       | R4–R7.                                       |
| `product.mrp.area`      | `schedule_sequence` (integer)                    | R4, default 10.                              |
| `product.mrp.area`      | `schedule_opening_qty` (float, product unit)     | R16.                                         |
| `product.mrp.area`      | `schedule_snapshot_at` (datetime)                | R16.                                         |
| `stock.demand.estimate` | no new field; create/write/unlink hooks          | R17.2.                                       |
| transient models        | add-products dialog; set-forecast dialog         | R5, R12.                                     |
| `ir.model.access`       | `mrp.group_mrp_manager` full access on estimates | R25.                                         |

The field names above are our own and may be changed by the implementer if OCA
conventions call for it; the R27 method names are fixed because the tests use them.

Hooks: extend `mrp.multi.level` (for example `_mrp_final_process` or
`run_mrp_multi_level`) for R16 and R17's clearing; extend
`mrp.inventory.procure.make_procurement` for R22.

## Acceptance tests

All tests freeze time at **2027-03-10 12:00 UTC** (a Wednesday) unless stated, as
`mrp_multi_level`'s own tests do, and use the user time zone UTC with no warehouse
calendar unless stated. All data is fictional.

### Fixture F

- Company: the test company; warehouse `WH` (Community default) with one-step deliveries
  and receipts; area `A` = the `mrp_multi_level` data area on `WH/Stock`, period
  `month`, count 3. Periods: P1 = 2027-03-01..2027-03-31, P2 = 2027-04-01..2027-04-30,
  P3 = 2027-05-01..2027-05-31. Area strategy `all`.
- A second warehouse `WH2` with its own area `A2` on `WH2/Stock`.
- Sub-location `WH/Stock/Shelf 1`.
- Products, all storable, unit Units:
  - **Top** (`FT-TOP`): route Buy, vendor "Fictional Supplies" with delay 0.
  - **Leg** (`FT-LEG`): route Buy, same vendor, delay 0.
  - **Table** (`FT-TABLE`): route Manufacture; bill of materials: 1 Table = 4 Leg,
    manufacturing lead time 0.
  - **Leg set** (`FT-LEGSET`, storable): kit bill: 1 Leg set = 4 Leg.
  - **Desk** (`FT-DESK`): route Manufacture; bill: 1 Desk = 1 Top + 1 Leg set.
  - **Service hour**: a service product.
- `product.mrp.area` records in `A` with default parameters (safety stock 0, no min/max,
  multiple 1, grouping days 0, group days of estimates 1) for Top, Leg and Table,
  created by the test, flag off.

### A. Periods (TransactionCase)

1. (R1, R2) Area `A`, `month`, 3: `schedule_get_data()["periods"]` gives starts and ends
   P1, P2, P3 above, labels `Mar 2027`, `Apr 2027`, `May 2027` (English).
2. (R2) `week`, 3: 2027-03-08..2027-03-14 `W10 2027`, 2027-03-15..2027-03-21 `W11 2027`,
   2027-03-22..2027-03-28 `W12 2027`.
3. (R2) `quarter`, 2: 2027-01-01..2027-03-31 `Q1 2027`, 2027-04-01..2027-06-30
   `Q2 2027`.
4. (R2) Warehouse `WH` given a working calendar with time zone `America/Santo_Domingo`;
   time frozen at 2027-04-01 02:00 UTC (31 March, 22:00 local): with `month`, 1 the only
   period is 2027-03-01..2027-03-31. At 2027-04-01 05:00 UTC it is
   2027-04-01..2027-04-30.
5. (R1) Setting the count to 0 or 105 raises a validation error; 1 and 104 are accepted.
6. (R3) With an April estimate of 300, switching `month` → `week` → `month` leaves the
   estimate unchanged and P2's forecast 300.

### B. Rows (TransactionCase)

7. (R5) Add Desk to `A` with components: Desk, Top and Leg (Leg through the kit Leg set)
   are on schedule; Leg set has a `product.mrp.area` in `A` with the flag off; the
   message says 3 rows. A second call reports 0.
8. (R5) Add Table without components: only Table is on schedule; Leg's existing record
   keeps its flag off.
9. (R6) Turning the flag on for a `product.mrp.area` of Service hour, or of Leg set in
   `A`, raises a validation error naming the product.
10. (R7) Remove Top after typing an April forecast of 300 and running: Top is no longer
    a row; its `product.mrp.area`, the estimate and its planned orders still exist.
11. (R4) Rows Top (sequence 5), Leg (10, `FT-LEG`), Table (10, `FT-TABLE`) are listed
    Top, Leg, Table.
12. (R8) Saving safety stock 20 for Top through the settings dialog writes
    `mrp_minimum_stock = 20` on Top's `product.mrp.area` and marks `A` as needing a run.

### C. Forecast cells (TransactionCase)

13. (R9, R10) Estimate for Top at `WH/Stock`, 2027-03-16..2027-04-14 (30 days), 300 (10
    a day): P1 forecast 160, P2 140, both mixed. A second estimate for Top at
    `WH/Stock`, 2027-05-01..2027-05-31, 62: P3 forecast 62, editable.
14. (R10) Estimate for Leg at `WH/Stock/Shelf 1`, 2027-04-01..2027-04-30, 90: P2
    forecast 90, mixed. An estimate for Leg at `WH2/Stock` for April is ignored by `A`.
    An archived estimate is ignored.
15. (R11) Top, empty P2: `schedule_set_forecast(2027-04-01, 300)` creates one estimate:
    location `WH/Stock`, dates 2027-04-01..2027-04-30, quantity 300, Units, company of
    `A`; `A.schedule_needs_run` is true. Then 450 updates the same record. Then 0
    deletes it. Then 0 again changes nothing.
16. (R11) `schedule_set_forecast(2027-04-01, -5)` and with `"abc"` raise a user error;
    `schedule_set_forecast(2027-04-02, 10)` (not a period start) raises a user error; on
    the mixed cell of test 13, `schedule_set_forecast(2027-03-01, 10)` raises a user
    error and the estimate is unchanged. 12.345 is stored as 12.35.
17. (R12) Rows Top and Leg, fixed 100, percentage 50, P1–P3, with test 13's estimates
    present: Top P1 and P2 are skipped (mixed), Top P3 set to 50 (estimate updated), Leg
    P1–P3 set to 50 (three estimates created); message: 4 written, 2 skipped.
18. (R12, R13) Done deliveries of Top from `WH/Stock` to Customers: 2026-04-05 100,
    2026-04-20 50, 2026-05-02 70, 2027-02-20 60; a done return of Top from Customers to
    `WH/Stock` on 2026-04-25, 10. A done delivery of Top from `WH2/Stock` on 2026-04-10,
    500 (other warehouse). Bulk fill for Top:
    - `same period last year`, 110 %, P2 only: 154 (= (100 + 50 − 10) × 1.1).
    - `same period last year`, 100 %, P3 only: 70.
    - `average of last 30 days`, 100 %, P2–P3: window 2027-02-08..2027-03-09 has 60: P2
      = 60 (2 a day × 30), P3 = 62 (2 × 31).
19. (R13) Done deliveries of Top: 2027-01-15 10, 2027-02-28 20, 2027-03-01 40. Time
    frozen at 2028-03-10, area `quarter`, 1 (period 2028-01-01..2028-03-31):
    `same period last year` gives 70 (window 2027-01-01..2027-03-31). Time frozen at
    2028-02-15, area `month`, 1 (period 2028-02-01..2028-02-29): it gives 20 (window
    2027-02-01..2027-02-28; the 1 March delivery is outside).

### D. Figures (TransactionCase)

Tests 20–22 create `mrp.move` and `mrp.planned.order` records directly for Top in `A`
(no run), set Top's snapshot to opening 100 at 2027-03-10 08:00 and `A.schedule_run_at`
to the same time, and safety stock 20.

20. (R14) Lines: demand `fc` −50 on 03-15; demand `mv` −40 on 03-20; demand `mrp` −10 on
    04-05; supply `mv` +30 on 04-10; planned orders: due 04-20 qty 60 released 0 release
    04-15; due 03-31 qty 25 released 25 release 03-05; due 05-02 qty 40 released 10
    release 03-08; demand `mv` −7 on 2027-06-15 (after the horizon). Expected:

    | Line             | P1  | P2  | P3  | Total |
    | ---------------- | --- | --- | --- | ----- |
    | opening          | 100 | 10  | 90  |       |
    | forecast         | 0   | 0   | 0   | 0     |
    | forecast_counted | 50  | 0   | 0   | 50    |
    | confirmed        | 40  | 0   | 0   | 40    |
    | component        | 0   | 10  | 0   | 10    |
    | incoming         | 0   | 30  | 0   | 30    |
    | planned          | 0   | 60  | 30  | 90    |
    | closing          | 10  | 90  | 120 |       |

    `show_component_line` is true.

21. (R15) Same data: P1 `below_safety` true (10 < 20), P2 and P3 false; `planned_state`
    P1 `none`, P2 `planned`, P3 `to_release`; `exceeded` P1 true (40 > 0), P2 and P3
    false.
22. (R14) A demand `mv` −5 dated 2027-03-01 (before today; possible after a stale run)
    counts in P1 confirmed (45).
23. (R16) Top on hand 100 in `WH/Stock`; run `A`: `schedule_opening_qty` 100 and
    `schedule_snapshot_at` = run time. Validate a delivery of 30 without rerunning:
    opening P1 still 100. Rerun: 70.
24. (R16) After a run of `A`, a new product "Bench" gets its first `product.mrp.area` in
    `A` and is put on the schedule: its row is `computed: false`, every line other than
    `forecast` is a list of `None` (one per period), and its flags are false.

### E. End to end with a real run (TransactionCase)

25. (R11, R14, R16, R18) Top on hand 100. A confirmed delivery of 30 Top from `WH/Stock`
    to Customers scheduled 2027-03-20; a confirmed receipt of 50 Top into `WH/Stock`
    scheduled 2027-03-25. `schedule_set_forecast(2027-04-01, 300)` on Top, then
    Recompute on `A` as a user in the run group. Expected Top lines:

    | Line             | P1  | P2  | P3  |
    | ---------------- | --- | --- | --- |
    | opening          | 100 | 120 | 0   |
    | forecast         | 0   | 300 | 0   |
    | forecast_counted | 0   | 300 | 0   |
    | confirmed        | 30  | 0   | 0   |
    | incoming         | 50  | 0   | 0   |
    | planned          | 0   | 180 | 0   |
    | closing          | 120 | 0   | 0   |

    (Netting: stock 120 covers 2027-04-01..04-12 at 10 a day; 18 planned orders of 10
    are due 04-13..04-30.) P2 `planned_state` is `planned` (releases on or after 04-13).
    `A.schedule_needs_run` is false after the run.

26. (R14) Leg on hand 0; `schedule_set_forecast(2027-03-01, 310)` (10 a day); run. P1
    forecast 310, forecast_counted 220 (22 days, 03-10..03-31), planned 220, closing 0,
    `planned_state` `to_release` (an order releases today).
27. (R14) Table on hand 0, Leg on hand 0, Table April forecast 30; run. Table P2
    planned 30. Leg: `show_component_line` true, P2 component 120, planned 120,
    closing 0.
28. (R17) `A.schedule_needs_run` set to false; an estimate for Leg created in
    `WH/Stock/Shelf 1` sets it to true; set false; an estimate created in `WH2/Stock`
    leaves `A` false and sets `A2` true; moving that estimate's location to `WH/Stock`
    sets `A` true. A run with `mrp_area_ids = [A2]` clears `A2` only; a run with no
    areas clears both. `schedule_run_at` updates only for the areas run.

### F. Ordering (TransactionCase)

29. (R20, R22) After test 25, the Order action of Top P2 returns an action for
    `mrp.inventory.procure` whose context has `active_model = "mrp.planned.order"` and
    the 18 planned orders; the wizard built from it has 18 items, total 180. Executing
    it creates RFQ lines for Top with vendor "Fictional Supplies" totalling 180, sets
    each planned order's `qty_released` to 10, and marks `A` as needing a run. P2's
    `planned` line is then 0.
30. (R21) After test 26, "order what is due" for Leg opens the wizard with exactly the
    planned order whose release date is 2027-03-10 (quantity 10). For Top after test 25
    (nothing due) it returns a notification and no wizard.

### G. Access and cost (TransactionCase)

31. (R25) A user with only `mrp.group_mrp_user`: `schedule_get_data` works and every
    cell has `forecast_editable` false; `schedule_set_forecast` raises an access error;
    adding rows and saving settings raise an access error; the Order action works. A
    user in `mrp.group_mrp_manager` but not the run group can save forecasts but
    Recompute raises an access error.
32. (R26) A user allowed only in a second company cannot read area `A`'s data (access
    error), and estimates created in that company's area carry that company.
33. (R28) Area with 2 rows vs. the same area with 20 rows (18 more fictional storable
    products, each with an estimate and a planned order): query counts of
    `schedule_get_data` differ by at most 2.

### H. Tour (HttpCase, browser)

34. (R23, R24, R11, R18, R19, R20) As admin (in the run group): open Manufacturing >
    Planning > Demand schedule; area `A` with Top on schedule (test 25 data without the
    run). Type 300 into Top's `Apr 2027` forecast cell, press Enter: the cell shows 300
    and the stale notice appears. Click Recompute: the notice disappears, Top's April
    planned orders cell shows 180. Click Order on it: the procurement wizard opens with
    18 lines. Execute: the wizard closes and the notice appears again. Filter "to
    release" hides Top.
35. (R24) As a user with only `mrp.group_mrp_user`: the grid opens, forecast cells are
    not editable, the Recompute and Add products buttons are absent.

## Integrations

None outside Odoo. It uses OCA modules `mrp_multi_level`, `mrp_multi_level_estimate` and
`stock_demand_estimate` through the behaviour of section 0.4.

## Out of scope

- Typing a replenishment quantity over the run's suggestion. `mrp_multi_level` keeps
  fixed planned orders but does not net them as supply (0.4 item 3), so an override
  would be counted twice. Needs an upstream change first (Q4).
- Releasing orders automatically per row (a per-row "release automatically" option). The
  OCA run and wizard stay manual.
- Past periods, rows of demand from earlier years, an available-to-promise line.
- One grid over several areas at once.
- Statistical forecasting beyond the history bases of R13 (trend, seasonality models).
- Forecasts per customer, sales team or channel.
- Export to a spreadsheet (the OCA list views of estimates and planned orders already
  export).

## Open questions

- **Q1. Status.** Issue #90 says the maintainer prioritises this item later, so the spec
  is left `draft` although it is written to be implementable. The maintainer sets
  `ready` when it is scheduled.
- **Q2. Licence and grid widget.** Default in this spec: our own OWL grid, module
  LGPL-3. The alternative is to reuse OCA's `web_widget_x2many_2d_matrix` (AGPL-3),
  which saves front-end work but makes the module AGPL-3. Which does the maintainer
  want?
- **Q3. Survey correction.** `specs/oca-replacements.md` I4 should mention
  `stock_demand_estimate_matrix` (released, AGPL-3) as an estimate-entry grid, and could
  add it to the optional manufacturing add-on so planners can bulk-enter estimates by
  date range. This spec does not edit the survey (one issue, one change). Open a
  separate issue?
- **Q4. Replenishment overrides.** Should we propose upstream (OCA/manufacture) that
  fixed planned orders count as supply in netting, so that a later version of this
  module can let the planner type a replenishment quantity?
- **Q5. Strategy default.** With the area strategy `all` (the OCA default), a forecast
  and the confirmed sales it was meant to cover are both counted. The spec only shows
  the strategy and explains it (R24, R29). Should adding the first row to an area
  propose switching the area to `ignore_overlapping` instead?
- **Q6. Distribution.** The survey places `mrp_multi_level` and
  `mrp_multi_level_estimate` in an optional manufacturing add-on. Add this module to
  that add-on when it is released?
