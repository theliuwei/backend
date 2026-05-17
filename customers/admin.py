from django.contrib import admin

from .models import Customer


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ['company_name', 'contact_person', 'email', 'country', 'currency', 'is_active']
    list_filter = ['currency', 'is_active', 'country']
    search_fields = ['company_name', 'contact_person', 'email', 'phone', 'tax_number']
