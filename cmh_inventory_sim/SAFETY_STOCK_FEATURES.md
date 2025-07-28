 

This document describes the new safety stock logging and SKU filtering features added to the CMH Inventory Simulation.

## Safety Stock Source Logging

The simulation now tracks and displays whether safety stock values come from data or are calculated.

### How it works:

1. **Data Source Priority**: The system checks for safety stock data in this order:
   - `safety_stock` (from CSV file)
   - `safety_stock_qty`
   - `min_stock`
   - `buffer_stock`

2. **Fallback Calculation**: If no data is found, safety stock is calculated as:
   - `safety_stock_days × average_daily_demand`
   - Default: 7 days × average demand
   - Minimum: 1.0 units

3. **Logging Format**: During initialization, you'll see:
   ```
   - Item ITEM00356: demand=185.00, safety=50.00 (data (safety_stock)), initial=253.50, value=$43.58
   - Item ITEM00652: demand=200.00, safety=250.00 (data (safety_stock)), initial=470.00, value=$1467.34
   ```

### Safety Stock Sources:

- **`data (safety_stock)`**: Value from the CSV file
- **`calculated (7 days × 183.24 avg demand)`**: Computed from demand patterns
- **`calculated (minimum)`**: Fallback minimum value

## Top N SKU Filtering

For testing purposes, you can now run simulations with only the top N SKUs by total demand.

### Usage:

```python
# In your code
sku_df, demand_df, J, items = load_data(top_n_skus=10)
```

### Command Line Testing:

```bash
# Test with top 10 SKUs for 5 days
python test_top10_simulation.py --top-n 10 --days 5

# Test with top 5 SKUs for 3 days
python test_top10_simulation.py --top-n 5 --days 3

# Test with top 3 SKUs for 2 days (fastest)
python test_top10_simulation.py --top-n 3 --days 2
```

### Benefits:

1. **Faster Testing**: Run simulations with fewer SKUs for quick testing
2. **Focused Analysis**: Analyze only the highest-demand items
3. **Debugging**: Easier to debug issues with fewer items
4. **Development**: Faster iteration during development

## Example Output

When running with top 3 SKUs:

```
Filtering for top 3 SKUs by total demand...
   - Top 3 SKUs by total demand:
     1. ITEM01587: 69364.00 total demand
     2. ITEM00652: 68375.00 total demand
     3. ITEM00356: 66700.00 total demand
   - Filtered to 3 SKUs and 1092 demand records

Initializing inventory based on first day demand...
   - Item ITEM00356: demand=185.00, safety=50.00 (data (safety_stock)), initial=253.50, value=$43.58
   - Item ITEM00652: demand=200.00, safety=250.00 (data (safety_stock)), initial=470.00, value=$1467.34
   - Item ITEM01587: demand=192.00, safety=384.00 (data (safety_stock)), initial=595.20, value=$113.98
```

## Configuration

The safety stock calculation uses the `safety_stock_days` parameter from `config.yaml`:

```yaml
safety_stock_days: 7          # days of demand held as reserve
```

## Files Modified

- `cmh_inventory_sim/simulation/engine.py`: Added safety stock source tracking
- `cmh_inventory_sim/load_data.py`: Added top N SKU filtering
- `test_top10_simulation.py`: New test script demonstrating both features