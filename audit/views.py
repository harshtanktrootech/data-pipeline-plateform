import re
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404, redirect, render
from rest_framework import viewsets

from accounts.permissions import IsAdmin
from audit.models import AuditLog
from audit.serializers import AuditLogSerializer
from etl.loader import TABLE_CONFIG
from pipelines.models import Pipeline


def is_admin_user(user):
    return user.is_superuser or user.groups.filter(name="Admin").exists()


def format_audit_rows(rows, is_failed=False, expected_headers=None):
    headers = []
    if rows and isinstance(rows[0], dict) and isinstance(rows[0].get("data"), dict):
        data_keys = list(rows[0]["data"].keys())
        if expected_headers:
            headers = [col for col in expected_headers if col in data_keys]
            for col in data_keys:
                if col not in headers:
                    headers.append(col)
        else:
            headers = data_keys

    formatted_rows = []
    for item in rows:
        if not isinstance(item, dict):
            continue

        row_data = item.get("data") or {}
        row = {
            "row_number": item.get("row_number", "-"),
            "cells": [row_data.get(col) for col in headers],
        }

        if is_failed:
            row["error"] = item.get("error", "Error encountered")
        else:
            row["action"] = item.get("action", "added")

        formatted_rows.append(row)

    return headers, formatted_rows


# ── REST API Views ──

class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Admin-only, read-only API for Audit Logs."""
    queryset = AuditLog.objects.select_related("user").all()
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        queryset = super().get_queryset()

        action_param = self.request.query_params.get("action")
        if action_param:
            queryset = queryset.filter(action=action_param.strip().upper())

        user_param = self.request.query_params.get("user")
        if user_param and user_param.isdigit():
            queryset = queryset.filter(user_id=int(user_param))

        return queryset


# ── Frontend HTML Views ──

@login_required(login_url="/login/")
def audit_log_list_page(request):
    """Admin-only page showing audit logs with user and date filters."""
    if not is_admin_user(request.user):
        messages.error(request, "Permission Denied: Only Admins can access Audit Logs.")
        return redirect("pipeline-list-page")

    logs = AuditLog.objects.select_related("user").all()

    user_id = request.GET.get("user", "").strip()
    if user_id == "system":
        logs = logs.filter(user__isnull=True)
    elif user_id.isdigit():
        logs = logs.filter(user_id=int(user_id))

    date_filter = request.GET.get("date", "").strip()
    if date_filter:
        logs = logs.filter(timestamp__date=date_filter)

    return render(
        request,
        "audit/audit_list.html",
        {
            "logs": logs[:100],
            "users": User.objects.all(),
            "total_logs": logs.count(),
            "filters": {
                "user": user_id,
                "date": date_filter,
            },
        },
    )


@login_required(login_url="/login/")
def audit_log_detail_page(request, pk):
    """Admin-only page showing full metrics and row-level details for one Audit Log."""
    if not is_admin_user(request.user):
        messages.error(request, "Permission Denied: Only Admins can access Audit Log details.")
        return redirect("pipeline-list-page")

    log = get_object_or_404(
        AuditLog.objects.select_related("user", "execution", "execution__pipeline"),
        pk=pk,
    )

    pipeline = None
    if log.execution and log.execution.pipeline:
        pipeline = log.execution.pipeline
    elif log.resource:
        match = re.search(r"#(\d+)", log.resource)
        if match:
            pipeline = Pipeline.objects.filter(pk=int(match.group(1))).first()

    expected_headers = None
    if pipeline and pipeline.table_name in TABLE_CONFIG:
        expected_headers = list(TABLE_CONFIG[pipeline.table_name][1])

    status = log.outcome_status
    success_headers, success_rows = format_audit_rows(log.success_rows_list, expected_headers=expected_headers)
    failed_headers, failed_rows = format_audit_rows(log.failed_rows_list, is_failed=True, expected_headers=expected_headers)

    active_tab = "success"
    if failed_rows and (status == "FAILED" or not success_rows):
        active_tab = "failed"

    return render(
        request,
        "audit/audit_detail.html",
        {
            "log": log,
            "pipeline": pipeline,
            "status": status,
            "records_added": log.display_records_added,
            "records_updated": log.records_updated,
            "records_failed": log.records_failed,
            "success_headers": success_headers,
            "failed_headers": failed_headers,
            "success_rows": success_rows,
            "failed_rows": failed_rows,
            "active_tab": active_tab,
        },
    )
