import pandas as pd


NULL_MARKERS = {"", "nan", "none", "null", "n/a"}


def clean_column_name(col_name: str) -> str:
    """Convert a CSV header into lowercase snake_case."""
    clean = str(col_name).strip().lower()
    clean = clean.replace(" ", "_").replace("-", "_")
    clean = "".join(c for c in clean if c.isalnum() or c == "_")
    return clean or "column"


def clean_cell(val):
    """Strip whitespace and turn empty or null-like text into None."""
    if pd.isna(val):
        return None
    text = str(val).strip()
    if text.lower() in NULL_MARKERS:
        return None
    return text


def transform_data(df: pd.DataFrame):
    """
    Step 2: TRANSFORM
    Standardizes headers, cleans cell text, and drops completely empty rows.
    """
    if df is None:
        raise ValueError("Data Validation Error: Input dataset is None.")

    if df.empty:
        return [], []

    df = df.copy()
    df.columns = [clean_column_name(col) for col in df.columns]
    row_offset = 2 if isinstance(df.index, pd.RangeIndex) and df.index.start == 0 else 0

    valid_records = []
    for idx, row in df.iterrows():
        cleaned_row = {col: clean_cell(val) for col, val in row.items()}

        if all(val is None for val in cleaned_row.values()):
            continue

        line_num = idx + row_offset if isinstance(idx, int) else 0
        valid_records.append({
            "row_number": line_num,
            "data": cleaned_row,
        })

    return valid_records, []
