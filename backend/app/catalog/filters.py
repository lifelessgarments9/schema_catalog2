import json

from rest_framework import serializers

from django.db.models import QuerySet


class DeviceFilter:

    def __init__(self, queryset: QuerySet, params: dict):
        self.queryset = queryset
        self.params = params

    def apply(self) -> QuerySet | list:
        qs = self.queryset

        category = self.params.get("category")
        if category: qs = qs.filter(category_id=serializers.IntegerField(min_value=1).run_validation(category))

        manufacturer = self.params.get("manufacturer")
        if manufacturer: qs = qs.filter(manufacturer__icontains=manufacturer)

        if "is_available" in self.params:
            flag = self.params["is_available"].lower() == "true"
            qs = qs.filter(is_available=flag)

        min_qty=self.params.get("min_storage_quantity")
        if min_qty: qs = qs.filter(quantity_storage__gte=serializers.IntegerField(min_value=0).run_validation(min_qty))

        search = self.params.get("search")
        if search:
            folded_search = search.casefold()
            return [
                device
                for device in qs
                if any(
                    folded_search in value.casefold()
                    for value in (
                        device.name,
                        device.description,
                        json.dumps(device.specifications, ensure_ascii=False),
                    )
                )
            ]
        return qs
