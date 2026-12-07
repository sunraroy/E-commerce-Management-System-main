from django.core.validators import MinValueValidator
from django.db import models


class Customer(models.Model):
    customer_id = models.AutoField(primary_key=True)
    customer_name = models.CharField(max_length=150)
    email = models.EmailField(max_length=100, unique=True)
    phone = models.CharField(max_length=15, blank=True, null=True)
    address = models.CharField(max_length=255, blank=True, null=True)
    city = models.CharField(max_length=100, blank=True, null=True)
    state = models.CharField(max_length=100, blank=True, null=True)
    postal_code = models.CharField(max_length=10, blank=True, null=True)
    created_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = "customers"
        ordering = ["customer_name", "customer_id"]

    def __str__(self):
        return self.customer_name

    @property
    def order_total(self):
        return sum((order.total_amount for order in self.orders.all()), start=0)


class Product(models.Model):
    product_id = models.AutoField(primary_key=True)
    product_name = models.CharField(max_length=150)
    sku = models.CharField(max_length=50, unique=True)
    category = models.CharField(max_length=100, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    stock_quantity = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    product_status = models.CharField(max_length=20, blank=True, null=True, default="Active")
    created_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = "products"
        ordering = ["product_name", "product_id"]

    def __str__(self):
        return self.product_name

    @property
    def available(self):
        return self.product_status == "Active" and self.stock_quantity > 0

    @property
    def primary_image(self):
        try:
            return self.images
        except ProductImage.DoesNotExist:
            return None


class Order(models.Model):
    ORDER_STATUSES = [
        ("Pending", "Pending"),
        ("Processing", "Processing"),
        ("Shipped", "Shipped"),
        ("Delivered", "Delivered"),
        ("Cancelled", "Cancelled"),
    ]
    PAYMENT_STATUSES = [
        ("Pending", "Pending"),
        ("Paid", "Paid"),
        ("Refunded", "Refunded"),
    ]

    order_id = models.AutoField(primary_key=True)
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, db_column="customer_id", related_name="orders"
    )
    order_date = models.DateTimeField(blank=True, null=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    order_status = models.CharField(max_length=30, choices=ORDER_STATUSES, default="Pending")
    payment_status = models.CharField(max_length=30, choices=PAYMENT_STATUSES, default="Pending")
    shipping_address = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        managed = False
        db_table = "orders"
        ordering = ["-order_date", "-order_id"]

    def __str__(self):
        return f"Order #{self.order_id}"


class OrderItem(models.Model):
    order_item_id = models.AutoField(primary_key=True)
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, db_column="order_id", related_name="items"
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, db_column="product_id", related_name="order_items"
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        managed = False
        db_table = "order_items"
        unique_together = [("order", "product")]

    def __str__(self):
        return f"{self.quantity} x {self.product}"


class ProductImage(models.Model):
    product = models.OneToOneField(
        Product,
        on_delete=models.CASCADE,
        primary_key=True,
        db_column="product_id",
        related_name="images",
        db_constraint=False,
    )
    image = models.ImageField(upload_to="products/")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "store_productimage"

    def __str__(self):
        return f"Image for {self.product}"
