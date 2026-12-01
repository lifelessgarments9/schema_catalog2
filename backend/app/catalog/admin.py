import json
from django.contrib import admin
from django import forms
from .models import Category, Device, Specification

class SpecificationInline(admin.TabularInline):
    model = Specification
    extra = 1
    fields = ["name"]

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name']
    search_fields = ['name']
    inlines = [SpecificationInline]

@admin.register(Specification)
class SpecificationAdmin(admin.ModelAdmin):
    list_display = ['name', 'category']
    list_filter = ['category']
    search_fields = ['name', 'category__name']

class DeviceAdminForm(forms.ModelForm):
    class Meta:
        model = Device
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        current = self.instance.specifications or {}
        if isinstance(current, str):
            try:
                current = json.loads(current)
            except (TypeError, ValueError):
                current = {}

        self.spec_fields_by_category = {}
        for spec in Specification.objects.select_related("category").all():
            field_name = f"spec__{spec.pk}"
            self.fields[field_name] = forms.CharField(
                label=spec.name,
                required=False,
                initial=(
                    current.get(spec.name, "")
                    if self.instance.category_id == spec.category_id
                    else ""
                ),
                widget=forms.TextInput(attrs={
                    "data-specification-field": "true",
                    "data-category-id": str(spec.category_id),
                }),
            )
            self.spec_fields_by_category.setdefault(spec.category_id, []).append(
                (field_name, spec.name)
            )

        if "specifications" in self.fields:
            self.fields["specifications"].required = False
            self.fields["specifications"].widget = forms.HiddenInput()

    def save(self, commit=True):
        category = self.cleaned_data.get("category")
        self.instance.specifications = {
            spec_name: self.cleaned_data.get(field_name, "")
            for field_name, spec_name in self.spec_fields_by_category.get(
                category.pk if category else None,
                [],
            )
        }
        return super().save(commit=commit)

@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    form = DeviceAdminForm
    list_display = ['name', 'category', 'manufacturer', 'quantity', 'quantity_storage', 'quantity_rented', 'is_available']
    list_filter = ['category', 'is_available', 'manufacturer']
    search_fields = ['name', 'description', 'manufacturer']
    readonly_fields = ['embedding', 'quantity', 'quantity_rented']

    class Media:
        js = ('catalog/admin_device_specifications.js',)

    def get_form(self, request, obj=None, change=False, **kwargs):
        kwargs['fields'] = [
            'name', 'description', 'category',
            'specifications',
            'image', 'documentation', 'doc_text',
            'quantity', 'quantity_storage', 'quantity_rented', 'is_available', 'manufacturer',
            'embedding',
        ]
        return super().get_form(request, obj, change, **kwargs)

    def get_fieldsets(self, request, obj=None):
        spec_fields = [
            f"spec__{spec.pk}" for spec in Specification.objects.all()
        ]

        return (
            ('Основное', {'fields': ('name', 'description', 'category')}),
            ('Характеристики', {
                'fields': ('specifications', *spec_fields),
                'description': 'Выберите категорию, чтобы увидеть её характеристики.',
            }),
            ('Файлы', {'fields': ('image', 'documentation', 'doc_text')}),
            ('Склад', {'fields': ('quantity', 'quantity_storage', 'quantity_rented', 'is_available', 'manufacturer')}),
            ('Эмбеддинг', {'fields': ('embedding',), 'classes': ('collapse',)}),
        )