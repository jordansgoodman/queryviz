import duckdb

DB_FILE = "data.duckdb"

con = duckdb.connect(DB_FILE)

print("Creating dimension tables...")

# ----------------------------
# Customer Dimension
# ----------------------------

con.execute("""
CREATE TABLE dim_customer AS
SELECT
    i AS customer_id,
    'Customer_' || i AS customer_name,
    random() * 10000 AS lifetime_value,
    CASE
        WHEN random() < 0.33 THEN 'US'
        WHEN random() < 0.66 THEN 'EU'
        ELSE 'APAC'
    END AS region
FROM range(100000) t(i)
""")

# ----------------------------
# Product Dimension
# ----------------------------

con.execute("""
CREATE TABLE dim_product AS
SELECT
    i AS product_id,
    'Product_' || i AS product_name,
    CASE
        WHEN random() < 0.25 THEN 'Electronics'
        WHEN random() < 0.50 THEN 'Apparel'
        WHEN random() < 0.75 THEN 'Home'
        ELSE 'Sports'
    END AS category,
    random() * 500 AS price
FROM range(50000) t(i)
""")

# ----------------------------
# Store Dimension
# ----------------------------

con.execute("""
CREATE TABLE dim_store AS
SELECT
    i AS store_id,
    'Store_' || i AS store_name,
    CASE
        WHEN random() < 0.33 THEN 'West'
        WHEN random() < 0.66 THEN 'Central'
        ELSE 'East'
    END AS region
FROM range(2000) t(i)
""")

# ----------------------------
# Salesperson Dimension
# ----------------------------

con.execute("""
CREATE TABLE dim_salesperson AS
SELECT
    i AS salesperson_id,
    'Rep_' || i AS salesperson_name,
    random() * 100000 AS quota
FROM range(5000) t(i)
""")

# ----------------------------
# Date Dimension
# ----------------------------

con.execute("""
CREATE TABLE dim_date AS
WITH dates AS (
    SELECT
        i AS date_id,
        DATE '2015-01-01' + CAST(i AS INTEGER) AS d
    FROM range(3650) t(i)
)
SELECT
    date_id,
    d AS date,
    year(d) AS year,
    month(d) AS month,
    day(d) AS day
FROM dates
""")

print("Creating fact table (large)...")

# ----------------------------
# Fact Table
# ----------------------------

con.execute("""
CREATE TABLE fact_sales AS
SELECT
    i AS sale_id,
    CAST(random() * 100000 AS INTEGER) AS customer_id,
    CAST(random() * 50000 AS INTEGER) AS product_id,
    CAST(random() * 2000 AS INTEGER) AS store_id,
    CAST(random() * 3650 AS INTEGER) AS date_id,
    CAST(random() * 5000 AS INTEGER) AS salesperson_id,
    random() * 10 AS quantity,
    random() * 500 AS total_amount
FROM range(5000000) t(i)
""")

print("Creating views...")

# ----------------------------
# Efficient View
# ----------------------------

con.execute("""
CREATE VIEW v_sales_efficient AS
SELECT
    d.year,
    p.category,
    s.region,
    SUM(f.total_amount) AS revenue
FROM fact_sales f
JOIN dim_date d
    ON f.date_id = d.date_id
JOIN dim_product p
    ON f.product_id = p.product_id
JOIN dim_store s
    ON f.store_id = s.store_id
GROUP BY
    d.year,
    p.category,
    s.region
""")

# ----------------------------
# Moderately Inefficient View
# ----------------------------

con.execute("""
CREATE VIEW v_sales_medium AS
SELECT
    c.region,
    p.category,
    SUM(f.total_amount) AS revenue
FROM fact_sales f
JOIN dim_customer c
    ON f.customer_id = c.customer_id
JOIN dim_product p
    ON f.product_id = p.product_id
JOIN dim_salesperson sp
    ON f.salesperson_id = sp.salesperson_id
GROUP BY
    c.region,
    p.category
""")

# ----------------------------
# Very Inefficient View
# ----------------------------

con.execute("""
CREATE VIEW v_sales_bad AS
SELECT
    p.category,
    COUNT(*)
FROM fact_sales f
JOIN dim_product p
    ON f.product_id = p.product_id
JOIN dim_customer c
    ON TRUE
GROUP BY
    p.category
""")

print("Database initialized successfully.")

con.close()
