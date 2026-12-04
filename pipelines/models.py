import os
from django.core.exceptions import ValidationError
from django.db import models
from django.conf import settings
from django.contrib.auth.models import User


SOURCE_TABLE_MAP = {
    "data/employees_sample.csv": "employees",
    "data/products_sample.csv": "products",
    "data/crm.csv": "crm",
}

TARGET_TABLE_CHOICES = [
    ("employees", "employees"),
    ("products", "products"),
    ("crm", "crm"),
]


def get_available_data_files():
    """List supported CSV datasets in data/ that map to a pre-defined table."""
    data_dir = os.path.join(settings.BASE_DIR, "data")
    choices = [("", "-- Select Dataset --")]

    if os.path.exists(data_dir):
        for file in sorted(os.listdir(data_dir)):
            file_path = f"data/{file}"
            if file.endswith(".csv") and file_path in SOURCE_TABLE_MAP:
                display_name = file.replace(".csv", "").replace("_", " ").title()
                choices.append((file_path, display_name))
    return choices


class Pipeline(models.Model):

    STATUS_CHOICES = [
        ("active", "Active"),
        ("inactive", "Inactive"),
    ]

    name = models.CharField(
        max_length=100,
        unique=True,
        help_text="Name of the pipeline",
    )

    source = models.CharField(
        max_length=200,
        choices=get_available_data_files,
        blank=True,
        default="",
        help_text="Source CSV dataset file",
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="active",
        help_text="Current pipeline status",
    )

    description = models.TextField(
        blank=True,
        help_text="Optional pipeline notes/description",
    )

    table_name = models.CharField(
        max_length=100,
        choices=TARGET_TABLE_CHOICES,
        default="employees",
        help_text="Pre-defined target database table for this pipeline",
    )

    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="pipelines",
        null=True,
        blank=True,
        help_text="User who created this pipeline",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if self.source in SOURCE_TABLE_MAP:
            self.table_name = SOURCE_TABLE_MAP[self.source]
        elif not self.table_name:
            self.table_name = "employees"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Employee(models.Model):
    """Pre-defined table for the employee sample CSV pipeline."""

    emp_id = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    age = models.PositiveIntegerField()
    department = models.CharField(max_length=50)
    salary = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "employees"
        ordering = ["emp_id"]
        unique_together = ("name", "age", "department", "salary")

    def clean(self):
        if self.age is not None and (self.age < 1 or self.age > 100):
            raise ValidationError({"age": "Age must be between 1 and 100."})
        if self.salary is not None and self.salary < 0:
            raise ValidationError({"salary": "Salary cannot be negative."})

    def __str__(self):
        return f"{self.emp_id} - {self.name}"


class Product(models.Model):
    """Pre-defined table for the product sample CSV pipeline."""

    product_id = models.CharField(max_length=20, unique=True)
    product_name = models.CharField(max_length=100)
    category = models.CharField(max_length=50)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    stock = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "products"
        ordering = ["product_id"]
        unique_together = ("product_name", "category", "price", "stock")

    def clean(self):
        if self.price is not None and self.price <= 0:
            raise ValidationError({"price": "Price must be greater than 0."})

    def __str__(self):
        return f"{self.product_id} - {self.product_name}"


class Crm(models.Model):
    """Pre-defined table for the CRM CSV pipeline."""

    LEAD_STATUS_CHOICES = [
        ("New", "New"),
        ("Contacted", "Contacted"),
        ("Qualified", "Qualified"),
        ("Won", "Won"),
        ("Lost", "Lost"),
    ]

    customer_id = models.CharField(max_length=10, primary_key=True)
    customer_name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=15)
    company = models.CharField(max_length=100)
    lead_status = models.CharField(max_length=50, choices=LEAD_STATUS_CHOICES)
    sales_rep = models.CharField(max_length=50)
    created_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "crm"
        ordering = ["customer_id"]
        unique_together = ("customer_name", "email", "phone", "company", "lead_status", "sales_rep", "created_date")

    def clean(self):
        if self.phone and (not self.phone.isdigit() or len(self.phone) != 10):
            raise ValidationError({"phone": "Phone must be a 10-digit number."})

    def __str__(self):
        return f"{self.customer_id} - {self.customer_name}"