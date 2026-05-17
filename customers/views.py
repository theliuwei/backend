import django_filters
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated

from core.viewsets import SoftDeleteModelViewSet
from users.permissions import HasRBACForViewAction

from .models import Customer
from .serializers import CustomerSerializer


class CustomerFilter(django_filters.FilterSet):
    company_name = django_filters.CharFilter(field_name='company_name', lookup_expr='icontains')
    contact_person = django_filters.CharFilter(field_name='contact_person', lookup_expr='icontains')
    email = django_filters.CharFilter(field_name='email', lookup_expr='icontains')
    country = django_filters.CharFilter(field_name='country', lookup_expr='icontains')

    class Meta:
        model = Customer
        fields = ['id', 'company_name', 'contact_person', 'email', 'country', 'currency', 'is_active']


@extend_schema(tags=['客户 CRM'])
class CustomerViewSet(SoftDeleteModelViewSet):
    """
    Tenant-scoped CRM endpoint.
    Schema isolation (django-tenants) guarantees each tenant only sees its own rows;
    no additional queryset filtering is required here.
    """

    permission_classes = [IsAuthenticated, HasRBACForViewAction]
    serializer_class = CustomerSerializer
    queryset = Customer.objects.all()
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = CustomerFilter
    search_fields = ['company_name', 'contact_person', 'email', 'phone', 'country', 'tax_number']
    ordering_fields = ['id', 'created_at', 'updated_at', 'company_name', 'credit_limit']
    ordering = ['company_name', 'id']
    rbac_action_map = {
        'list': 'customers.view',
        'retrieve': 'customers.view',
        'create': 'customers.create',
        'update': 'customers.update',
        'partial_update': 'customers.update',
        'destroy': 'customers.delete',
    }
