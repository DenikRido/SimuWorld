CREATE TABLE IF NOT EXISTS organizations (
    organization_id text PRIMARY KEY,
    organization_name text NOT NULL,
    industry text NOT NULL,
    monthly_operating_cost numeric(14,2) NOT NULL CHECK (monthly_operating_cost >= 0),
    number_of_stores integer NOT NULL CHECK (number_of_stores > 0),
    business_objective text NOT NULL
);

CREATE TABLE IF NOT EXISTS stores (
    store_id text PRIMARY KEY,
    organization_id text NOT NULL REFERENCES organizations,
    store_name text NOT NULL,
    location text NOT NULL,
    monthly_rent numeric(14,2) NOT NULL CHECK (monthly_rent >= 0),
    customer_capacity integer NOT NULL CHECK (customer_capacity > 0)
);

CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id text PRIMARY KEY,
    supplier_name text NOT NULL,
    delivery_time_days integer NOT NULL CHECK (delivery_time_days > 0),
    reliability_score numeric(3,2) NOT NULL CHECK (reliability_score BETWEEN 0 AND 1),
    minimum_order_quantity integer NOT NULL CHECK (minimum_order_quantity > 0),
    maximum_supply_capacity integer NOT NULL CHECK (maximum_supply_capacity >= minimum_order_quantity)
);

CREATE TABLE IF NOT EXISTS products (
    product_id text PRIMARY KEY,
    product_name text NOT NULL,
    category text NOT NULL,
    selling_price numeric(14,2) NOT NULL CHECK (selling_price > purchase_cost),
    purchase_cost numeric(14,2) NOT NULL CHECK (purchase_cost > 0),
    supplier_id text NOT NULL REFERENCES suppliers,
    demand_weight integer NOT NULL CHECK (demand_weight > 0)
);

CREATE TABLE IF NOT EXISTS competitors (
    competitor_id text PRIMARY KEY,
    competitor_name text NOT NULL,
    market_share numeric(3,2) NOT NULL CHECK (market_share BETWEEN 0 AND 1),
    pricing_strategy text NOT NULL,
    promotion_frequency text NOT NULL
);

CREATE TABLE IF NOT EXISTS competitor_prices (
    competitor_id text REFERENCES competitors,
    product_id text REFERENCES products,
    selling_price numeric(14,2) NOT NULL CHECK (selling_price > 0),
    PRIMARY KEY (competitor_id, product_id)
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id text PRIMARY KEY,
    customer_name text NOT NULL,
    store_id text NOT NULL REFERENCES stores,
    age integer NOT NULL CHECK (age BETWEEN 1 AND 120),
    monthly_income numeric(14,2) NOT NULL CHECK (monthly_income >= 0),
    price_sensitivity text NOT NULL CHECK (price_sensitivity IN ('Low','Medium','High')),
    brand_loyalty text NOT NULL CHECK (brand_loyalty IN ('Low','Medium','High')),
    preferred_category text NOT NULL,
    average_monthly_spending numeric(14,2) NOT NULL CHECK (average_monthly_spending >= 0),
    UNIQUE (customer_id, store_id)
);

CREATE TABLE IF NOT EXISTS employees (
    employee_id text PRIMARY KEY,
    employee_name text NOT NULL,
    store_id text NOT NULL REFERENCES stores,
    department text NOT NULL,
    designation text NOT NULL,
    monthly_salary numeric(14,2) NOT NULL CHECK (monthly_salary > 0),
    working_hours_per_week integer NOT NULL CHECK (working_hours_per_week BETWEEN 1 AND 168),
    productivity_score numeric(3,2) NOT NULL CHECK (productivity_score BETWEEN 0 AND 1),
    satisfaction_score numeric(3,2) NOT NULL CHECK (satisfaction_score BETWEEN 0 AND 1)
);

CREATE TABLE IF NOT EXISTS inventory (
    store_id text REFERENCES stores,
    product_id text REFERENCES products,
    stock_quantity integer NOT NULL CHECK (stock_quantity >= 0),
    reorder_level integer NOT NULL CHECK (reorder_level BETWEEN 0 AND maximum_capacity),
    maximum_capacity integer NOT NULL CHECK (maximum_capacity > 0),
    on_order_quantity integer NOT NULL CHECK (on_order_quantity >= 0),
    expected_delivery date,
    PRIMARY KEY (store_id, product_id),
    CHECK (stock_quantity + on_order_quantity <= maximum_capacity),
    CHECK ((on_order_quantity > 0) = (expected_delivery IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS sales (
    transaction_id text PRIMARY KEY,
    date date NOT NULL,
    store_id text NOT NULL,
    customer_id text NOT NULL,
    product_id text NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price numeric(14,2) NOT NULL CHECK (unit_price > 0),
    discount_percent numeric(5,2) NOT NULL CHECK (discount_percent BETWEEN 0 AND 100),
    total_amount numeric(14,2) NOT NULL CHECK (
        total_amount = round(quantity * unit_price * (100 - discount_percent) / 100, 2)
    ),
    FOREIGN KEY (customer_id, store_id) REFERENCES customers (customer_id, store_id),
    FOREIGN KEY (store_id, product_id) REFERENCES inventory (store_id, product_id)
);

CREATE INDEX IF NOT EXISTS sales_date_idx ON sales (date);
CREATE INDEX IF NOT EXISTS sales_customer_date_idx ON sales (customer_id, date);
CREATE INDEX IF NOT EXISTS sales_product_date_idx ON sales (product_id, date);
