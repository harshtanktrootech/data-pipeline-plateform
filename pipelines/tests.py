import pytest
from django.db.utils import IntegrityError
from pipelines.models import Pipeline
from pipelines.services import (
    schedule_pipeline_cron,
    get_pipeline_schedule,
    toggle_pipeline_schedule,
    delete_pipeline_cron,
)


# 1. Model Creation & Defaults

def test_pipeline_create(sample_pipeline, admin_user):
    """Verify pipeline defaults, owner relation, and auto-generated table_name."""
    assert sample_pipeline.name == "Sales Analytics Pipeline"
    assert sample_pipeline.status == "active"
    assert sample_pipeline.created_by == admin_user
    assert str(sample_pipeline) == "Sales Analytics Pipeline"
    assert sample_pipeline.table_name == "sales_analytics_pipeline_data"


# 2. Unique Name Constraint

@pytest.mark.django_db
def test_duplicate_name_error(admin_user):
    """Creating two pipelines with the same name raises IntegrityError."""
    Pipeline.objects.create(name="HR Payroll", created_by=admin_user)

    with pytest.raises(IntegrityError):
        Pipeline.objects.create(name="HR Payroll", created_by=admin_user)


# 3. Auto Table Name Generation (Parametrized)

@pytest.mark.django_db
@pytest.mark.parametrize(
    "raw_name, expected_table_name",
    [
        ("Customer Data 2026", "customer_data_2026_data"),
        ("Healthcare & Medical Records!", "healthcare_medical_records_data"),
        ("  Leading and Trailing Spaces  ", "leading_and_trailing_spaces_data"),
        ("crm_leads_v2", "crm_leads_v2_data"),
    ],
)
def test_auto_table_name(admin_user, raw_name, expected_table_name):
    """Verify table_name sanitization across various pipeline names."""
    pipeline = Pipeline.objects.create(name=raw_name, created_by=admin_user)
    assert pipeline.table_name == expected_table_name


# 4. Celery Beat Cron Scheduling Services

def test_schedule_pipeline_cron(sample_pipeline):
    """Creates a PeriodicTask and CrontabSchedule in the DB for the pipeline."""
    task = schedule_pipeline_cron(sample_pipeline, minute="30", hour="9")

    assert task.name == f"pipeline_cron_run_{sample_pipeline.id}"
    assert task.enabled is True
    assert task.crontab.minute == "30"
    assert task.crontab.hour == "9"
    assert get_pipeline_schedule(sample_pipeline.id) == task


def test_toggle_pipeline_schedule(sample_pipeline):
    """Pause and resume toggles the PeriodicTask enabled flag."""
    schedule_pipeline_cron(sample_pipeline)

    toggle_pipeline_schedule(sample_pipeline.id, enabled=False)
    assert get_pipeline_schedule(sample_pipeline.id).enabled is False

    toggle_pipeline_schedule(sample_pipeline.id, enabled=True)
    assert get_pipeline_schedule(sample_pipeline.id).enabled is True


def test_delete_pipeline_cron(sample_pipeline):
    """Deleting a cron removes the PeriodicTask from the DB."""
    schedule_pipeline_cron(sample_pipeline)
    assert get_pipeline_schedule(sample_pipeline.id) is not None

    delete_pipeline_cron(sample_pipeline.id)
    assert get_pipeline_schedule(sample_pipeline.id) is None
