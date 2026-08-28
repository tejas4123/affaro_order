from django.db import transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.orders.models import Order, OrderItem
from apps.orders.serializers import OrderCreateSerializer, OrderListSerializer
from apps.stores.models import Store, Inventory
from django.db.models import Count
from rest_framework.generics import ListAPIView
from apps.orders.tasks import send_order_confirmation


class OrderCreateView(APIView):

    def post(self, request):
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        store_id = serializer.validated_data["store_id"]
        items = serializer.validated_data["items"]

        try:
            store = Store.objects.get(id=store_id)
        except Store.DoesNotExist:
            return Response(
                {"detail": "Store not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        with transaction.atomic():

            product_ids = [
                item["product_id"]
                for item in items
            ]

            # Lock the inventory rows while checking stock.
            inventories = {
                inventory.product_id: inventory
                for inventory in Inventory.objects.select_for_update().filter(
                    store=store,
                    product_id__in=product_ids,
                )
            }

            insufficient_items = []

            for item in items:
                product_id = item["product_id"]
                requested = item["quantity_requested"]

                inventory = inventories.get(product_id)

                if inventory is None:
                    insufficient_items.append({
                        "product_id": product_id,
                        "requested": requested,
                        "available": 0,
                    })

                elif inventory.quantity < requested:
                    insufficient_items.append({
                        "product_id": product_id,
                        "requested": requested,
                        "available": inventory.quantity,
                    })

            # Create the order even when stock is insufficient.
            if insufficient_items:
                order = Order.objects.create(
                    store=store,
                    status=Order.Status.REJECTED,
                )

                for item in items:
                    OrderItem.objects.create(
                        order=order,
                        product_id=item["product_id"],
                        quantity_requested=item["quantity_requested"],
                    )

                return Response(
                    {
                        "id": order.id,
                        "status": order.status,
                        "created_at": order.created_at,
                        "items": [
                            {
                                "product_id": item.product_id,
                                "quantity_requested": item.quantity_requested,
                            }
                            for item in order.items.all()
                        ],
                        "insufficient_items": insufficient_items,
                    },
                    status=status.HTTP_201_CREATED,
                )

            # All products have sufficient stock.
            for item in items:
                inventory = inventories[item["product_id"]]

                inventory.quantity -= item["quantity_requested"]
                inventory.save(update_fields=["quantity"])

            order = Order.objects.create(
                store=store,
                status=Order.Status.CONFIRMED,
            )

            order_items = [
                OrderItem(
                    order=order,
                    product_id=item["product_id"],
                    quantity_requested=item["quantity_requested"],
                )
                for item in items
            ]

            OrderItem.objects.bulk_create(order_items)

        transaction.on_commit(
            lambda: send_order_confirmation.delay(order.id)
        )

        return Response(
            {
                "id": order.id,
                "status": order.status,
                "created_at": order.created_at,
                "store_id": store.id,
                "items": [
                    {
                        "product_id": item.product_id,
                        "quantity_requested": item.quantity_requested,
                    }
                    for item in order.items.all()
                ],
            },
            status=status.HTTP_201_CREATED,
        )


class StoreOrderListView(ListAPIView):
    serializer_class = OrderListSerializer

    def get_queryset(self):
        store_id = self.kwargs["store_id"]

        return (
            Order.objects
            .filter(store_id=store_id)
            .annotate(total_items=Count("items"))
            .order_by("-created_at")
        )