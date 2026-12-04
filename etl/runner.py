import time
from django.utils import timezone
from etl.extractor import extract_data
from etl.transformer import transform_data
from etl.loader import load_data
from pipelines.models import Pipeline
from executions.models import PipelineExecution
from audit.services import log_action


def run_pipeline(pipeline: Pipeline, triggered_by=None, max_retries=3):
    """
    Main ETL Pipeline Runner:
    Coordinates the 3 stages:
      1. EXTRACT  : Reads CSV file into a DataFrame.
      2. TRANSFORM: Cleans column names and normalizes cell values.
      3. LOAD     : Inserts clean records into PostgreSQL table.

    Also records execution history and audit log in the database.
    """
    start_time = time.time()
    trigger_type = f"Manual ({triggered_by.username})" if triggered_by else "Automated Celery Cron"

    execution = PipelineExecution.objects.create(
        pipeline=pipeline,
        status="RUNNING",
        triggered_by=triggered_by,
    )

    status = "FAILED"
    error_summary = None
    total_extracted = 0
    records_added = 0
    records_updated = 0
    records_failed = 0
    all_failed_rows = []
    success_rows = []

    attempt = 0
    while attempt < max_retries:
        attempt += 1
        try:
            # --------------------------------------------------
            # Step 1: EXTRACT
            # --------------------------------------------------
            raw_data, extract_failed = extract_data(pipeline.source)
            total_extracted = len(raw_data) + len(extract_failed)

            # --------------------------------------------------
            # Step 2: TRANSFORM
            # --------------------------------------------------
            valid_records, transform_failed = transform_data(raw_data)

            # --------------------------------------------------
            # Step 3: LOAD
            # --------------------------------------------------
            if pipeline.table_name == "employee_daily_attendance":
                load_result = load_data(valid_records, table_name=pipeline.table_name, execution=execution)
            else:
                load_result = load_data(valid_records, table_name=pipeline.table_name)

            records_added = load_result["records_added"]
            records_updated = load_result.get("records_updated", 0)
            records_unchanged = load_result.get("records_unchanged", 0)
            success_rows = load_result["success_rows"]
            all_failed_rows = extract_failed + transform_failed + load_result["failed_rows"]
            records_failed = len(all_failed_rows)

            # Determine execution outcome status
            total_valid = records_added + records_updated + records_unchanged
            if records_failed == 0 and total_valid > 0:
                status = "SUCCESS"
            elif records_failed > 0 and total_valid > 0:
                status = "PARTIALLY_FAILED"
            else:
                status = "FAILED"

            if all_failed_rows:
                sample_errors = [f"Row {r['row_number']}: {r['error']}" for r in all_failed_rows[:3]]
                error_summary = "; ".join(sample_errors)

            # Success, exit retry loop
            break

        except Exception as e:
            error_summary = str(e)
            all_failed_rows = [{"row_number": 0, "data": {}, "error": str(e)}]
            records_failed = 1
            status = "FAILED"

            # Do not retry on missing or invalid files
            if isinstance(e, (FileNotFoundError, ValueError)):
                break

            time.sleep(0.5)

    duration = round(time.time() - start_time, 4)
    completed_at = timezone.now()

    error_details = {
        "status": status,
        "total_extracted": total_extracted,
        "records_added": records_added,
        "records_updated": records_updated,
        "records_failed": records_failed,
        "failed_rows": all_failed_rows,
        "success_rows": success_rows,
        "error": error_summary,
    }

    # --------------------------------------------------
    # Step 4: Update Execution History in Database
    # --------------------------------------------------
    total_loaded = records_added + records_updated
    execution.status = status
    execution.records_extracted = total_extracted
    execution.records_processed = total_loaded
    execution.records_loaded = total_loaded
    execution.records_added = records_added
    execution.records_updated = records_updated
    execution.records_failed = records_failed
    execution.duration_seconds = duration
    execution.attempts = attempt
    execution.error_message = error_summary
    execution.error_details = error_details
    execution.completed_at = completed_at
    execution.save()

    # --------------------------------------------------
    # Step 5: Save Audit Log Entry
    # --------------------------------------------------
    details_str = (
        f"Status: {status}, Extracted: {total_extracted}, "
        f"Added: {records_added}, Updated: {records_updated}, "
        f"Failed: {records_failed} rows in {duration}s via {trigger_type}"
    )

    log_action(
        user=triggered_by,
        action="PIPELINE_RUN",
        resource=f"Pipeline '{pipeline.name}' (#{pipeline.id})",
        details=details_str,
        status=status,
        records_added=records_added,
        records_updated=records_updated,
        records_failed=records_failed,
        error_details=error_details,
        execution=execution,
    )

    return {
        "status": status,
        "records_extracted": total_extracted,
        "records_processed": total_loaded,
        "records_loaded": total_loaded,
        "records_added": records_added,
        "records_updated": records_updated,
        "records_failed": records_failed,
        "failed_rows": all_failed_rows,
        "duration_seconds": duration,
        "attempts": attempt,
        "execution_id": execution.id,
        "error": error_summary,
    }

