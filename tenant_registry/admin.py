from django.contrib import admin

from tenant_registry.models import Domain, Tenant, TenantRegistrationApplication


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'schema_name',
        'name',
        'code',
        'primary_admin_username',
        'is_active',
        'max_members',
        'subscription_expires_at',
    )
    list_filter = ('is_active',)
    search_fields = ('name', 'code', 'schema_name', 'contact_email')


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    list_display = ('id', 'domain', 'tenant', 'is_primary')
    search_fields = ('domain',)


@admin.register(TenantRegistrationApplication)
class TenantRegistrationApplicationAdmin(admin.ModelAdmin):
    list_display = ('id', 'company_name', 'company_code', 'admin_username', 'status', 'tenant')
    list_filter = ('status',)
    search_fields = ('company_name', 'company_code', 'admin_username', 'admin_email')
    raw_id_fields = ('reviewed_by', 'tenant')
