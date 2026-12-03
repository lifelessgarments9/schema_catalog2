import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0009_device_quantity_equals_storage_plus_rented"),
    ]

    operations = [
        migrations.CreateModel(
            name="DeviceImportRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("source_workbook", models.CharField(max_length=255)),
                ("source_sheet", models.CharField(max_length=255)),
                ("source_id", models.CharField(max_length=100)),
                ("device", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to="catalog.device")),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("source_workbook", "source_sheet", "source_id"),
                        name="unique_inventory_device_source",
                    ),
                ],
            },
        ),
    ]
