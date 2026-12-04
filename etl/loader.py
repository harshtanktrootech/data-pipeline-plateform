from django.core.exceptions import ValidationError
from django.db import transaction
from pipelines.models import Employee, EmployeeDailyAttendance, Product, Crm


TARGET_MODELS = {
    "employees": Employee,
    "products": Product,
    "crm": Crm,
    "employee_daily_attendance": EmployeeDailyAttendance,
}

# Maps each table to (unique_lookup_field, required_columns)
TABLE_CONFIG = {
    "employees": ("emp_id", ("emp_id", "name", "age", "department", "salary")),
    "products": ("product_id", ("product_id", "product_name", "category", "price", "stock")),
    "crm": ("customer_id", ("customer_id", "customer_name", "email", "phone", "company", "lead_status", "sales_rep", "created_date")),
    "employee_daily_attendance": (None, ("emp_id", "date", "attendance")),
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


def _save_record(obj, is_new: bool, changed: bool, line_num: int, row_data: dict, result: dict):
    """Save a validated record if new or changed and update result counters."""
    if is_new:
        obj.save()
        result["records_added"] += 1
        result["success_rows"].append({"row_number": line_num, "data": row_data, "action": "added"})
    elif changed:
        obj.save()
        result["records_updated"] += 1
        result["success_rows"].append({"row_number": line_num, "data": row_data, "action": "updated"})
    else:
        result["records_unchanged"] += 1


def _parse_attendance_value(raw_att) -> bool:
    """Allow only boolean values ('true' or 'false') for attendance."""
    if isinstance(raw_att, bool):
        return raw_att
    text = str(raw_att).strip().lower() if raw_att is not None else ""
    if text == "true":
        return True
    if text == "false":
        return False
    raise ValidationError({"attendance": "Only 'true' or 'false' is allowed."})


def _upsert_attendance(emp_id: str, raw_date, raw_att, line_num: int, row_data: dict, result: dict, execution=None):
    """Validate via model.full_clean() and save one attendance row."""
    obj = EmployeeDailyAttendance.objects.filter(employee_id=emp_id, date=raw_date).first()
    is_new = obj is None
    old_val = None if is_new else obj.attendance

    if is_new:
        obj = EmployeeDailyAttendance(employee_id=emp_id, date=raw_date)

    obj.attendance = _parse_attendance_value(raw_att)
    if execution is not None:
        obj.execution = execution
    obj.full_clean()

    _save_record(obj, is_new, old_val != obj.attendance, line_num, row_data, result)
    return obj.date


def _load_attendance(records: list, result: dict, execution=None) -> dict:
    """Load CSV attendance rows, then auto-mark missing active employees absent."""
    seen_pairs = set()
    dates_loaded = {}

    # Step 1: Save all valid rows from the CSV
    for idx, item in enumerate(records):
        line_num = item.get("row_number", idx + 2)
        row_data = item.get("data", item)
        emp_id = row_data.get("emp_id")
        raw_date = row_data.get("date")
        raw_att = row_data.get("attendance")

        if emp_id and raw_date:
            pair = (emp_id, raw_date)
            if pair in seen_pairs:
                result["failed_rows"].append({
                    "row_number": line_num,
                    "data": row_data,
                    "error": f"Duplicate '{emp_id}' on '{raw_date}' in CSV.",
                })
                continue
            seen_pairs.add(pair)

        try:
            with transaction.atomic():
                att_date = _upsert_attendance(emp_id, raw_date, raw_att, line_num, row_data, result, execution)
                if att_date not in dates_loaded:
                    dates_loaded[att_date] = set()
                dates_loaded[att_date].add(emp_id)
        except Exception as err:
            result["failed_rows"].append({
                "row_number": line_num,
                "data": row_data,
                "error": _get_error_message(err),
            })

    # Step 2: Mark active employees who were missing from the CSV as absent (False)
    if dates_loaded:
        active_employees = Employee.objects.filter(is_active=True)
        for att_date, present_ids in dates_loaded.items():
            with transaction.atomic():
                for emp in active_employees:
                    if emp.emp_id not in present_ids:
                        absent_data = {
                            "emp_id": emp.emp_id,
                            "date": str(att_date),
                            "attendance": False,
                            "auto_absent": True,
                        }
                        _upsert_attendance(emp.emp_id, att_date, False, 0, absent_data, result, execution)

    result["records_failed"] = len(result["failed_rows"])
    return result


def load_data(records: list, table_name: str, execution=None) -> dict:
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

    if table_name == "employee_daily_attendance":
        return _load_attendance(records, result, execution=execution)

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

                new_values = {col: getattr(obj, col) for col in columns}
                _save_record(obj, is_new, new_values != old_values, line_num, row_data, result)
        except Exception as err:
            result["failed_rows"].append({
                "row_number": line_num,
                "data": row_data,
                "error": _get_error_message(err),
            })

    result["records_failed"] = len(result["failed_rows"])
    return result
