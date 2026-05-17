from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from .models import Customer


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = [
            'id',
            'created_at',
            'updated_at',
            'company_name',
            'contact_person',
            'email',
            'phone',
            'country',
            'address',
            'tax_number',
            'credit_limit',
            'currency',
            'is_active',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def validate_company_name(self, value: str) -> str:
        """Reject duplicate company_name within the current tenant schema."""
        qs = Customer.objects.filter(company_name=value, is_deleted=False)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                _('A customer with this company name already exists.')
            )
        return value
