import pytest
from django.db import connection
from etl.loader import clean_identifier, load_data


# 1. Pure Function: clean_identifier (Zero DB needed)
@pytest.mark.parametrize(
    "raw_name, expected",
    [
        ("Students Data", "students_data"),
        ("  User--Email!!  ", "user_email"),
        ("Sales_2026", "sales_2026"),
        ("###", "data_table"),
        ("", "data_table"),
    ],
)
def test_clean_identifier(raw_name, expected):
    """Sanitizes table and column names into safe lowercase SQL identifiers."""
    assert clean_identifier(raw_name) == expected


# 2. Guard Cases: Empty records or missing table name
def test_load_data_empty_inputs():
    """Empty records, missing table_name, or non-dict items return zero counts."""
    expected = {
        "records_added": 0,
        "records_failed": 0,
        "success_rows": [],
        "failed_rows": [],
    }

    assert load_data([], "my_table") == expected
    assert load_data([{"name": "Alice"}], "") == expected
    assert load_data(["not_a_dict"], "my_table") == expected


# 3. Loading Transformer Output ({"row_number": ..., "data": ...})
@pytest.mark.django_db
def test_load_data_creates_table_and_inserts_rows():
    """Creates the target SQL table and inserts cleaned transformer records."""
    records = [
        {"row_number": 2, "data": {"Full Name": "Alice", "Age": "25"}},
        {"row_number": 4, "data": {"Full Name": "Bob", "Age": "30"}},
    ]

    result = load_data(records, table_name="Test Users!")

    assert result["records_added"] == 2
    assert result["records_failed"] == 0
    assert result["success_rows"][0]["row_number"] == 2
    assert result["success_rows"][0]["action"] == "added"

    # Verify rows were actually written to the sanitized table "test_users"
    with connection.cursor() as cursor:
        cursor.execute('SELECT "full_name", "age" FROM "test_users" ORDER BY "full_name";')
        rows = cursor.fetchall()

    assert rows == [("Alice", "25"), ("Bob", "30")]


# 4. Loading Plain Dicts (Without "data" wrapper)
@pytest.mark.django_db
def test_load_data_accepts_plain_dicts():
    """Plain dict records auto-assign row_number starting at 2."""
    records = [{"city": "Mumbai"}, {"city": "Pune"}]

    result = load_data(records, table_name="cities_test")

    assert result["records_added"] == 2
    assert result["success_rows"][0]["row_number"] == 2
    assert result["success_rows"][1]["row_number"] == 3


# 5. Row-Level Error Isolation (Bad row fails, valid row still loads)
@pytest.mark.django_db
def test_load_data_captures_row_error_without_stopping():
    """A failing row goes into failed_rows while valid rows still succeed."""
    records = [
        {"row_number": 2, "data": {"name": "Alice"}},
        {"row_number": 3, "data": {"name": object()}},  # Unadaptable object triggers DB error
        {"row_number": 4, "data": {"name": "Bob"}},
    ]

    result = load_data(records, table_name="partial_load_test")

    assert result["records_added"] == 2
    assert result["records_failed"] == 1
    assert result["failed_rows"][0]["row_number"] == 3
    assert result["failed_rows"][0]["error"] != ""
