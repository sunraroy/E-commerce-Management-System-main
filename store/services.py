from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .models import Customer, Order, OrderItem, Product

LOW_STOCK_THRESHOLD = 5


class CheckoutError(Exception):
    pass


@transaction.atomic
def place_order(*, cart, form_data):
    if not cart:
        raise CheckoutError("Your cart is empty.")

    product_ids = sorted(int(product_id) for product_id in cart)
    products = {
        product.product_id: product
        for product in Product.objects.select_for_update()
        .filter(product_id__in=product_ids)
        .order_by("product_id")
    }
    if len(products) != len(product_ids):
        raise CheckoutError("A product in your cart is no longer available.")

    validated_lines = []
    total = Decimal("0.00")
    for product_id in product_ids:
        product = products[product_id]
        try:
            quantity = int(cart[str(product_id)])
        except (KeyError, TypeError, ValueError) as exc:
            raise CheckoutError("Your cart contains an invalid quantity.") from exc
        if quantity < 1:
            raise CheckoutError("Order quantities must be greater than zero.")
        if product.product_status != "Active":
            raise CheckoutError(f"{product.product_name} is not available for purchase.")
        if quantity > product.stock_quantity:
            raise CheckoutError(
                f"Only {product.stock_quantity} units of {product.product_name} are in stock."
            )
        subtotal = product.price * quantity
        total += subtotal
        validated_lines.append((product, quantity, subtotal))

    customer = form_data.get("customer")
    if customer is None:
        email = form_data["email"].strip().lower()
        if Customer.objects.filter(email__iexact=email).exists():
            raise CheckoutError(
                "That email is already registered. Ask staff to place an order for the existing customer."
            )
        customer = Customer.objects.create(
            customer_name=form_data["customer_name"].strip(),
            email=email,
            phone=form_data.get("phone") or None,
            address=form_data.get("address") or None,
            city=form_data.get("city") or None,
            state=form_data.get("state") or None,
            postal_code=form_data.get("postal_code") or None,
            created_at=timezone.now(),
        )
    else:
        customer = Customer.objects.select_for_update().get(customer_id=customer.customer_id)

    order = Order.objects.create(
        customer=customer,
        order_date=timezone.now(),
        total_amount=total,
        order_status="Pending",
        payment_status="Paid" if form_data["payment_method"] == "demo" else "Pending",
        shipping_address=form_data["shipping_address"].strip(),
    )
    for product, quantity, subtotal in validated_lines:
        OrderItem.objects.create(
            order=order,
            product=product,
            quantity=quantity,
            unit_price=product.price,
            subtotal=subtotal,
        )
        product.stock_quantity -= quantity
        product.save(update_fields=["stock_quantity"])
    return order


@transaction.atomic
def update_order_status(*, order_id, new_status, payment_status):
    order = Order.objects.select_for_update().get(order_id=order_id)
    was_cancelled = order.order_status == "Cancelled"
    is_cancelled = new_status == "Cancelled"
    if was_cancelled and not is_cancelled:
        raise CheckoutError("A cancelled order cannot be reopened.")
    if is_cancelled and order.order_status in {"Shipped", "Delivered"}:
        raise CheckoutError("Shipped or delivered orders cannot be cancelled.")

    if is_cancelled and not was_cancelled:
        items = list(order.items.select_related("product").order_by("product_id"))
        for item in items:
            product = Product.objects.select_for_update().get(product_id=item.product_id)
            product.stock_quantity += item.quantity
            product.save(update_fields=["stock_quantity"])
    if is_cancelled and payment_status == "Paid":
        payment_status = "Refunded"

    order.order_status = new_status
    order.payment_status = payment_status
    order.save(update_fields=["order_status", "payment_status"])
    return order
