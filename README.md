# Surgical supply inventory: MIP vs EOQ

Hospitals restock surgical supplies under tight budgets, limited storage, and items that expire. This project compares two replenishment policies for a hospital's surgical supply catalogue in a day-by-day inventory simulation:

- **EOQ:** the classic economic order quantity rule, applied per item
- **MIP:** a mixed-integer program (Gurobi) that plans orders across items, accounting for holding costs, storage volume, and safety stock

Each policy runs through the same simulated demand, and the run reports cost and service KPIs so the two can be compared side by side across scenarios such as short-expiry items.

> **Data:** the SKU and demand files in `cmh_inventory_sim/data/` are synthetic. No hospital data is included.

## Layout

```
cmh_inventory_sim/
├── data/                 synthetic SKU and demand data
├── cmh_inventory_sim/
│   ├── policies/         EOQ and MIP ordering policies
│   ├── models/           Gurobi MIP model
│   ├── simulation/       simulation engine and KPI metrics
│   └── scenarios/        scenario definitions
├── scripts/run_scenarios.py
└── analysis/plot_kpis.ipynb
```

## Running it

Requires Python and a Gurobi license.

```bash
cd cmh_inventory_sim
pip install -r requirements.txt
python scripts/run_scenarios.py
```

Built for MSE 434 at the University of Waterloo.
