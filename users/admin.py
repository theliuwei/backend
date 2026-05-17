from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Department, Permission, Role, TenantMembership, UserProfile

UserInfo = get_user_model()


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    filter_horizontal = ('roles',)
    extra = 0


@admin.register(Permission)
class PermissionAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'sort_order')
    search_fields = ('code', 'name')
    ordering = ('sort_order', 'code')


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'data_scope', 'is_active', 'is_system')
    list_filter = ('data_scope', 'is_active', 'is_system')
    search_fields = ('code', 'name')
    filter_horizontal = ('permissions',)


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'parent', 'manager', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('name', 'manager__username')
    raw_id_fields = ('parent', 'manager')


@admin.register(TenantMembership)
class TenantMembershipAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'department', 'reports_to', 'status', 'title', 'is_deleted')
    list_filter = ('status', 'is_deleted', 'department')
    filter_horizontal = ('roles',)
    raw_id_fields = ('user', 'invited_by', 'department', 'reports_to')
    search_fields = ('user__username',)


class UserInfoAdmin(BaseUserAdmin):
    inlines = (UserProfileInline,)
    list_display = (
        *BaseUserAdmin.list_display,
        'user_kind',
    )
    list_filter = (
        *BaseUserAdmin.list_filter,
        'user_kind',
    )
    fieldsets = (
        *BaseUserAdmin.fieldsets,
        (
            'SaaS 多租户',
            {'fields': ('user_kind',)},
        ),
    )
    add_fieldsets = (
        *BaseUserAdmin.add_fieldsets,
        (
            'SaaS 多租户',
            {'fields': ('user_kind',)},
        ),
    )
