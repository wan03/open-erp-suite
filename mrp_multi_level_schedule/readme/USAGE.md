Open **Manufacturing > Planning > Demand schedule** and choose an MRP area. Each area
has its own period length (weeks, months or quarters) and number of periods; a
Manufacturing administrator can change them at the top of the screen. The first
column is always the period that contains today.

**Put products on the schedule.** Click **Add products**, pick one or more storable
products and, if you plan their parts too, tick the option for components: every
storable component of their bills of materials is added as well, at every level. Kits
are never rows of their own; their components are added in their place. To take a
product off the schedule, use **Remove** on its row: its estimates, its planned orders
and its MRP parameters stay. **Settings** on a row edits the product's MRP parameters
in the area (safety stock, minimum, maximum and multiple order quantity, grouping
days).

**Type forecasts.** Click a cell of the forecast line, type the quantity you expect to
sell or consume in that period and press Enter (or leave the cell). Escape cancels; Tab
saves and moves to the next period. Typing 0 removes the forecast of that period. The
forecast is stored as a demand estimate for the area's location over exactly that
period. When estimates entered elsewhere do not fit the period (they span several
periods, or sit in a sub-location), the cell shows their share, cannot be edited, and
links to those estimates. **Set forecast** fills many cells at once, for the selected
rows (or all rows), from a fixed quantity, the same period last year, or the average of
the last 30, 90 or 365 days of deliveries, scaled by a percentage.

**Recompute.** The figures other than the forecast come from the last MRP run. After a
forecast, a row or an order changes, the screen says the plan may be out of date. Users
allowed to run the MRP see **Recompute**, which runs it for the shown area only. Rows
added after the last run show only their forecast until the next run.

**Order.** A planned orders cell marked **Release now** has orders whose release date
has come; **Planned** means they are due later. **Order** on a cell opens the MRP
procurement wizard with the planned orders of that cell; **Order what is due** opens it
with every planned order of the selected rows (or all rows) that should be released
today. Executing the wizard creates the purchase or manufacturing orders and marks the
plan as out of date.

**Why the area strategy matters.** The header shows how the area combines estimates
with other demand (a setting of `mrp_multi_level_estimate` on the MRP area). With the
default, "always consider all sources", a forecast and the sales orders it was meant to
anticipate are both counted, so the plan asks for both. If your forecasts are meant to
be replaced by real orders as they arrive, choose a strategy that ignores other demand
where estimates exist, for example "ignore other sources during periods with
estimates".
