from celery import shared_task

from apps.orders.models import Order


@shared_task
def send_order_confirmation(order_id):
    try:
        order = Order.objects.select_related("store").prefetch_related(
            "items__product"
        ).get(id=order_id)
    except Order.DoesNotExist:
        return {
            "success": False,
            "message": f"Order {order_id} not found.",
        }

    # In a real application this is where we'd call
    # an email/SMS/notification provider.
    print(
        f"Order confirmation sent for "
        f"Order #{order.id} to store {order.store.name}"
    )

    return {
        "success": True,
        "order_id": order.id,
        "status": order.status,
    }