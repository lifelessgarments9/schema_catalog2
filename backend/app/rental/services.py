from datetime import date
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404

from app.catalog.models import Device
from app.rental.models import Cart, CartItem, RentalRequest, RentalRequestItem

class RentalRequestService:

    @staticmethod
    def get_requests(user):
        qs = RentalRequest.objects.prefetch_related("items", "items__device").exclude(status="hidden").order_by("-created_at")
        return qs.all() if user.is_staff else qs.filter(student=user)

    @staticmethod
    @transaction.atomic
    def create(student, data):
        data = data.copy()
        items_data = data.pop("items")

        rental = RentalRequest.objects.create(
            student=student,
            **data
        )

        RentalRequestItem.objects.bulk_create([
            RentalRequestItem(
                request=rental,
                device=item["device"],
                quantity=item["quantity"],
                return_date=item["return_date"],
            )
            for item in items_data
        ])

        CartService.clear(student.id)

        return rental

    @staticmethod
    @transaction.atomic
    def approve(request_id):
        return RentalRequestService._transition(
            request_id, "pending", "approved", "Заявка уже обработана.", issue_date=date.today()
        )

    @staticmethod
    @transaction.atomic
    def delete(request_id):
        RentalRequestService._transition(
            request_id, "pending", "hidden", "Можно скрыть только заявку, ожидающую подтверждения."
        )

    @staticmethod
    @transaction.atomic
    def return_devices(request_id):
        return RentalRequestService._transition(
            request_id, "approved", "returned", "Вернуть можно только подтвержденную заявку."
        )

    @staticmethod
    def _transition(request_id, expected, target, error, **fields):
        # Claim the transition before reading stock, including on SQLite.
        requests = RentalRequest.objects.filter(pk=request_id)
        if not requests.filter(status=expected).update(status=target, **fields):
            if not requests.exists():
                raise RentalRequest.DoesNotExist
            raise ValueError(error)

        rental = requests.get()
        if target == "hidden":
            return rental

        totals = rental.items.values("device_id").annotate(total=Sum("quantity"))
        quantities = {row["device_id"]: row["total"] for row in totals}
        if not quantities or any(q <= 0 for q in quantities.values()):
            raise ValueError("В заявке нет корректного количества устройств.")

        devices = list(
            Device.objects.select_for_update().filter(pk__in=quantities.keys())
            .only("name", "quantity_storage", "quantity_rented").order_by("pk")
        )
        for device in devices:
            amount = quantities[device.pk]
            delta = amount if target == "approved" else -amount
            if device.quantity_storage < delta:
                raise ValueError(
                    f"Недостаточно «{device.name}» на складе. "
                    f"Доступно: {device.quantity_storage}, требуется: {amount}."
                )
            if device.quantity_rented + delta < 0:
                raise ValueError(f"Количество возврата «{device.name}» превышает выданное.")
            device.quantity_storage -= delta
            device.quantity_rented += delta
            device.is_available = device.quantity_storage > 0

        Device.objects.bulk_update(devices, ["quantity_storage", "quantity_rented", "is_available"])
        return rental


class CartService:

    @staticmethod
    def _get_or_create_cart(user_id: int) -> Cart:
        cart, _ = Cart.objects.get_or_create(user_id=user_id)
        return cart

    @staticmethod
    def get(user_id: int):
        cart = CartService._get_or_create_cart(user_id)
        return Device.objects.filter(cartitem__cart=cart).select_related("category").defer("embedding", "doc_text")

    @staticmethod
    def add(user_id: int, device_id: int):
        get_object_or_404(Device.objects.only("pk"), pk=device_id)
        cart = CartService._get_or_create_cart(user_id)
        CartItem.objects.get_or_create(cart=cart, device_id=device_id)
        return CartService.get(user_id)

    @staticmethod
    def remove(user_id: int, device_id: int):
        cart = CartService._get_or_create_cart(user_id)
        CartItem.objects.filter(cart=cart, device_id=device_id).delete()
        return CartService.get(user_id)

    @staticmethod
    def clear(user_id: int):
        cart = CartService._get_or_create_cart(user_id)
        cart.items.all().delete()

