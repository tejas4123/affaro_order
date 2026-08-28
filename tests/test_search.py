from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.products.models import Category, Product


class ProductSearchTestCase(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.electronics = Category.objects.create(
            name="Electronics"
        )

        self.clothing = Category.objects.create(
            name="Clothing"
        )

        Product.objects.create(
            title="Laptop Pro",
            description="Professional laptop",
            price=Decimal("1500.00"),
            category=self.electronics,
        )

        Product.objects.create(
            title="Laptop Bag",
            description="Laptop carrying bag",
            price=Decimal("50.00"),
            category=self.clothing,
        )

        Product.objects.create(
            title="Running Shoes",
            description="Sports shoes",
            price=Decimal("100.00"),
            category=self.clothing,
        )

    def test_product_keyword_search(self):
        response = self.client.get(
            "/api/search/products/?q=laptop"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)

    def test_product_price_filter(self):
        response = self.client.get(
            "/api/search/products/?min_price=100&max_price=200"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_autocomplete_requires_three_characters(self):
        response = self.client.get(
            "/api/search/suggest/?q=la"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["results"],
            [],
        )

    def test_autocomplete_returns_prefix_matches(self):
        response = self.client.get(
            "/api/search/suggest/?q=lap"
        )

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "Laptop Pro",
            response.data["results"],
        )