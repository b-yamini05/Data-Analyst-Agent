-- Sales analytics schema (SQLite).
-- Revenue and profit for completed orders are exposed through completed_sales.
-- Ask revenue questions against that view unless the user explicitly wants
-- pending or refunded orders.
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS regions (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    country TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    segment TEXT NOT NULL,
    region_id INTEGER NOT NULL REFERENCES regions(id),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit_price REAL NOT NULL,
    cost REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    order_date TEXT NOT NULL,
    status TEXT NOT NULL,
    channel TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    discount REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(order_date);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_items_product ON order_items(product_id);
CREATE INDEX IF NOT EXISTS idx_customers_region ON customers(region_id);
-- One row per completed order line, with revenue and profit already computed.
CREATE VIEW IF NOT EXISTS completed_sales AS
SELECT
    o.id AS order_id,
    o.order_date AS order_date,
    o.channel AS channel,
    c.id AS customer_id,
    c.name AS customer_name,
    c.segment AS segment,
    r.name AS region,
    r.country AS country,
    p.id AS product_id,
    p.name AS product_name,
    p.category AS category,
    oi.quantity AS quantity,
    oi.unit_price AS unit_price,
    oi.discount AS discount,
    p.cost AS unit_cost,
    ROUND(oi.quantity * oi.unit_price * (1 - oi.discount), 2) AS revenue,
    ROUND(oi.quantity * p.cost, 2) AS cost,
    ROUND(
        oi.quantity * oi.unit_price * (1 - oi.discount) - oi.quantity * p.cost,
        2
    ) AS profit
FROM order_items AS oi
JOIN orders AS o ON o.id = oi.order_id
JOIN customers AS c ON c.id = o.customer_id
JOIN regions AS r ON r.id = c.region_id
JOIN products AS p ON p.id = oi.product_id
WHERE o.status = 'completed';