import pandas as pd


NULL_MARKERS = {"", "nan", "none", "null", "n/a"}


def clean_column_name(col_name: str) -> str:
    """
    Standardize a CSV header into lowercase snake_case.
    Example: ' Customer Name # ' -> 'customer_name'
    """
    clean = str(col_name).strip().lower()
    clean = clean.replace(" ", "_").replace("-", "_")
    clean = "".join(c for c in clean if c.isalnum() or c == "_")
    return clean or "column"


def _normalize_cell(val):
    """Strip whitespace and convert empty/null-like strings to None."""
    if pd.isna(val) or val is None:
        return None
    str_val = str(val).strip()
    return None if str_val.lower() in NULL_MARKERS else str_val


def transform_data(df: pd.DataFrame):
    """
    Step 2: TRANSFORM (Model-Independent)
    1. Standardizes column names to lowercase snake_case.
    2. Drops completely empty rows.
    3. Strips whitespace and normalizes null markers to None.
    Schema and field validation is handled by the target Django model on Load.
    """
    if df is None:
        raise ValueError("Data Validation Error: Input dataset is None.")

    if df.empty:
        return [], []

    df = df.copy()
    df.columns = [clean_column_name(col) for col in df.columns]
    df = df.dropna(how="all")

    valid_records = []
    for idx, row in df.iterrows():
        line_num = idx if (isinstance(idx, int) and idx > 0) else (idx + 2 if isinstance(idx, int) else 0)
        cleaned_row = {col: _normalize_cell(val) for col, val in row.items()}

        if all(val is None for val in cleaned_row.values()):
            continue

        valid_records.append({
            "row_number": line_num,
            "data": cleaned_row,
        })

    return valid_records, []
