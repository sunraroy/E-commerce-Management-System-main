from datetime import date, datetime, timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import CharField, Count, F, Func, Q, Sum, Value
from django.db.models.deletion import ProtectedError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import CheckoutForm, CustomerForm, OrderStatusForm, ProductForm
from .models import Customer, Order, OrderItem, Product, ProductImage
from .services import CheckoutError, LOW_STOCK_THRESHOLD, place_order, update_order_status


def _cart_items(request):
    cart = request.session.get("cart", {})
    ids = []
    for product_id in cart:
        try:
            ids.append(int(product_id))
        except (TypeError, ValueError):
            continue
    products = Product.objects.filter(product_id__in=ids).prefetch_related("images")
    items = []
    total = Decimal("0.00")
    for product in products:
        try:
            quantity = int(cart[str(product.product_id)])
        except (KeyError, TypeError, ValueError):
            continue
        if quantity < 1:
            continue
        subtotal = product.price * quantity
        items.append({"product": product, "quantity": quantity, "subtotal": subtotal})
        total += subtotal
    return items, total


def home(request):
    products = Product.objects.filter(product_status="Active").prefetch_related("images")[:8]
    return render(request, "store/home.html", {"products": products})


def product_list(request):
    products = Product.objects.filter(product_status="Active").prefetch_related("images")
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    if query:
        products = products.filter(
            Q(product_name__icontains=query) | Q(sku__icontains=query)
        )
    if category:
        products = products.filter(category__iexact=category)
    categories = (
        Product.objects.filter(product_status="Active")
        .exclude(category__isnull=True)
        .exclude(category="")
        .values_list("category", flat=True)
        .distinct()
        .order_by("category")
    )
    return render(
        request,
        "store/product_list.html",
        {"products": products, "categories": categories, "query": query, "selected_category": category},
    )


def product_detail(request, product_id):
    product = get_object_or_404(
        Product.objects.prefetch_related("images"), product_id=product_id, product_status="Active"
    )
    return render(request, "store/product_detail.html", {"product": product})


def cart_detail(request):
    items, total = _cart_items(request)
    return render(request, "store/cart.html", {"items": items, "total": total})


@require_POST
def cart_add(request, product_id):
    product = get_object_or_404(Product, product_id=product_id)
    if not product.available:
        messages.error(request, "This product is currently unavailable.")
        return redirect("product_detail", product_id=product_id)
    try:
        quantity = int(request.POST.get("quantity", "1"))
    except (TypeError, ValueError):
        quantity = 0
    cart = request.session.get("cart", {})
    current_quantity = int(cart.get(str(product_id), 0))
    if quantity < 1:
        messages.error(request, "Enter a quantity greater than zero.")
    elif current_quantity + quantity > product.stock_quantity:
        messages.error(request, f"Only {product.stock_quantity} units are in stock.")
    else:
        cart[str(product_id)] = current_quantity + quantity
        request.session["cart"] = cart
        messages.success(request, f"{product.product_name} added to your cart.")
    return redirect("cart_detail")


@require_POST
def cart_update(request):
    product_id = request.POST.get("product_id", "")
    cart = request.session.get("cart", {})
    key = str(product_id)
    if key not in cart:
        messages.error(request, "That item is not in your cart.")
        return redirect("cart_detail")
    action = request.POST.get("action")
    if action == "remove":
        del cart[key]
        request.session["cart"] = cart
        messages.success(request, "Item removed from your cart.")
        return redirect("cart_detail")
    try:
        quantity = int(request.POST.get("quantity", "0"))
        product = Product.objects.get(product_id=int(product_id))
    except (TypeError, ValueError, Product.DoesNotExist):
        messages.error(request, "Enter a valid product quantity.")
        return redirect("cart_detail")
    if quantity < 1:
        messages.error(request, "Quantity must be greater than zero.")
    elif not product.available:
        messages.error(request, "This product is currently unavailable.")
    elif quantity > product.stock_quantity:
        messages.error(request, f"Only {product.stock_quantity} units are in stock.")
    else:
        cart[key] = quantity
        request.session["cart"] = cart
        messages.success(request, "Cart updated.")
    return redirect("cart_detail")


def checkout(request):
    items, total = _cart_items(request)
    if not items:
        messages.info(request, "Add a product to your cart before checking out.")
        return redirect("cart_detail")
    allow_selection = request.user.is_authenticated and request.user.is_staff
    form = CheckoutForm(
        request.POST or None,
        allow_customer_selection=allow_selection,
    )
    if request.method == "POST" and form.is_valid():
        try:
            order = place_order(cart=request.session.get("cart", {}), form_data=form.cleaned_data)
        except CheckoutError as exc:
            messages.error(request, str(exc))
        else:
            request.session["cart"] = {}
            request.session["customer_id"] = order.customer_id
            messages.success(request, f"Order #{order.order_id} was placed successfully.")
            return redirect("order_confirmation", order_id=order.order_id)
    return render(request, "store/checkout.html", {"form": form, "items": items, "total": total})


def _can_view_order(request, order):
    return request.user.is_authenticated and request.user.is_staff or (
        request.session.get("customer_id") == order.customer_id
    )


def order_confirmation(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related("customer").prefetch_related("items__product"),
        order_id=order_id,
    )
    if not _can_view_order(request, order):
        return redirect("login")
    return render(request, "store/order_confirmation.html", {"order": order})


def my_orders(request):
    if request.user.is_authenticated and request.user.is_staff:
        orders = Order.objects.select_related("customer").all()
    else:
        customer_id = request.session.get("customer_id")
        if not customer_id:
            messages.info(request, "Place an order in this browser to access its tracking history.")
            return redirect("product_list")
        orders = Order.objects.filter(customer_id=customer_id).select_related("customer")
    return render(request, "store/my_orders.html", {"orders": orders})


def track_order(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related("customer").prefetch_related("items__product"),
        order_id=order_id,
    )
    if not _can_view_order(request, order):
        return redirect("login")
    timeline = [
        ("Pending", "Order received"),
        ("Processing", "Preparing your order"),
        ("Shipped", "Order shipped"),
        ("Delivered", "Delivered"),
    ]
    return render(request, "store/track_order.html", {"order": order, "timeline": timeline})


@staff_member_required
def dashboard(request):
    orders = Order.objects.all()
    paid_orders = orders.filter(payment_status="Paid").exclude(order_status="Cancelled")
    stats = {
        "customers": Customer.objects.count(),
        "products": Product.objects.count(),
        "orders": orders.count(),
        "revenue": paid_orders.aggregate(total=Sum("total_amount"))["total"] or Decimal("0.00"),
        "pending": orders.filter(order_status="Pending").count(),
        "delivered": orders.filter(order_status="Delivered").count(),
        "cancelled": orders.filter(order_status="Cancelled").count(),
        "low_stock": Product.objects.filter(
            product_status="Active", stock_quantity__lte=LOW_STOCK_THRESHOLD
        ).count(),
    }
    recent_orders = orders.select_related("customer").order_by("-order_date", "-order_id")[:8]
    low_stock_products = Product.objects.filter(
        product_status="Active", stock_quantity__lte=LOW_STOCK_THRESHOLD
    ).order_by("stock_quantity", "product_name")[:6]
    return render(
        request,
        "store/dashboard.html",
        {"stats": stats, "recent_orders": recent_orders, "low_stock_products": low_stock_products},
    )


@staff_member_required
def customer_list(request):
    customers = Customer.objects.annotate(order_count=Count("orders")).all()
    query = request.GET.get("q", "").strip()
    if query:
        customers = customers.filter(
            Q(customer_name__icontains=query)
            | Q(email__icontains=query)
            | Q(phone__icontains=query)
        )
    return render(request, "store/customer_list.html", {"customers": customers, "query": query})


@staff_member_required
def customer_create(request):
    form = CustomerForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        customer = form.save(commit=False)
        customer.created_at = timezone.now()
        customer.save(force_insert=True)
        messages.success(request, "Customer created.")
        return redirect("customer_list")
    return render(request, "store/customer_form.html", {"form": form, "title": "Add customer"})


@staff_member_required
def customer_detail(request, customer_id):
    customer = get_object_or_404(Customer, customer_id=customer_id)
    orders = customer.orders.order_by("-order_date", "-order_id")
    total = orders.aggregate(value=Sum("total_amount"))["value"] or Decimal("0.00")
    return render(
        request,
        "store/customer_detail.html",
        {"customer": customer, "orders": orders, "order_total": total},
    )


@staff_member_required
def customer_edit(request, customer_id):
    customer = get_object_or_404(Customer, customer_id=customer_id)
    form = CustomerForm(request.POST or None, instance=customer)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Customer details updated.")
        return redirect("customer_detail", customer_id=customer.customer_id)
    return render(request, "store/customer_form.html", {"form": form, "title": "Edit customer"})


@staff_member_required
@require_POST
def customer_delete(request, customer_id):
    with transaction.atomic():
        customer = get_object_or_404(Customer.objects.select_for_update(), customer_id=customer_id)
        if customer.orders.exists():
            messages.error(request, "Customers with existing orders cannot be deleted.")
        else:
            try:
                customer.delete()
            except ProtectedError:
                messages.error(request, "Customer has related records and cannot be deleted.")
            else:
                messages.success(request, "Customer deleted.")
    return redirect("customer_list")


@staff_member_required
def product_manage_list(request):
    products = Product.objects.prefetch_related("images").all()
    query = request.GET.get("q", "").strip()
    category = request.GET.get("category", "").strip()
    if query:
        products = products.filter(Q(product_name__icontains=query) | Q(sku__icontains=query))
    if category:
        products = products.filter(category__iexact=category)
    categories = Product.objects.exclude(category__isnull=True).exclude(category="").values_list(
        "category", flat=True
    ).distinct()
    return render(
        request,
        "store/product_manage_list.html",
        {"products": products, "categories": categories, "query": query, "selected_category": category},
    )


def _save_product_image(product, uploaded_image):
    if uploaded_image:
        ProductImage.objects.update_or_create(
            product=product,
            defaults={"image": uploaded_image},
        )


@staff_member_required
def product_create(request):
    form = ProductForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        product = form.save(commit=False)
        product.created_at = timezone.now()
        product.save(force_insert=True)
        _save_product_image(product, form.cleaned_data.get("image"))
        messages.success(request, "Product created.")
        return redirect("product_manage_list")
    return render(request, "store/product_form.html", {"form": form, "title": "Add product"})


@staff_member_required
def product_edit(request, product_id):
    product = get_object_or_404(Product, product_id=product_id)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        updated.save()
        _save_product_image(updated, form.cleaned_data.get("image"))
        messages.success(request, "Product updated.")
        return redirect("product_manage_list")
    return render(request, "store/product_form.html", {"form": form, "title": "Edit product"})


@staff_member_required
@require_POST
def product_delete(request, product_id):
    with transaction.atomic():
        product = get_object_or_404(Product.objects.select_for_update(), product_id=product_id)
        if product.order_items.exists():
            messages.error(request, "Products in existing order items cannot be deleted.")
        else:
            try:
                product.delete()
            except ProtectedError:
                messages.error(request, "Product has related records and cannot be deleted.")
            else:
                messages.success(request, "Product deleted.")
    return redirect("product_manage_list")


@staff_member_required
def order_list(request):
    orders = Order.objects.select_related("customer").all()
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()
    if query:
        order_query = Q(customer__customer_name__icontains=query)
        if query.isdigit():
            order_query |= Q(order_id=int(query))
        orders = orders.filter(order_query)
    if status:
        orders = orders.filter(order_status=status)
    if date_from:
        try:
            parsed_start = date.fromisoformat(date_from)
        except ValueError:
            messages.error(request, "Start date is invalid.")
        else:
            start_at = timezone.make_aware(
                datetime.combine(parsed_start, datetime.min.time()),
                timezone.get_current_timezone(),
            )
            orders = orders.filter(order_date__gte=start_at)
    if date_to:
        try:
            parsed_end = date.fromisoformat(date_to)
        except ValueError:
            messages.error(request, "End date is invalid.")
        else:
            end_before = timezone.make_aware(
                datetime.combine(parsed_end + timedelta(days=1), datetime.min.time()),
                timezone.get_current_timezone(),
            )
            orders = orders.filter(order_date__lt=end_before)
    return render(
        request,
        "store/order_list.html",
        {
            "orders": orders,
            "query": query,
            "status": status,
            "statuses": Order.ORDER_STATUSES,
            "date_from": date_from,
            "date_to": date_to,
        },
    )


@staff_member_required
def order_detail(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related("customer").prefetch_related("items__product"),
        order_id=order_id,
    )
    form = OrderStatusForm(
        request.POST or None,
        initial={"order_status": order.order_status, "payment_status": order.payment_status},
    )
    if request.method == "POST" and form.is_valid():
        try:
            update_order_status(
                order_id=order.order_id,
                new_status=form.cleaned_data["order_status"],
                payment_status=form.cleaned_data["payment_status"],
            )
        except CheckoutError as exc:
            form.add_error("order_status", str(exc))
        else:
            messages.success(request, "Order status updated.")
            return redirect("order_detail", order_id=order.order_id)
    return render(request, "store/order_detail.html", {"order": order, "form": form})


@staff_member_required
def invoice(request, order_id):
    order = get_object_or_404(
        Order.objects.select_related("customer").prefetch_related("items__product"),
        order_id=order_id,
    )
    return render(request, "store/invoice.html", {"order": order})


@staff_member_required
def reports(request):
    paid_orders = Order.objects.filter(payment_status="Paid").exclude(order_status="Cancelled")
    revenue = paid_orders.aggregate(total=Sum("total_amount"))["total"] or Decimal("0.00")
    best_sellers = (
        OrderItem.objects.filter(order__payment_status="Paid")
        .exclude(order__order_status="Cancelled")
        .values("product__product_name", "product__sku")
        .annotate(units=Sum("quantity"), sales=Sum("subtotal"))
        .order_by("-units")[:10]
    )
    categories = (
        Product.objects.values("category")
        .annotate(product_count=Count("product_id"))
        .order_by("-product_count", "category")
    )
    customer_orders = (
        Customer.objects.annotate(order_count=Count("orders"))
        .filter(order_count__gt=0)
        .order_by("-order_count", "customer_name")[:10]
    )
    month_key = Func(
        F("order_date"), Value("%Y-%m"), function="DATE_FORMAT", output_field=CharField()
    )
    month_label = Func(
        F("order_date"), Value("%b %Y"), function="DATE_FORMAT", output_field=CharField()
    )
    monthly_sales = (
        paid_orders.annotate(month=month_key, month_label=month_label)
        .values("month", "month_label")
        .annotate(sales=Sum("total_amount"), order_count=Count("order_id"))
        .order_by("-month")[:12]
    )
    return render(
        request,
        "store/reports.html",
        {
            "revenue": revenue,
            "order_count": Order.objects.count(),
            "pending_count": Order.objects.filter(order_status="Pending").count(),
            "completed_count": Order.objects.filter(order_status="Delivered").count(),
            "best_sellers": best_sellers,
            "categories": categories,
            "customer_orders": customer_orders,
            "monthly_sales": monthly_sales,
            "low_stock_products": Product.objects.filter(
                product_status="Active", stock_quantity__lte=LOW_STOCK_THRESHOLD
            ).order_by("stock_quantity"),
        },
    )
