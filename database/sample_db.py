"""Create a realistic sample SQLite analytics database and sample CSV/Excel files."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Tuple

import pandas as pd


def ensure_sample_database(db_path: Path) -> Path:
    """Create the sample e-commerce analytics SQLite database if missing or empty."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    if db_path.exists() and db_path.stat().st_size > 0:
        conn = sqlite3.connect(db_path)
        try:
            tables = {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            if {"regions", "customers", "products", "orders", "order_items"}.issubset(tables):
                return db_path
        finally:
            conn.close()

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        cur = conn.cursor()

        cur.executescript(
            """
            DROP TABLE IF EXISTS order_items;
            DROP TABLE IF EXISTS orders;
            DROP TABLE IF EXISTS products;
            DROP TABLE IF EXISTS customers;
            DROP TABLE IF EXISTS regions;

            CREATE TABLE regions (
                region_id INTEGER PRIMARY KEY,
                region_name TEXT NOT NULL,
                country TEXT NOT NULL,
                manager_name TEXT NOT NULL
            );

            CREATE TABLE customers (
                customer_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                segment TEXT NOT NULL,
                region_id INTEGER NOT NULL,
                signup_date TEXT NOT NULL,
                loyalty_points INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (region_id) REFERENCES regions(region_id)
            );

            CREATE TABLE products (
                product_id INTEGER PRIMARY KEY,
                sku TEXT NOT NULL UNIQUE,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL,
                unit_price REAL NOT NULL,
                cost_price REAL NOT NULL,
                stock_qty INTEGER NOT NULL
            );

            CREATE TABLE orders (
                order_id INTEGER PRIMARY KEY,
                customer_id INTEGER NOT NULL,
                order_date TEXT NOT NULL,
                status TEXT NOT NULL,
                shipping_cost REAL NOT NULL DEFAULT 0.0,
                discount_amount REAL NOT NULL DEFAULT 0.0,
                payment_method TEXT NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
            );

            CREATE TABLE order_items (
                order_item_id INTEGER PRIMARY KEY,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                line_total REAL NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(order_id),
                FOREIGN KEY (product_id) REFERENCES products(product_id)
            );
            """
        )

        regions = [
            (1, "North America", "USA", "Elena Vance"),
            (2, "Europe West", "Germany", "Lukas Weber"),
            (3, "Asia Pacific", "Singapore", "Mei Lin"),
            (4, "South Asia", "India", "Arjun Mehta"),
        ]
        cur.executemany("INSERT INTO regions VALUES (?, ?, ?, ?)", regions)

        customers = [
            (1, "Aarav Sharma", "aarav.sharma@example.com", "Enterprise", 4, "2024-01-12", 4200),
            (2, "Sophia Miller", "sophia.miller@example.com", "SMB", 1, "2024-02-08", 1850),
            (3, "Liam O'Connor", "liam.oconnor@example.com", "Enterprise", 2, "2024-03-19", 5100),
            (4, "Chloe Tan", "chloe.tan@example.com", "Consumer", 3, "2024-04-04", 920),
            (5, "Noah Williams", "noah.w@example.com", "Enterprise", 1, "2024-05-15", 6400),
            (6, "Ananya Iyer", "ananya.iyer@example.com", "SMB", 4, "2024-06-21", 2300),
            (7, "Jonas Becker", "jonas.becker@example.com", "Consumer", 2, "2024-07-09", 680),
            (8, "Maya Patel", "maya.patel@example.com", "Enterprise", 4, "2024-08-14", 4950),
            (9, "Ethan Brooks", "ethan.brooks@example.com", "SMB", 1, "2024-09-03", 1540),
            (10, "Hana Sato", "hana.sato@example.com", "Enterprise", 3, "2024-10-11", 5800),
        ]
        cur.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?)", customers)

        products = [
            (101, "SKU-CLD-01", "Cloud Analytics Suite", "Software", 499.00, 120.00, 999),
            (102, "SKU-AI-02", "AI SQL Copilot Pro", "Software", 299.00, 75.00, 999),
            (103, "SKU-HW-03", "Edge Gateway Hub", "Hardware", 650.00, 410.00, 45),
            (104, "SKU-HW-04", "Smart IoT Sensor Pack", "Hardware", 180.00, 95.00, 140),
            (105, "SKU-SEC-05", "ZeroTrust Vault License", "Security", 399.00, 90.00, 999),
            (106, "SKU-SEC-06", "Compliance Audit Kit", "Security", 249.00, 60.00, 999),
            (107, "SKU-SRV-07", "Enterprise Onboarding", "Services", 1200.00, 500.00, 50),
            (108, "SKU-SRV-08", "24x7 Priority Support", "Services", 850.00, 310.00, 100),
        ]
        cur.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?, ?)", products)

        orders = [
            (1001, 1, "2026-01-10", "completed", 0.0, 50.0, "wire_transfer"),
            (1002, 2, "2026-01-18", "completed", 25.0, 0.0, "credit_card"),
            (1003, 3, "2026-02-05", "completed", 0.0, 100.0, "wire_transfer"),
            (1004, 4, "2026-02-14", "completed", 15.0, 0.0, "upi"),
            (1005, 5, "2026-03-02", "completed", 0.0, 150.0, "credit_card"),
            (1006, 6, "2026-03-19", "completed", 20.0, 25.0, "upi"),
            (1007, 7, "2026-04-07", "cancelled", 15.0, 0.0, "credit_card"),
            (1008, 8, "2026-04-22", "completed", 0.0, 80.0, "wire_transfer"),
            (1009, 9, "2026-05-11", "completed", 30.0, 0.0, "credit_card"),
            (1010, 10, "2026-05-28", "completed", 0.0, 120.0, "wire_transfer"),
            (1011, 1, "2026-06-09", "completed", 0.0, 40.0, "wire_transfer"),
            (1012, 5, "2026-06-21", "processing", 25.0, 0.0, "credit_card"),
            (1013, 3, "2026-07-04", "completed", 0.0, 60.0, "wire_transfer"),
            (1014, 8, "2026-07-18", "completed", 20.0, 0.0, "upi"),
            (1015, 10, "2026-08-03", "completed", 0.0, 100.0, "credit_card"),
        ]
        cur.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?)", orders)

        order_items = [
            (1, 1001, 101, 2, 499.00, 998.00),
            (2, 1001, 107, 1, 1200.00, 1200.00),
            (3, 1002, 102, 3, 299.00, 897.00),
            (4, 1002, 104, 2, 180.00, 360.00),
            (5, 1003, 103, 2, 650.00, 1300.00),
            (6, 1003, 105, 3, 399.00, 1197.00),
            (7, 1004, 102, 1, 299.00, 299.00),
            (8, 1005, 101, 4, 499.00, 1996.00),
            (9, 1005, 108, 1, 850.00, 850.00),
            (10, 1006, 104, 3, 180.00, 540.00),
            (11, 1006, 106, 2, 249.00, 498.00),
            (12, 1007, 104, 1, 180.00, 180.00),
            (13, 1008, 105, 2, 399.00, 798.00),
            (14, 1008, 107, 1, 1200.00, 1200.00),
            (15, 1009, 102, 2, 299.00, 598.00),
            (16, 1010, 101, 3, 499.00, 1497.00),
            (17, 1010, 103, 1, 650.00, 650.00),
            (18, 1011, 105, 2, 399.00, 798.00),
            (19, 1011, 108, 1, 850.00, 850.00),
            (20, 1012, 103, 1, 650.00, 650.00),
            (21, 1013, 101, 2, 499.00, 998.00),
            (22, 1013, 106, 2, 249.00, 498.00),
            (23, 1014, 102, 4, 299.00, 1196.00),
            (24, 1015, 107, 1, 1200.00, 1200.00),
            (25, 1015, 108, 2, 850.00, 1700.00),
        ]
        cur.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?, ?)", order_items)

        conn.commit()
    finally:
        conn.close()

    return db_path


def ensure_sample_data_files(sample_dir: Path) -> Tuple[Path, Path]:
    """Create sample CSV and Excel datasets for Filesystem MCP Server testing."""
    sample_dir = Path(sample_dir)
    sample_dir.mkdir(parents=True, exist_ok=True)

    csv_path = sample_dir / "quarterly_sales_metrics.csv"
    if not csv_path.exists():
        df_csv = pd.DataFrame(
            [
                {"quarter": "2026-Q1", "region": "North America", "category": "Software", "revenue": 48500, "units_sold": 142, "churn_rate": 2.1},
                {"quarter": "2026-Q1", "region": "Europe West", "category": "Security", "revenue": 31200, "units_sold": 89, "churn_rate": 1.8},
                {"quarter": "2026-Q1", "region": "South Asia", "category": "Software", "revenue": 36900, "units_sold": 115, "churn_rate": 1.5},
                {"quarter": "2026-Q2", "region": "North America", "category": "Services", "revenue": 54100, "units_sold": 68, "churn_rate": 1.9},
                {"quarter": "2026-Q2", "region": "Asia Pacific", "category": "Hardware", "revenue": 29400, "units_sold": 74, "churn_rate": 2.4},
                {"quarter": "2026-Q2", "region": "South Asia", "category": "Services", "revenue": 41800, "units_sold": 55, "churn_rate": 1.3},
            ]
        )
        df_csv.to_csv(csv_path, index=False)

    xlsx_path = sample_dir / "regional_targets.xlsx"
    if not xlsx_path.exists():
        df_targets = pd.DataFrame(
            [
                {"region_name": "North America", "annual_target_usd": 180000, "headcount": 24, "priority_tier": "Tier 1"},
                {"region_name": "Europe West", "annual_target_usd": 140000, "headcount": 18, "priority_tier": "Tier 1"},
                {"region_name": "Asia Pacific", "annual_target_usd": 125000, "headcount": 15, "priority_tier": "Tier 2"},
                {"region_name": "South Asia", "annual_target_usd": 155000, "headcount": 22, "priority_tier": "Tier 1"},
            ]
        )
        df_budgets = pd.DataFrame(
            [
                {"department": "Engineering", "q1_budget": 95000, "q2_budget": 102000},
                {"department": "Sales", "q1_budget": 78000, "q2_budget": 84000},
                {"department": "Customer Success", "q1_budget": 42000, "q2_budget": 47000},
            ]
        )
        with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
            df_targets.to_excel(writer, sheet_name="Regional_Targets", index=False)
            df_budgets.to_excel(writer, sheet_name="Department_Budgets", index=False)

    return csv_path, xlsx_path
