# SimuWorld — SmartRetail datasets

The ten synthetic CSVs in [datasets](datasets/) cover January through December 2025. The generator uses Python 3.12 with the versions in [requirements.txt](requirements.txt).

## Regenerate the data

Run these PowerShell commands in the project folder for first-time setup.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

The following command replaces the ten generated files using the default seed of 42.

~~~powershell
.\.venv\Scripts\python.exe scripts\generate_datasets.py
~~~

To generate a separate sample, choose another seed and directory.

~~~powershell
.\.venv\Scripts\python.exe scripts\generate_datasets.py --seed 7 --output-dir datasets-sample
~~~

## Reading the data

- All monetary values are in INR. Monthly operating cost covers overhead only. Add monthly rent and salaries once each to calculate total fixed expenses.
- Each sales row records a single product purchase. Multiply quantity by unit price and by (1 − discount_percent / 100) to obtain total_amount. Customer monthly spending equals annual purchases divided by 12.
- Each customer shops at one assigned store. Loyalty influences visit frequency. Income and category preferences influence product choice. Price sensitivity influences the response to store promotions. Weekends and selected festival periods attract more purchases.
- Product demand_weight is a relative sampling weight. The generator holds list prices and purchase costs constant across the year. Competitor prices are a snapshot for each competitor and product.
- Inventory records closing stock on 31 December for each store and product. Orders replenish toward capacity after the supplier lead time and a possible delay. A blank expected_delivery means no order is pending. Supplier maximum_supply_capacity is a daily unit limit for future scenarios.
- The generator produces exactly 50,000 transactions. When an item sells out, a shopper can choose another available product. These assumptions are for testing simulation workflows and require calibration before real-world use.
