from django import forms
from django.contrib import admin
from pipelines.models import Employee, EmployeeDailyAttendance, Pipeline, Product, Crm, get_available_data_files


class PipelineAdminForm(forms.ModelForm):
    source = forms.ChoiceField(
        choices=get_available_data_files,
        required=True,
        help_text="Please select a valid dataset file from the dropdown.",
    )

    class Meta:
        model = Pipeline
        fields = "__all__"

    def clean_source(self):
        source = self.cleaned_data.get("source")
        if not source:
            raise forms.ValidationError("Please select a valid dataset file from the dropdown.")
        return source


@admin.register(Pipeline)
class PipelineAdmin(admin.ModelAdmin):
    form = PipelineAdminForm
    list_display = (
        "id",
        "name",
        "source",
        "status",
        "table_name",
        "created_by",
        "created_at",
    )
    list_filter = (
        "status",
        "created_by",
        "created_at",
    )
    search_fields = (
        "name",
        "source",
        "table_name",
        "description",
    )
    readonly_fields = ("table_name",)
    fields = (
        "name",
        "source",
        "status",
        "description",
        "table_name",
        "created_by",
    )

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        if "created_by" not in initial:
            initial["created_by"] = request.user
        return initial

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("emp_id", "name", "age", "department", "salary", "is_active", "created_at", "updated_at")
    list_editable = ("is_active",)
    search_fields = ("emp_id", "name", "department")
    list_filter = ("department", "is_active")


@admin.register(EmployeeDailyAttendance)
class EmployeeDailyAttendanceAdmin(admin.ModelAdmin):
    list_display = ("id", "employee", "date", "attendance", "created_at", "updated_at")
    list_editable = ("attendance",)
    search_fields = ("employee__emp_id", "employee__name")
    list_filter = ("date", "attendance")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("product_id", "product_name", "category", "price", "stock", "updated_at")
    search_fields = ("product_id", "product_name", "category")
    list_filter = ("category",)

@admin.register(Crm)
class CrmAdmin(admin.ModelAdmin):
    list_display = ("customer_id", "customer_name", "email", "phone", "company", "lead_status", "sales_rep", "created_date")
    search_fields = ("customer_id", "customer_name", "email", "phone", "company", "lead_status", "sales_rep")
    list_filter = ("lead_status",)