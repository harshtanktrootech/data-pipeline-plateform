import pytest
from etl.extractor import extract_data


# 1. File Validation (Missing file or wrong file type -> FileNotFoundError)
def test_extract_missing_or_non_csv_file(tmp_path):
    """Missing paths and non-.csv files raise FileNotFoundError."""
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("name,age\nAlice,25")

    with pytest.raises(FileNotFoundError):
        extract_data("does_not_exist.csv")

    with pytest.raises(FileNotFoundError):
        extract_data(str(txt_file))
 

# 2. Empty CSV & Header-Only CSV (raises ValueError)
def test_extract_empty_file_raises_error(tmp_path):
    """A completely empty CSV raises ValueError."""
    csv_file = tmp_path / "empty.csv"
    csv_file.write_text("")

    with pytest.raises(ValueError, match="is empty"):
        extract_data(str(csv_file))


def test_extract_header_only_raises_error(tmp_path):
    """A CSV with headers but zero data rows raises ValueError."""
    csv_file = tmp_path / "no_rows.csv"
    csv_file.write_text("name,age\n\n")

    with pytest.raises(ValueError, match="has no data rows"):
        extract_data(str(csv_file))


# 3. Valid CSV (Cleans spaces, skips blank lines, keeps line numbers)
def test_extract_valid_csv(tmp_path):
    """Reads valid rows into a DataFrame, skips blank lines, and trims spaces."""
    csv_file = tmp_path / "users.csv"
    csv_file.write_text(
        " name , age \n"
        " Alice , 25 \n"
        "\n"
        " Bob , 30 \n"
    )

    df, failed_rows = extract_data(str(csv_file))

    assert failed_rows == []
    assert len(df) == 2
    assert list(df.index) == [2, 4]  # Line 3 was blank, so skipped
    assert df.loc[2, "name"] == "Alice"
    assert df.loc[4, "age"] == "30"


# 4. Malformed Rows (Wrong column count goes into failed_rows)
def test_extract_captures_malformed_rows(tmp_path):
    """Rows with extra or missing columns are captured in failed_rows with line numbers."""
    csv_file = tmp_path / "mixed.csv"
    csv_file.write_text(
        "name,age\n"
        "Alice,25\n"
        "BrokenRow\n"
    )

    df, failed_rows = extract_data(str(csv_file))

    assert len(df) == 1
    assert len(failed_rows) == 1
    assert failed_rows[0]["row_number"] == 3
    assert "Expected 2 columns, found 1" in failed_rows[0]["error"]

