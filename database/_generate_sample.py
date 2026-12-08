"""Write database/sample_data.sql. Run once from the project root, then delete."""
from __future__ import annotations
from pathlib import Path
REGIONS = [
    (1, "North America", "United States"),
    (2, "Europe", "Germany"),
    (3, "Asia Pacific", "Singapore"),
    (4, "Latin America", "Brazil"),
]
CUSTOMERS = [
    (1, "Northwind Labs", "ap@northwindlabs.example", "Enterprise", 1, "2024-02-11"),
    (2, "Harbor and Co", "ops@harborco.example", "Enterprise", 1, "2024-03-04"),
    (3, "Brightline Retail", "fin@brightline.example", "SMB", 1, "2024-04-19"),
    (4, "Cedar Health", "it@cedarhealth.example", "SMB", 1, "2024-05-02"),
    (5, "June Park", "june.park@email.example", "Consumer", 1, "2024-06-15"),
    (6, "Lumen Logistics", "data@lumenlog.example", "Enterprise", 2, "2024-01-22"),
    (7, "Alto Atelier", "hello@altoatelier.example", "SMB", 2, "2024-07-09"),
    (8, "Marek Holm", "marek.holm@email.example", "Consumer", 2, "2024-08-01"),
    (9, "Sable and Finch", "cfo@sablefinch.example", "Enterprise", 2, "2024-02-28"),
    (10, "Kite Mobility", "ops@kitemobility.example", "SMB", 3, "2024-03-18"),
    (11, "Pacific Grain", "bi@pacificgrain.example", "Enterprise", 3, "2024-04-07"),
    (12, "Nori Studio", "team@noristudio.example", "SMB", 3, "2024-09-12"),
    (13, "Asha Raman", "asha.raman@email.example", "Consumer", 3, "2024-10-03"),
    (14, "Sol Mercado", "datos@solmercado.example", "SMB", 4, "2024-05-21"),
    (15, "Andes Mining", "finanzas@andesmining.example", "Enterprise", 4, "2024-06-30"),
    (16, "Lucia Ferreira", "lucia.ferreira@email.example", "Consumer", 4, "2024-11-14"),
]
PRODUCTS = [
    (1, "Cloud Analytics Suite", "Software", 499, 80),
    (2, "Data Pipeline Add-on", "Software", 199, 30),
    (3, "Insight Notebooks", "Software", 79, 10),
    (4, "Forecast API", "Software", 249, 40),
    (5, "Governance Toolkit", "Software", 399, 70),
    (6, "Edge Sensor Kit", "Hardware", 349, 180),
    (7, "Rack Server Node", "Hardware", 2499, 1600),
    (8, "Field Tablet", "Hardware", 699, 420),
    (9, "Legacy Monitor Array", "Hardware", 899, 640),
    (10, "Onboarding Package", "Services", 1500, 400),
    (11, "Priority Support", "Services", 299, 60),
    (12, "Strategy Workshop", "Services", 3500, 900),
]
SEGMENT = {row[0]: row[3] for row in CUSTOMERS}
REGION = {row[0]: row[4] for row in CUSTOMERS}
PRICE = {row[0]: row[3] for row in PRODUCTS}
DISCOUNT = {"Enterprise": 0.08, "SMB": 0.03, "Consumer": 0.0}
def sql_values(rows: list[tuple]) -> str:
    rendered = []
    for row in rows:
        cells = []
        for value in row:
            if isinstance(value, str):
                cells.append("'" + value.replace("'", "''") + "'")
            else:
                cells.append(str(value))
        rendered.append("(" + ", ".join(cells) + ")")
    return ",\n".join(rendered)
def build_orders() -> tuple[list[tuple], list[tuple]]:
    orders: list[tuple] = []
    items: list[tuple] = []
    order_id = 1
    item_id = 1
    software = [1, 2, 3, 4, 5]
    hardware_2025 = [6, 7, 8, 9]
    hardware_2026 = [6, 8, 7]
    services = [10, 11, 12]
    apac = [10, 11, 12, 13]
    everyone = list(range(1, 17))
    enterprise = [1, 2, 6, 9, 11, 15]
    channels = ["Direct", "Online", "Partner"]
    months = [(2025, month) for month in range(1, 13)] + [
        (2026, month) for month in range(1, 12)
    ]
    for index, (year, month) in enumerate(months):
        software_qty = 2 if year == 2026 else 1
        software_orders = 8 if year == 2026 else 3
        hardware_orders = 2 if year == 2026 else 5
        service_orders = 3
        if month == 11:
            software_orders += 2
            hardware_orders += 1
        plans: list[tuple[int, list[tuple[int, int]]]] = []
        for i in range(software_orders):
            if year == 2026 and i % 2 == 0:
                customer_id = apac[i % len(apac)]
            else:
                customer_id = everyone[(index + i) % len(everyone)]
            first = software[(month + i) % len(software)]
            second = software[(month + i + 2) % len(software)]
            plans.append((customer_id, [(first, software_qty), (second, 1)]))
        for i in range(hardware_orders):
            customer_id = enterprise[i % len(enterprise)] if year == 2025 else everyone[(index + i + 3) % 16]
            if year == 2025:
                product_id = hardware_2025[i % len(hardware_2025)]
                quantity = 1 if product_id == 7 else 2
            else:
                product_id = hardware_2026[i % len(hardware_2026)]
                quantity = 1
            plans.append((customer_id, [(product_id, quantity)]))
        if year == 2025:
            plans.append((everyone[month % 16], [(9, 3)]))
        for i in range(service_orders):
            customer_id = enterprise[(month + i) % len(enterprise)]
            plans.append((customer_id, [(services[i % len(services)], 1)]))
        for i, (customer_id, products) in enumerate(plans):
            day = min(28, 2 + (i * 3) % 26)
            if REGION[customer_id] == 4 and i % 4 == 0:
                status = "refunded"
            elif year == 2026 and month == 11 and i % 7 == 0:
                status = "pending"
            else:
                status = "completed"
            orders.append(
                (
                    order_id,
                    customer_id,
                    f"{year:04d}-{month:02d}-{day:02d}",
                    status,
                    channels[(index + i) % 3],
                )
            )
            discount = DISCOUNT[SEGMENT[customer_id]]
            for product_id, quantity in products:
                items.append(
                    (item_id, order_id, product_id, quantity, PRICE[product_id], discount)
                )
                item_id += 1
            order_id += 1
    return orders, items
def main() -> None:
    orders, items = build_orders()
    parts = [
        "-- Deterministic sample sales history from January 2025 through November 2026.",
        "-- Software volume rises in 2026, hardware and the legacy monitor line recede,",
        "-- Asia Pacific takes a larger share of new software orders, and Latin America",
        "-- refunds more often than the other regions.",
        "",
        "INSERT INTO regions (id, name, country) VALUES",
        sql_values(REGIONS) + ";",
        "",
        "INSERT INTO customers (id, name, email, segment, region_id, created_at) VALUES",
        sql_values(CUSTOMERS) + ";",
        "",
        "INSERT INTO products (id, name, category, unit_price, cost) VALUES",
        sql_values(PRODUCTS) + ";",
        "",
        "INSERT INTO orders (id, customer_id, order_date, status, channel) VALUES",
        sql_values(orders) + ";",
        "",
        "INSERT INTO order_items (id, order_id, product_id, quantity, unit_price, discount) VALUES",
        sql_values(items) + ";",
        "",
    ]
    destination = Path(__file__).with_name("sample_data.sql")
    destination.write_text("\n".join(parts), encoding="utf-8")
    print(f"wrote {destination} orders={len(orders)} items={len(items)}")
if __name__ == "__main__":
    main()