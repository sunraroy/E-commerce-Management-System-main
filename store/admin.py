from django.contrib import admin

from .models import ProductImage

admin.site.site_header = "Commerce Desk administration"
admin.site.site_title = "Commerce Desk"
admin.site.index_title = "Store operations"
admin.site.register(ProductImage)
