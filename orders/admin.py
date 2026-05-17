from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Order)
class OrderAdmin(SimpleHistoryAdmin):
    list_display = ['order_number', 'customer', 'order_date', 'currency', 'total_amount', 'status']
    list_filter = ['status', 'incoterm', 'currency']
    search_fields = ['order_number', 'customer__company_name', 'port_of_loading', 'port_of_destination']
    inlines = [OrderItemInline]


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ['order', 'product', 'quantity', 'unit_price', 'subtotal']
    search_fields = ['order__order_number', 'product__name', 'product__sku']
