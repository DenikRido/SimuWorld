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

## Step 3 — Load PostgreSQL

Install the dependencies above and start PostgreSQL. Run these commands in PowerShell from the project folder. The first command checks the ten CSVs, and the second creates the database if needed, applies [the schema](sql/001_smartretail.sql), and loads the validated rows.

~~~powershell
.\.venv\Scripts\python.exe scripts\ingest_datasets.py --validate-only
.\.venv\Scripts\python.exe scripts\ingest_datasets.py --create-database --password
~~~

Enter the PostgreSQL password at the hidden prompt. Defaults are host 127.0.0.1, port 5432, user postgres and database simuworld. Use --host, --port and --user to override connection settings. Omit --password to use PostgreSQL's configured authentication. Omit --create-database when connecting directly to an existing simuworld database.

The importer expects the Step 2 columns and row counts. It reports the first failed check with the affected file and sample row numbers. To save a validation report, run the following command.

~~~powershell
.\.venv\Scripts\python.exe scripts\ingest_datasets.py --validate-only 2>&1 | Tee-Object -FilePath validation_report.txt
~~~

Database creation is separate from the import transaction. The importer creates all ten tables in public, loads empty tables with COPY, checks each row count and compares total revenue with the CSV before committing. A repeat import compares populated tables to the input. A mismatch rolls back the transaction and preserves existing rows.

Run these queries in the simuworld database to check the imported data. The default seed gives 50,000 sales and INR 75,420,560.00 in revenue.

~~~sql
SELECT count(*) AS transactions, sum(total_amount) AS revenue FROM sales;

SELECT product_name, selling_price FROM products
WHERE category = 'Electronics' ORDER BY product_id;

SELECT price_sensitivity, count(*) AS customers
FROM customers GROUP BY price_sensitivity;
~~~

## Step 4 — Business baseline and independent environments

From the project folder, run the annual and latest-month report with the Step 3 database online. Install the updated dependencies once for Pydantic.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m backend.app --password
~~~

To compare a 15% increase on electronics and verify the original snapshot after the change, run

~~~powershell
.\.venv\Scripts\python.exe -m backend.app --password --category Electronics --price-change 15 --verify
~~~

Omit --category to apply the percentage to all products. A negative percentage represents a price cut. Enter the password locally at the prompt. For a configured PostgreSQL password file, omit --password. The connection uses database simuworld and defaults to 127.0.0.1, port 5432, user postgres. PGHOST, PGPORT and PGUSER override these defaults.

### How the report works

- [Database queries](backend/app/database/queries.py) read all ten tables in one read-only, repeatable-read transaction. The [data service](backend/app/services/data_service.py) combines the results into the [business state](backend/app/simulation/state.py).
- The [historical baseline](backend/app/simulation/baseline.py) expects the Step 2 calendar year with sales every day. Revenue includes discounts. Cost of goods sold uses the catalog purchase cost for each unit sold. The model treats purchase costs, overhead, rent and salaries as constant over the year. The annual margin uses total annual profit divided by annual revenue.
- Customers are grouped by price sensitivity and staff by department. An active customer made at least one purchase during the year. Staff hours measure available weekly capacity. The [workload calculation](backend/app/simulation/metrics.py) also needs required hours, which the source data does not measure.
- [Environments](backend/app/simulation/environment.py) start on day zero as two independent deep copies. Changing a price in the simulation preserves historical metrics. The replay recalculates receipt totals with the original quantities and discounts, rounding each receipt to paise. It measures the price effect alone. Customer reactions and changes in volume are outside this calculation.
- The program checks that the original catalog reproduces historical sales and costs. The --verify option opens a second read-only connection and compares the freshly loaded state and baseline with the original.

Run the calculation tests with

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
~~~
