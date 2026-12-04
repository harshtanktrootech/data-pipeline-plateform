from django.core.exceptions import ValidationError
from django.db import transaction
from pipelines.models import Employee, Product, Crm


TARGET_MODELS = {
    "employees": Employee,
    "products": Product,
    "crm":Crm,
}

# Maps each table to (unique_lookup_field, required_columns)
TABLE_CONFIG = {
    "employees": ("emp_id", ("emp_id", "name", "age", "department", "salary")),
    "products": ("product_id", ("product_id", "product_name", "category", "price", "stock")),
    "crm":("customer_id",("customer_id", "customer_name", "email", "phone", "company", "lead_status", "sales_rep", "created_date")),
}


def _get_error_message(err: Exception) -> str:
    """Return a clean single-line error message from ValidationError or Exception."""
    if isinstance(err, ValidationError):
        if hasattr(err, "message_dict"):
            parts = []
            for field, msgs in err.message_dict.items():
                text = ", ".join(msgs)
                parts.append(text if field == "__all__" else f"{field}: {text}")
            return "; ".join(parts)
        return "; ".join(err.messages)
    return str(err).split("\n")[0].strip()


def load_data(records: list, table_name: str) -> dict:
    """
    Step 3: LOAD
    Validates each row using the Django model (full_clean)
    and inserts/updates records in the pre-defined PostgreSQL table
    only when values are new or actually changed.
    """
    result = {
        "records_added": 0,
        "records_updated": 0,
        "records_unchanged": 0,
        "records_failed": 0,
        "success_rows": [],
        "failed_rows": [],
    }

    model = TARGET_MODELS.get(table_name)
    if model is None:
        raise ValueError(f"Target table '{table_name}' is not a registered pre-defined model.")

    if not records:
        return result

    unique_key, columns = TABLE_CONFIG[table_name]

    first_row = records[0].get("data", records[0])
    missing_cols = [col for col in columns if col not in first_row]
    if missing_cols:
        raise ValueError(f"Missing required column(s): {', '.join(missing_cols)}")

    seen_keys = set()

    for idx, item in enumerate(records):
        line_num = item.get("row_number", idx + 2)
        row_data = item.get("data", item)
        key_val = row_data.get(unique_key)

        if key_val is not None:
            if key_val in seen_keys:
                result["failed_rows"].append({
                    "row_number": line_num,
                    "data": row_data,
                    "error": f"Duplicate {unique_key} '{key_val}' in source file.",
                })
                continue
            seen_keys.add(key_val)

        try:
            with transaction.atomic():
                obj = model.objects.filter(**{unique_key: key_val}).first() if key_val else None
                is_new = obj is None
                old_values = None if is_new else {col: getattr(obj, col) for col in columns}
                if is_new:
                    obj = model()

                for col in columns:
                    setattr(obj, col, row_data.get(col))

                obj.full_clean()

                # Block case-insensitive duplicates across non-key fields (e.g. 'rahul Shah' == 'Rahul Shah')
                dup_filters = {}
                for col in columns:
                    if col == unique_key:
                        continue
                    val = getattr(obj, col)
                    if isinstance(val, str):
                        dup_filters[f"{col}__iexact"] = val
                    else:
                        dup_filters[col] = val

                dup_qs = model.objects.filter(**dup_filters)
                if not is_new:
                    dup_qs = dup_qs.exclude(**{unique_key: key_val})
                if dup_qs.exists():
                    raise ValidationError("Duplicate record already exists (case-insensitive match).")

                if is_new:
                    obj.save()
                    result["records_added"] += 1
                    result["success_rows"].append({
                        "row_number": line_num,
                        "data": row_data,
                        "action": "added",
                    })
                else:
                    new_values = {col: getattr(obj, col) for col in columns}
                    if new_values != old_values:
                        obj.save()
                        result["records_updated"] += 1
                        result["success_rows"].append({
                            "row_number": line_num,
                            "data": row_data,
                            "action": "updated",
                        })
                    else:
                        result["records_unchanged"] += 1
        except Exception as err:
            result["failed_rows"].append({
                "row_number": line_num,
                "data": row_data,
                "error": _get_error_message(err),
            })

    result["records_failed"] = len(result["failed_rows"])
    return result
