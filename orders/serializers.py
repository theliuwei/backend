from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from customers.models import Customer
from tenant_registry.utils import get_registry_tenant_for_connection
from users.models import UserKind

from .models import Order, OrderItem


class OrderItemSerializer(serializers.ModelSerializer):
    product_display = serializers.SerializerMethodField()

    class Meta:
        model = OrderItem
        fields = [
            'id',
            'created_at',
            'updated_at',
            'order',
            'product',
            'product_display',
            'quantity',
            'unit_price',
            'subtotal',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'product_display']

    def get_product_display(self, obj):
        return obj.product.name if obj.product_id else None

    def validate(self, attrs):
        return attrs


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    tenant_display = serializers.SerializerMethodField()
    customer_display = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            'id',
            'created_at',
            'updated_at',
            'tenant_display',
            'order_number',
            'customer',
            'customer_display',
            'order_date',
            'incoterm',
            'port_of_loading',
            'port_of_destination',
            'currency',
            'exchange_rate',
            'freight_charge',
            'insurance_charge',
            'total_amount',
            'payment_terms',
            'shipping_marks',
            'status',
            'items',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'tenant_display', 'customer_display', 'items']

    def get_tenant_display(self, obj):
        reg = get_registry_tenant_for_connection()
        return reg.name if reg else None

    def validate_customer(self, value: Customer):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if user and (user.is_superuser or getattr(user, 'user_kind', None) == UserKind.PLATFORM):
            return value
        if value.is_deleted:
            raise serializers.ValidationError(_('Customer is not available.'))
        return value

    def get_customer_display(self, obj):
        return obj.customer.company_name if obj.customer_id else None
