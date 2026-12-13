"""Unit tests for SQL query validation and injection prevention."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from utils.sql_validator import validate_identifier, validate_sql


def test_valid_select_query_gets_default_limit():
    res = validate_sql("SELECT customer_id, full_name FROM customers", read_only=True, max_rows=100)
    assert res.is_valid is True
    assert res.limit_applied is True
    assert res.normalized_sql.endswith("LIMIT 100")


def test_valid_with_cte_query():
    sql = """
    WITH regional_sales AS (
        SELECT customer_id, COUNT(*) AS order_count FROM orders GROUP BY customer_id
    )
    SELECT * FROM regional_sales LIMIT 10;
    """
    res = validate_sql(sql, read_only=True, max_rows=500)
    assert res.is_valid is True
    assert res.limit_applied is False
    assert "WITH regional_sales" in res.normalized_sql


def test_markdown_fence_is_stripped():
    sql = "```sql\nSELECT * FROM products LIMIT 5\n```"
    res = validate_sql(sql, read_only=True)
    assert res.is_valid is True
    assert res.normalized_sql == "SELECT * FROM products LIMIT 5"


def test_blocks_stacked_injection_statements():
    res = validate_sql("SELECT * FROM customers; DROP TABLE customers;", read_only=True)
    assert res.is_valid is False
    assert "Multiple SQL statements" in res.reason


def test_blocks_dml_and_ddl_in_read_only_mode():
    for bad_sql in [
        "DROP TABLE orders",
        "DELETE FROM customers WHERE customer_id = 1",
        "UPDATE products SET unit_price = 0",
        "INSERT INTO regions VALUES (99, 'X', 'Y', 'Z')",
        "ALTER TABLE orders ADD COLUMN hack TEXT",
        "PRAGMA writable_schema = ON",
        "ATTACH DATABASE 'evil.db' AS evil",
    ]:
        res = validate_sql(bad_sql, read_only=True)
        assert res.is_valid is False, f"Should have blocked: {bad_sql}"


def test_blocks_dangerous_patterns():
    for bad_sql in [
        "SELECT * FROM customers INTO OUTFILE '/tmp/dump.txt'",
        "SELECT LOAD_FILE('/etc/passwd')",
        "SELECT SLEEP(10)",
    ]:
        res = validate_sql(bad_sql, read_only=True)
        assert res.is_valid is False, f"Should have blocked: {bad_sql}"


def test_allows_keywords_inside_string_literals():
    res = validate_sql("SELECT * FROM orders WHERE status = 'delete_pending' LIMIT 5", read_only=True)
    assert res.is_valid is True


def test_identifier_validation():
    assert validate_identifier("order_items") == "order_items"
    try:
        validate_identifier("orders; DROP TABLE orders")
        assert False, "Expected ValueError"
    except ValueError:
        pass
