from django.shortcuts import render

# Create your views here.
from django.db.models import (
    Case,
    Count,
    Exists,
    IntegerField,
    OuterRef,
    Q,
    Value,
    When,
)
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.products.models import Product
from apps.stores.models import Inventory
from apps.search.serializers import ProductSearchSerializer
from django.core.cache import cache


class ProductSearchPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class ProductSearchView(ListAPIView):
    serializer_class = ProductSearchSerializer
    pagination_class = ProductSearchPagination

    def get_queryset(self):
        params = self.request.query_params

        q = params.get("q", "").strip()
        category = params.get("category")
        min_price = params.get("min_price")
        max_price = params.get("max_price")
        store_id = params.get("store_id")
        in_stock = params.get("in_stock")
        sort = params.get("sort", "relevance")

        queryset = Product.objects.select_related("category")

        # --------------------------------
        # Keyword search
        # --------------------------------
        if q:
            queryset = queryset.filter(
                Q(title__icontains=q)
                | Q(description__icontains=q)
                | Q(category__name__icontains=q)
            )

        # --------------------------------
        # Category filter
        # --------------------------------
        if category:
            queryset = queryset.filter(
                category_id=category
            )

        # --------------------------------
        # Price filters
        # --------------------------------
        if min_price:
            queryset = queryset.filter(
                price__gte=min_price
            )

        if max_price:
            queryset = queryset.filter(
                price__lte=max_price
            )

        # --------------------------------
        # Store / inventory
        # --------------------------------
        if store_id:
            inventory_subquery = Inventory.objects.filter(
                store_id=store_id,
                product_id=OuterRef("pk"),
            )

            queryset = queryset.annotate(
                inventory_quantity=Count(
                    "inventory_items",
                    filter=Q(
                        inventory_items__store_id=store_id
                    ),
                )
            )

            if in_stock == "true":
                queryset = queryset.filter(
                    inventory_items__store_id=store_id,
                    inventory_items__quantity__gt=0,
                )

            elif in_stock == "false":
                queryset = queryset.filter(
                    Q(
                        inventory_items__store_id=store_id,
                        inventory_items__quantity=0,
                    )
                    | ~Exists(inventory_subquery)
                )

        else:
            queryset = queryset.annotate(
                inventory_quantity=Value(
                    None,
                    output_field=IntegerField(),
                )
            )

            if in_stock == "true":
                queryset = queryset.filter(
                    inventory_items__quantity__gt=0
                )

        # --------------------------------
        # Sorting
        # --------------------------------
        if sort == "price":
            queryset = queryset.order_by(
                "price",
                "id",
            )

        elif sort == "newest":
            queryset = queryset.order_by(
                "-created_at",
                "-id",
            )

        else:
            # Relevance:
            # title exact/prefix matches first,
            # then description/category matches.
            if q:
                queryset = queryset.annotate(
                    relevance=Case(
                        When(
                            title__iexact=q,
                            then=Value(3),
                        ),
                        When(
                            title__istartswith=q,
                            then=Value(2),
                        ),
                        When(
                            title__icontains=q,
                            then=Value(1),
                        ),
                        default=Value(0),
                        output_field=IntegerField(),
                    )
                ).order_by(
                    "-relevance",
                    "title",
                    "id",
                )
            else:
                queryset = queryset.order_by(
                    "title",
                    "id",
                )

        return queryset.distinct()


class ProductSuggestView(APIView):

    CACHE_TIMEOUT = 300

    def get(self, request):
        query = request.query_params.get("q", "").strip().lower()

        if len(query) < 3:
            return Response({
                "results": []
            })

        cache_key = f"product_suggest:{query}"

        cached_result = cache.get(cache_key)

        if cached_result is not None:
            return Response(cached_result)

        products = (
            Product.objects
            .filter(title__icontains=query)
            .annotate(
                match_priority=Case(
                    When(
                        title__istartswith=query,
                        then=Value(0),
                    ),
                    default=Value(1),
                    output_field=IntegerField(),
                )
            )
            .order_by(
                "match_priority",
                "title",
            )
            .values_list(
                "title",
                flat=True,
            )[:10]
        )

        response_data = {
            "results": list(products)
        }

        cache.set(
            cache_key,
            response_data,
            timeout=self.CACHE_TIMEOUT,
        )

        return Response(response_data)