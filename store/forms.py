from django import forms
from django.core.validators import MinValueValidator, RegexValidator

from .models import Customer, Order, Product

PHONE_VALIDATOR = RegexValidator(
    regex=r"^[0-9+().\-\s]{7,15}$",
    message="Enter a valid phone number (7–15 digits and common phone symbols).",
)


class StyledModelForm(forms.ModelForm):
    def apply_styles(self):
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault("class", "checkbox")
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs.setdefault("class", "form-control")
            else:
                field.widget.attrs.setdefault("class", "form-control")


class CustomerForm(StyledModelForm):
    email = forms.EmailField(max_length=100)
    phone = forms.CharField(
        max_length=15, required=False, validators=[PHONE_VALIDATOR]
    )

    class Meta:
        model = Customer
        fields = [
            "customer_name",
            "email",
            "phone",
            "address",
            "city",
            "state",
            "postal_code",
        ]
        widgets = {
            "customer_name": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "address": forms.TextInput(attrs={"autocomplete": "street-address"}),
            "city": forms.TextInput(attrs={"autocomplete": "address-level2"}),
            "state": forms.TextInput(attrs={"autocomplete": "address-level1"}),
            "postal_code": forms.TextInput(attrs={"autocomplete": "postal-code"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["customer_name"].required = True
        self.apply_styles()


class ProductForm(StyledModelForm):
    product_status = forms.ChoiceField(
        choices=[("Active", "Active"), ("Inactive", "Inactive"), ("Discontinued", "Discontinued")]
    )
    image = forms.ImageField(required=False, help_text="Optional product photo.")

    class Meta:
        model = Product
        fields = [
            "product_name",
            "sku",
            "category",
            "description",
            "price",
            "stock_quantity",
            "product_status",
            "image",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "price": forms.NumberInput(attrs={"min": "0.01", "step": "0.01"}),
            "stock_quantity": forms.NumberInput(attrs={"min": "0", "step": "1"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product_name"].required = True
        self.fields["sku"].required = True
        self.fields["price"].validators.append(MinValueValidator(0.01))
        self.fields["stock_quantity"].validators.append(MinValueValidator(0))
        if self.instance and self.instance.pk:
            image = self.instance.primary_image
            if image:
                self.fields["image"].initial = image.image
        self.apply_styles()


class CheckoutForm(forms.Form):
    customer = forms.ModelChoiceField(
        queryset=Customer.objects.none(),
        required=False,
        empty_label="Register as a new customer",
        label="Existing customer",
    )
    customer_name = forms.CharField(max_length=150, required=False, label="Full name")
    email = forms.EmailField(max_length=100, required=False)
    phone = forms.CharField(
        max_length=15, required=False, validators=[PHONE_VALIDATOR]
    )
    address = forms.CharField(max_length=255, required=False, label="Street address")
    city = forms.CharField(max_length=100, required=False)
    state = forms.CharField(max_length=100, required=False)
    postal_code = forms.CharField(max_length=10, required=False)
    shipping_address = forms.CharField(max_length=255, label="Shipping address")
    payment_method = forms.ChoiceField(
        choices=[
            ("cod", "Cash on Delivery"),
            ("demo", "Demo Payment (simulated; no real payment is taken)"),
        ]
    )

    def __init__(self, *args, allow_customer_selection=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.allow_customer_selection = allow_customer_selection
        if allow_customer_selection:
            self.fields["customer"].queryset = Customer.objects.order_by("customer_name")
        else:
            del self.fields["customer"]
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")
        self.fields["shipping_address"].widget.attrs["rows"] = 3

    def clean(self):
        cleaned = super().clean()
        customer = cleaned.get("customer")
        if customer is None and not cleaned.get("customer_name"):
            self.add_error("customer_name", "Enter your name to register a customer.")
        if customer is None and not cleaned.get("email"):
            self.add_error("email", "Enter an email address.")
        if not cleaned.get("shipping_address"):
            self.add_error("shipping_address", "Enter a shipping address.")
        return cleaned


class OrderStatusForm(forms.Form):
    order_status = forms.ChoiceField(choices=Order.ORDER_STATUSES)
    payment_status = forms.ChoiceField(choices=Order.PAYMENT_STATUSES)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
