A planning screen for OCA's multi-level MRP (`mrp_multi_level`): one grid per MRP
area, with a block of lines per product and a column per week, month or quarter.

For each product and period the grid shows the stock at the start of the period, the
forecast the planner typed, the confirmed demand, the demand for components of
manufacturing orders and planned orders, the supply already on its way, the orders the
last MRP run proposes, and the stock left at the end of the period. Cells that need
attention are marked: stock below the safety stock, planned orders to release now, and
confirmed demand above the forecast.

Forecasts typed in the grid are stored as demand estimates of OCA's
`stock_demand_estimate`, which `mrp_multi_level_estimate` already feeds to the MRP run.
The grid adds no planning engine of its own: it shows what the last run computed, tells
the planner when the plan is out of date, recomputes the plan of one area, and opens
OCA's procurement wizard to order what the plan proposes.

The module also adds:

- a dialog to put products on the schedule, optionally with all the components of their
  bills of materials;
- a dialog to fill forecasts for many products and periods at once, from a fixed
  quantity, the same period last year, or the average of recent deliveries;
- a dialog for the MRP parameters of a product in an area (safety stock, order
  quantities, grouping).
