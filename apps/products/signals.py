from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.products.models import Product


@receiver(post_save, sender=Product)
@receiver(post_delete, sender=Product)
def invalidate_product_search_cache(sender, instance, **kwargs):
    cache.clear()