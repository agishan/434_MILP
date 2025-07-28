cmh_inventory_sim/
├── README.md
├── requirements.txt
├── environment.yml
├── config.yaml
├── setup.py
├── data/
│   ├── sku_data.csv
│   └── demand_data.csv
├── cmh_inventory_sim/
│   ├── __init__.py
│   ├── load_data.py
│   ├── policies/
│   │   ├── __init__.py
│   │   ├── eoq_policy.py
│   │   └── mip_policy.py
│   ├── models/
│   │   ├── __init__.py
│   │   └── mip_model.py
│   ├── simulation/
│   │   ├── __init__.py
│   │   ├── engine.py
│   │   └── metrics.py
│   ├── scenarios/
│   │   ├── __init__.py
│   │   └── scenario_manager.py
│   └── run_all.py
├── scripts/
│   └── run_scenarios.py
├── analysis/
│   └── plot_kpis.ipynb
├── results/
│   └── (generated files)
└── sim_logs/
    └── (generated files)