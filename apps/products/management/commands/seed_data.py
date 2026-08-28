from decimal import Decimal
import random

from django.core.management.base import BaseCommand
from faker import Faker

from apps.products.models import Category, Product
from apps.stores.models import Store, Inventory


class Command(BaseCommand):
    help = "Generate sample categories, products, stores and inventory."

    def handle(self, *args, **options):
        fake = Faker()

        self.stdout.write("Seeding database...")

        # -------------------------
        # Categories
        # -------------------------
        category_names = [
            "Electronics",
            "Clothing",
            "Books",
            "Home & Kitchen",
            "Beauty",
            "Sports",
            "Toys",
            "Groceries",
            "Furniture",
            "Footwear",
            "Accessories",
            "Automotive",
        ]

        categories = []

        for name in category_names:
            category, _ = Category.objects.get_or_create(name=name)
            categories.append(category)

        self.stdout.write(
            self.style.SUCCESS(
                f"Categories ready: {len(categories)}"
            )
        )

        # -------------------------
        # Products
        # -------------------------
        existing_products = Product.objects.count()
        products_to_create = max(0, 1000 - existing_products)

        products = []

        for _ in range(products_to_create):
            category = random.choice(categories)

            products.append(
                Product(
                    title=f"{fake.word().capitalize()} "
                          f"{fake.word().capitalize()} "
                          f"{random.randint(100, 9999)}",
                    description=fake.text(max_nb_chars=200),
                    price=Decimal(
                        str(
                            round(
                                random.uniform(10, 5000),
                                2,
                            )
                        )
                    ),
                    category=category,
                )
            )

        if products:
            Product.objects.bulk_create(
                products,
                batch_size=500,
            )

        products = list(Product.objects.all())

        self.stdout.write(
            self.style.SUCCESS(
                f"Products ready: {len(products)}"
            )
        )

        # -------------------------
        # Stores
        # -------------------------
        existing_stores = Store.objects.count()
        stores_to_create = max(0, 20 - existing_stores)

        stores = []

        for _ in range(stores_to_create):
            stores.append(
                Store(
                    name=f"{fake.company()} Store",
                    location=fake.city(),
                )
            )

        if stores:
            Store.objects.bulk_create(
                stores,
                batch_size=100,
            )

        stores = list(Store.objects.all())

        self.stdout.write(
            self.style.SUCCESS(
                f"Stores ready: {len(stores)}"
            )
        )

        # -------------------------
        # Inventory
        # -------------------------
        inventory_to_create = []

        for store in stores:
            # At least 300 products per store.
            selected_products = random.sample(
                products,
                min(300, len(products)),
            )

            existing_product_ids = set(
                Inventory.objects.filter(
                    store=store,
                    product_id__in=[
                        product.id
                        for product in selected_products
                    ],
                ).values_list(
                    "product_id",
                    flat=True,
                )
            )

            for product in selected_products:
                if product.id in existing_product_ids:
                    continue

                inventory_to_create.append(
                    Inventory(
                        store=store,
                        product=product,
                        quantity=random.randint(0, 100),
                    )
                )

        if inventory_to_create:
            Inventory.objects.bulk_create(
                inventory_to_create,
                batch_size=1000,
                ignore_conflicts=True,
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Inventory generated successfully."
            )
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Seed data completed successfully!"
            )
        )