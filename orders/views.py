import django_filters
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated

from core.viewsets import SoftDeleteModelViewSet
from users.permissions import HasRBACForViewAction

from .models import Order, OrderItem
from .serializers import OrderItemSerializer, OrderSerializer


class OrderFilter(django_filters.FilterSet):
    order_number = django_filters.CharFilter(field_name='order_number', lookup_expr='icontains')
    customer_name = django_filters.CharFilter(field_name='customer__company_name', lookup_expr='icontains')
    order_date_after = django_filters.DateTimeFilter(field_name='order_date', lookup_expr='gte')
    order_date_before = django_filters.DateTimeFilter(field_name='order_date', lookup_expr='lte')

    class Meta:
        model = Order
        fields = ['id', 'customer', 'order_number', 'incoterm', 'currency', 'status']


class OrderItemFilter(django_filters.FilterSet):
    class Meta:
        model = OrderItem
        fields = ['id', 'order', 'product']


@extend_schema(tags=['订单管理'])
class OrderViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = OrderSerializer
    queryset = Order.objects.select_related('customer').prefetch_related('items').all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = OrderFilter
    search_fields = ['order_number', 'customer__company_name', 'port_of_loading', 'port_of_destination']
    ordering_fields = ['id', 'created_at', 'updated_at', 'order_date', 'order_number', 'total_amount']
    ordering = ['-order_date', '-id']
    rbac_action_map = {
        'list': 'orders.view',
        'retrieve': 'orders.view',
        'create': 'orders.create',
        'update': 'orders.update',
        'partial_update': 'orders.update',
        'destroy': 'orders.delete',
    }

    def get_queryset(self):
        return super().get_queryset()


@extend_schema(tags=['订单管理'])
class OrderItemViewSet(SoftDeleteModelViewSet):
    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = OrderItemSerializer
    queryset = OrderItem.objects.select_related('order', 'product').all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = OrderItemFilter
    search_fields = ['order__order_number', 'product__name', 'product__sku']
    ordering_fields = ['id', 'created_at', 'updated_at', 'quantity', 'unit_price', 'subtotal']
    ordering = ['order_id', 'id']
    rbac_action_map = {
        'list': 'orders.view',
        'retrieve': 'orders.view',
        'create': 'orders.update',
        'update': 'orders.update',
        'partial_update': 'orders.update',
        'destroy': 'orders.update',
    }

    def get_queryset(self):
        return super().get_queryset()
