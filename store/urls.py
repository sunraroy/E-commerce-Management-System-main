from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("products/", views.product_list, name="product_list"),
    path("products/<int:product_id>/", views.product_detail, name="product_detail"),
    path("cart/", views.cart_detail, name="cart_detail"),
    path("cart/add/<int:product_id>/", views.cart_add, name="cart_add"),
    path("cart/update/", views.cart_update, name="cart_update"),
    path("checkout/", views.checkout, name="checkout"),
    path("checkout/confirmation/<int:order_id>/", views.order_confirmation, name="order_confirmation"),
    path("my-orders/", views.my_orders, name="my_orders"),
    path("orders/<int:order_id>/track/", views.track_order, name="track_order"),
    path("admin/dashboard/", views.dashboard, name="dashboard"),
    path("admin/customers/", views.customer_list, name="customer_list"),
    path("admin/customers/new/", views.customer_create, name="customer_create"),
    path("admin/customers/<int:customer_id>/", views.customer_detail, name="customer_detail"),
    path("admin/customers/<int:customer_id>/edit/", views.customer_edit, name="customer_edit"),
    path("admin/customers/<int:customer_id>/delete/", views.customer_delete, name="customer_delete"),
    path("admin/products/", views.product_manage_list, name="product_manage_list"),
    path("admin/products/new/", views.product_create, name="product_create"),
    path("admin/products/<int:product_id>/edit/", views.product_edit, name="product_edit"),
    path("admin/products/<int:product_id>/delete/", views.product_delete, name="product_delete"),
    path("admin/orders/", views.order_list, name="order_list"),
    path("admin/orders/<int:order_id>/", views.order_detail, name="order_detail"),
    path("admin/orders/<int:order_id>/invoice/", views.invoice, name="invoice"),
    path("admin/reports/", views.reports, name="reports"),
]
