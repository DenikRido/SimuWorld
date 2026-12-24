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

## Step 5 — Decision Analysis Agent

The agent uses Qwen3.5 4B on the local LM Studio server at 127.0.0.1:1234. LangChain connects through LM Studio's OpenAI-compatible API. For a fresh setup, install requirements.txt, start PostgreSQL, and make sure the model is downloaded. If LM Studio is stopped or the model is unloaded, use the corresponding command below.

~~~powershell
lms server start --port 1234
lms load qwen3.5-4b --context-length 8192 -y
~~~

Run the interactive agent from the project folder.

~~~powershell
.\.venv\Scripts\python.exe -m backend.app --password --decision --verify
~~~

Enter the PostgreSQL password at the hidden prompt. Try “Increase electronic product prices.” Then answer the clarification with “15% for 30 days.” Use /restart to replace an ambiguous or incorrect request, or press Enter at the clarification prompt to cancel.

### Choosing products

| Example decision | Selection |
|---|---|
| Raise Keyboard prices by 15% for 30 days. | Keyboard (P002) |
| Increase Keyboard and Wireless Mouse prices by 10% for 45 days. | P001 and P002 |
| Cut prices of P002 and P003 by 5% for 60 days. | Keyboard and Headphones |
| Raise Electronics prices by 10% for 30 days. | All four Electronics products |
| Reduce all product prices by 5% for 90 days. | All 20 products |

Use full catalog names or product IDs. When the agent recognizes a likely typo such as “keyboad”, it asks whether you meant Keyboard (P002). In interactive mode, type yes to recheck the corrected request, no to cancel, or /restart to enter a different decision. A category name is not a confirmation. A single command-line request returns the question and stops, so you can resubmit it with the correct spelling.

For a single request with the decision supplied on the command line, run

~~~powershell
.\.venv\Scripts\python.exe -m backend.app --password --decision "Increase the prices of all electronic products by 15% and simulate the impact over the next 30 days." --verify
~~~

- Give one increase or decrease for the selected products, one category, or the whole catalog. Specify a numeric percentage and a duration of 30 to 90 days. A decrease must be below 100%.
- The validated JSON includes target_scope and the exact affected_products IDs. For individual items and lists, target_category is null. The simulation applies the percentage only to the verified IDs.
- The [LangGraph workflow](backend/app/workflows/decision_graph.py) lets Qwen choose [read-only tools](backend/app/tools/decision_tools.py), passes their results to Qwen for structured extraction, and validates the proposal against the manager's request and the PostgreSQL catalog. Python resolves product IDs and sets prices in the simulation copy.
- The command prints the tools used and a JSON result with status validated, clarification_required or unsupported. A validated result also shows the day-zero prices. The duration is recorded for future simulation rounds. Step 5 stops at day zero.
- Each invocation starts with fresh copies. The --verify flag compares the baseline and a fresh PostgreSQL read with the original snapshot. The Step 4 --price-change option remains a separate historical replay.

## Step 6 — Customer reactions

Start PostgreSQL and the local Qwen model as in Step 5. Run the following from the project folder.

~~~powershell
.\.venv\Scripts\python.exe -m backend.app --password --decision "Increase Keyboard prices by 15% for 30 days." --customers --verify
~~~

For interactive decisions and spelling confirmation, omit the quoted sentence and keep --decision. A valid price decision starts the customer rounds. An incomplete or unsupported decision leaves both environments at day zero.

### How the comparison works

The [segmentation query](backend/app/simulation/customer_segmentation.py) assigns each customer once in this order, before joining purchase history.

1. **Budget-constrained** includes the lowest income fifth.
2. **Price-sensitive** includes remaining customers with high price sensitivity.
3. **Brand-loyal** includes remaining customers with high loyalty.
4. **Premium** includes remaining customers in the highest income fifth with low sensitivity.
5. **Quality-focused** is an assumed objective for the remaining group. SmartRetail has no measured quality preferences.

The [customer workflow](backend/app/workflows/customer_graph.py) runs five independent agents per environment. They observe current and usual prices, select [tools](backend/app/tools/customer_tools.py) and propose structured actions. The tools use aggregate data from the same PostgreSQL snapshot as the decision. Each agent sees its own previous outcome and can retrieve its earlier actions. All ten responses must validate before the round advances. The last round covers any remaining days. A 30-day run produces 50 events and normally makes 100 customer model calls, so allow several minutes on a laptop.

### Interpreting results

- Each agent proposes one change for the selected basket per round. [Python calculations](backend/app/simulation/customer_outcomes.py) apply it to each product's historical units for that group, scaled by the number of days. Weekly changes are relative to historical volume, so they do not compound.
- Demand is measured in expected units of the selected products. Potential revenue and gross profit assume sufficient inventory, constant unit costs and the segment's historical average discount per product. They exclude fixed costs and unrelated sales. Projections use average daily rates with no seasonal adjustment.
- For a single selected product, a switch to another item moves the reduced quantity to the proposed same-category item. The agent must check the alternatives tool. Functional fit is a model judgment. In-store substitutions are counted separately and included in the financial totals. Delays and switches to competitors reduce current demand. No future catch-up sales are assumed.
- Satisfaction is a modeled shift, scaled by 100 and weighted by historical unit volume and round length. SmartRetail has no measured customer satisfaction score. These estimates depend on synthetic data and Qwen's assumptions.

### Review a run in PostgreSQL

The first run creates [two history tables](sql/002_customer_simulations.sql). The database user needs permission to create them and to write simulation history. Each run starts with fresh memory. Completed rounds are saved together under a unique run ID. A model failure stops the run, preserving previous complete rounds. The original retail tables are read through a read-only connection.

~~~sql
SELECT run_id, created_at, status, decision, results
FROM public.customer_simulations ORDER BY created_at DESC LIMIT 5;

SELECT start_day, end_day, environment, segment, tools,
       action->>'action' AS behavior, action->>'reason' AS reason,
       outcome->'units' AS expected_units
FROM public.customer_events
WHERE run_id = (SELECT run_id FROM public.customer_simulations ORDER BY created_at DESC LIMIT 1)
ORDER BY start_day, segment, environment;
~~~
