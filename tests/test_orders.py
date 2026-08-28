from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.products.models import Category, Product
from apps.stores.models import Inventory, Store
from apps.orders.models import Order


class OrderAPITestCase(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.category = Category.objects.create(
            name="Electronics"
        )

        self.product = Product.objects.create(
            title="Test Laptop",
            description="Test laptop",
            price=Decimal("999.99"),
            category=self.category,
        )

        self.store = Store.objects.create(
            name="Test Store",
            location="Delhi",
        )

        self.inventory = Inventory.objects.create(
            store=self.store,
            product=self.product,
            quantity=10,
        )

    def test_order_is_confirmed_when_stock_is_available(self):
        response = self.client.post(
            "/orders/",
            {
                "store_id": self.store.id,
                "items": [
                    {
                        "product_id": self.product.id,
                        "quantity_requested": 3,
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.data["status"],
            Order.Status.CONFIRMED,
        )

        self.inventory.refresh_from_db()

        self.assertEqual(
            self.inventory.quantity,
            7,
        )

    def test_order_is_rejected_when_stock_is_insufficient(self):
        response = self.client.post(
            "/orders/",
            {
                "store_id": self.store.id,
                "items": [
                    {
                        "product_id": self.product.id,
                        "quantity_requested": 20,
                    }
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.data["status"],
            Order.Status.REJECTED,
        )

        self.inventory.refresh_from_db()

        # Stock must not change.
        self.assertEqual(
            self.inventory.quantity,
            10,
        )

    def test_store_order_listing(self):
        Order.objects.create(
            store=self.store,
            status=Order.Status.CONFIRMED,
        )

        response = self.client.get(
            f"/stores/{self.store.id}/orders/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            len(response.data),
            1,
        )

    def test_store_inventory_listing(self):
        response = self.client.get(
            f"/stores/{self.store.id}/inventory/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            len(response.data),
            1,
        )

        item = response.data[0]

        self.assertEqual(
            item["product_title"],
            "Test Laptop",
        )

        self.assertEqual(
            item["quantity"],
            10,
        )