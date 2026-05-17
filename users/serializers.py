from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.hashers import make_password
from django.db import connection
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from django_tenants.utils import get_public_schema_name, schema_context
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from tenant_registry.models import Tenant, TenantRegistrationApplication
from tenant_registry.utils import get_registry_tenant_for_connection, slug_to_schema_name

from .models import (
    Department,
    MembershipStatus,
    Permission,
    Role,
    TenantApplicationStatus,
    TenantMembership,
    UserKind,
    UserProfile,
    resolve_tenant_for_rbac,
)

UserInfo = get_user_model()


class UserRegisterSerializer(serializers.ModelSerializer):
    """公开注册：字段与 Django User 对齐，密码不少于 8 位（与 UserSerializer 一致）。"""

    password = serializers.CharField(write_only=True, min_length=8, allow_blank=False)
    password_confirm = serializers.CharField(write_only=True, min_length=8, allow_blank=False)

    class Meta:
        model = UserInfo
        fields = (
            'username',
            'email',
            'password',
            'password_confirm',
            'first_name',
            'last_name',
        )

    def validate_username(self, value: str) -> str:
        value = (value or '').strip()
        if not value:
            raise serializers.ValidationError(_('Please enter username.'))
        if UserInfo.objects.filter(username=value).exists():
            raise serializers.ValidationError(_('This username is already in use.'))
        return value

    def validate_email(self, value: str) -> str:
        value = (value or '').strip()
        if not value:
            raise serializers.ValidationError(_('Please enter email address.'))
        if UserInfo.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(_('This email address is already registered.'))
        return value

    def validate(self, attrs):
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError({'password_confirm': _('Passwords do not match.')})
        return attrs

    def create(self, validated_data):
        validated_data.pop('password_confirm')
        password = validated_data.pop('password')
        validated_data['email'] = validated_data['email'].strip()
        return UserInfo.objects.create_user(
            password=password, is_active=False, **validated_data
        )


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ('id', 'code', 'name', 'description', 'sort_order')


class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Permission.objects.all(),
        required=False,
    )

    class Meta:
        model = Role
        fields = (
            'id',
            'created_at',
            'updated_at',
            'code',
            'name',
            'description',
            'data_scope',
            'is_active',
            'is_system',
            'permissions',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')


class RoleListSerializer(serializers.ModelSerializer):
    """列表用精简字段。"""

    class Meta:
        model = Role
        fields = ('id', 'code', 'name', 'data_scope', 'is_active', 'is_system')


class TenantSerializer(serializers.ModelSerializer):
    is_subscription_expired = serializers.BooleanField(read_only=True)
    active_member_count = serializers.SerializerMethodField()
    primary_admin_display = serializers.SerializerMethodField()

    class Meta:
        model = Tenant
        fields = (
            'id',
            'schema_name',
            'created_at',
            'updated_at',
            'name',
            'code',
            'address',
            'contact_name',
            'contact_phone',
            'contact_email',
            'primary_admin_username',
            'primary_admin_display',
            'is_active',
            'subscription_starts_at',
            'subscription_expires_at',
            'max_members',
            'storage_quota_mb',
            'storage_used_mb',
            'locked_reason',
            'is_subscription_expired',
            'active_member_count',
        )
        read_only_fields = (
            'id',
            'schema_name',
            'created_at',
            'updated_at',
            'primary_admin_display',
            'is_subscription_expired',
            'active_member_count',
        )

    def get_active_member_count(self, obj):
        return obj.active_member_count()

    def get_primary_admin_display(self, obj):
        return obj.primary_admin_username or None


class TenantMembershipSerializer(serializers.ModelSerializer):
    roles = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Role.objects.all(),
        required=False,
    )
    tenant_display = serializers.SerializerMethodField()
    user_display = serializers.SerializerMethodField()
    department_display = serializers.SerializerMethodField()
    reports_to_display = serializers.SerializerMethodField()
    invited_by_display = serializers.SerializerMethodField()
    roles_display = serializers.SerializerMethodField()

    class Meta:
        model = TenantMembership
        fields = (
            'id',
            'created_at',
            'updated_at',
            'user',
            'status',
            'title',
            'department',
            'reports_to',
            'invited_by',
            'roles',
            'roles_display',
            'tenant_display',
            'user_display',
            'department_display',
            'reports_to_display',
            'invited_by_display',
        )
        read_only_fields = (
            'id',
            'created_at',
            'updated_at',
            'roles_display',
            'tenant_display',
            'user_display',
            'department_display',
            'reports_to_display',
            'invited_by_display',
        )

    def get_reports_to_display(self, obj):
        if not obj.reports_to:
            return None
        return obj.reports_to.user.username

    def get_tenant_display(self, obj):
        reg = get_registry_tenant_for_connection()
        return reg.name if reg else None

    def get_user_display(self, obj):
        return obj.user.username

    def get_department_display(self, obj):
        if not obj.department:
            return None
        return obj.department.name

    def get_invited_by_display(self, obj):
        if not obj.invited_by:
            return None
        return obj.invited_by.username

    def get_roles_display(self, obj):
        return [role.name for role in obj.roles.all()]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        reg = get_registry_tenant_for_connection()
        status = attrs.get('status') or getattr(self.instance, 'status', None)
        if reg and status == MembershipStatus.ACTIVE and not reg.is_available:
            raise serializers.ValidationError({'status': _('This tenant is disabled or subscription expired.')})
        if reg and status == MembershipStatus.ACTIVE:
            is_new_active_member = self.instance is None or getattr(self.instance, 'status', None) != MembershipStatus.ACTIVE
            if is_new_active_member and not reg.can_add_member():
                raise serializers.ValidationError(
                    {'status': _('Member limit reached for this tenant (max: %(max_members)s).') % {'max_members': reg.max_members}}
                )
        return attrs


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = (
            'id',
            'created_at',
            'updated_at',
            'name',
            'parent',
            'manager',
            'sort_order',
            'is_active',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')

    def validate(self, attrs):
        attrs = super().validate(attrs)
        parent = attrs.get('parent') or getattr(self.instance, 'parent', None)
        if parent and self.instance and parent.pk == self.instance.pk:
            raise serializers.ValidationError({'parent': _('Department cannot be its own parent.')})
        return attrs


class TenantRegistrationApplicationSerializer(serializers.ModelSerializer):
    admin_password = serializers.CharField(write_only=True, min_length=8, allow_blank=False, required=False)

    class Meta:
        model = TenantRegistrationApplication
        fields = (
            'id',
            'created_at',
            'updated_at',
            'company_name',
            'company_code',
            'company_address',
            'contact_name',
            'contact_phone',
            'contact_email',
            'admin_username',
            'admin_email',
            'admin_first_name',
            'admin_last_name',
            'admin_phone',
            'admin_password',
            'requested_max_members',
            'requested_storage_quota_mb',
            'status',
            'reviewed_by',
            'reviewed_at',
            'reject_reason',
            'tenant',
        )
        read_only_fields = (
            'id',
            'created_at',
            'updated_at',
            'status',
            'reviewed_by',
            'reviewed_at',
            'reject_reason',
            'tenant',
        )

    def validate_company_code(self, value: str) -> str:
        value = (value or '').strip().lower()
        if not value:
            raise serializers.ValidationError(_('Please enter company code.'))
        schema_name = slug_to_schema_name(value)
        if Tenant.objects.filter(Q(code=value) | Q(schema_name=schema_name)).exists():
            raise serializers.ValidationError(_('This company code is already in use.'))
        if TenantRegistrationApplication.objects.filter(
            company_code=value,
            status=TenantApplicationStatus.PENDING,
        ).exists():
            raise serializers.ValidationError(_('This company code already has a pending application.'))
        return value

    def validate_admin_username(self, value: str) -> str:
        value = (value or '').strip()
        if not value:
            raise serializers.ValidationError(_('Please enter admin username.'))
        return value

    def validate_admin_email(self, value: str) -> str:
        value = (value or '').strip()
        if not value:
            raise serializers.ValidationError(_('Please enter admin email address.'))
        return value

    def validate(self, attrs):
        if self.instance is None and not attrs.get('admin_password'):
            raise serializers.ValidationError({'admin_password': _('Please enter initial admin password.')})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop('admin_password')
        validated_data['admin_password_hash'] = make_password(password)
        return super().create(validated_data)


class TenantApplicationReviewSerializer(serializers.Serializer):
    reject_reason = serializers.CharField(required=False, allow_blank=True, trim_whitespace=True)


def _set_user_roles(user, role_ids) -> None:
    if role_ids is None:
        return
    if getattr(user, 'user_kind', None) == UserKind.PLATFORM:
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.roles.set(role_ids)
        return
    m, _ = TenantMembership.objects.get_or_create(
        user=user,
        defaults={'status': MembershipStatus.ACTIVE},
    )
    m.roles.set(role_ids)


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, min_length=8, allow_blank=False)
    role_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Role.objects.filter(is_active=True),
        required=False,
        write_only=True,
    )
    roles = serializers.SerializerMethodField()
    user_kind = serializers.ChoiceField(choices=UserKind.choices, required=False, default=UserKind.TENANT)

    class Meta:
        model = UserInfo
        fields = (
            'id',
            'created_at',
            'updated_at',
            'username',
            'email',
            'password',
            'first_name',
            'last_name',
            'is_active',
            'is_staff',
            'is_superuser',
            'user_kind',
            'roles',
            'role_ids',
        )
        read_only_fields = ('id', 'created_at', 'updated_at', 'is_superuser')

    def get_roles(self, obj):
        if obj.user_kind == UserKind.TENANT:
            m = TenantMembership.objects.filter(user=obj, is_deleted=False).first()
            if not m:
                return []
            qs = m.roles.filter(is_active=True, is_deleted=False)
            return RoleListSerializer(qs, many=True).data
        try:
            qs = obj.rbac_profile.roles.filter(is_active=True)
            return RoleListSerializer(qs, many=True).data
        except UserProfile.DoesNotExist:
            return []

    def validate(self, attrs):
        attrs = super().validate(attrs)
        reg = get_registry_tenant_for_connection()
        user_kind = attrs.get('user_kind') or getattr(self.instance, 'user_kind', UserKind.TENANT)
        if user_kind == UserKind.TENANT and reg and not reg.is_available:
            raise serializers.ValidationError({'user_kind': _('This tenant is disabled or subscription expired.')})
        if self.instance is None and user_kind == UserKind.TENANT and reg and not reg.can_add_member():
            raise serializers.ValidationError(
                {'user_kind': _('Member limit reached for this tenant (max: %(max_members)s).') % {'max_members': reg.max_members}}
            )
        return attrs

    def create(self, validated_data):
        role_ids = validated_data.pop('role_ids', None)
        password = validated_data.pop('password', None)
        if not password:
            raise serializers.ValidationError({'password': _('Password is required when creating user.')})
        user = UserInfo.objects.create_user(password=password, **validated_data)
        _set_user_roles(user, role_ids)
        return user

    def update(self, instance, validated_data):
        role_ids = validated_data.pop('role_ids', None)
        password = validated_data.pop('password', None)
        user = super().update(instance, validated_data)
        if password:
            user.set_password(password)
            user.save(update_fields=['password'])
        _set_user_roles(user, role_ids)
        return user


class _MeTenantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ('id', 'code', 'name', 'is_active')


class MeSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    permission_codes = serializers.SerializerMethodField()
    memberships = serializers.SerializerMethodField()
    current_tenant = serializers.SerializerMethodField()

    class Meta:
        model = UserInfo
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'avatar_url',
            'gender',
            'phone',
            'is_staff',
            'is_superuser',
            'user_kind',
            'current_tenant',
            'memberships',
            'roles',
            'permission_codes',
        )
        read_only_fields = fields

    def get_current_tenant(self, obj):
        reg = resolve_tenant_for_rbac(obj, self.context.get('request'))
        if reg is None:
            return None
        return _MeTenantSerializer(reg).data

    def get_memberships(self, obj):
        if obj.user_kind != UserKind.TENANT:
            return []
        reg = get_registry_tenant_for_connection()
        ms = (
            obj.tenant_memberships.filter(is_deleted=False)
            .prefetch_related('roles', 'roles__permissions')
            .order_by('id')
        )
        out: list[dict] = []
        for m in ms:
            out.append(
                {
                    'id': m.id,
                    'status': m.status,
                    'title': m.title,
                    'tenant': _MeTenantSerializer(reg).data if reg else None,
                    'roles': RoleListSerializer(
                        m.roles.filter(is_active=True, is_deleted=False), many=True
                    ).data,
                }
            )
        return out

    def get_roles(self, obj):
        if obj.is_superuser:
            return []
        if obj.user_kind == UserKind.TENANT:
            req = self.context.get('request')
            if resolve_tenant_for_rbac(obj, req) is None:
                return []
            m = TenantMembership.objects.filter(user=obj, is_deleted=False).first()
            if not m:
                return []
            qs = m.roles.filter(is_active=True, is_deleted=False)
            return RoleListSerializer(qs, many=True).data
        try:
            qs = obj.rbac_profile.roles.filter(is_active=True)
            return RoleListSerializer(qs, many=True).data
        except UserProfile.DoesNotExist:
            return []

    def get_permission_codes(self, obj):
        if obj.is_superuser:
            return ['*']
        if obj.user_kind == UserKind.TENANT:
            req = self.context.get('request')
            if resolve_tenant_for_rbac(obj, req) is None:
                return []
            m = TenantMembership.objects.filter(user=obj, is_deleted=False).first()
            if not m:
                return []
            return sorted(m.get_permission_codes())
        try:
            return sorted(obj.rbac_profile.get_permission_codes())
        except UserProfile.DoesNotExist:
            return []


class MeUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserInfo
        fields = (
            'email',
            'first_name',
            'last_name',
            'avatar_url',
            'gender',
            'phone',
        )


class MePasswordChangeSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False, min_length=8)

    def validate_old_password(self, value):
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError(_('Current password is incorrect.'))
        return value

    def validate_new_password(self, value):
        password_validation.validate_password(value, self.context['request'].user)
        return value

    def save(self, **kwargs):
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        return user


class RBACTokenObtainPairSerializer(TokenObtainPairSerializer):
    """在 JWT 中附带权限代码与角色代码，便于前端路由与按钮控制。"""

    @classmethod
    def get_token(cls, user):
        from django.db import connection
        token = super().get_token(user)
        # 记录签发时所在的 schema，refresh 时用于切换回正确 schema
        token['schema_name'] = connection.schema_name
        if user.is_superuser:
            token['permissions'] = ['*']
            token['roles'] = ['superuser']
            return token
        if getattr(user, 'user_kind', None) == UserKind.TENANT:
            reg = get_registry_tenant_for_connection()
            m = (
                user.tenant_memberships.filter(is_deleted=False, status=MembershipStatus.ACTIVE)
                .order_by('id')
                .first()
            )
            if m and reg and reg.is_available:
                token['permissions'] = sorted(m.get_permission_codes())
                token['roles'] = list(
                    m.roles.filter(is_active=True, is_deleted=False).values_list('code', flat=True)
                )
                token['tenant_id'] = reg.id
            else:
                token['permissions'] = []
                token['roles'] = []
            return token
        try:
            profile = user.rbac_profile
            token['permissions'] = sorted(profile.get_permission_codes())
            token['roles'] = list(
                profile.roles.filter(is_active=True).values_list('code', flat=True)
            )
        except UserProfile.DoesNotExist:
            token['permissions'] = []
            token['roles'] = []
        return token


class TenantAwareTokenRefreshSerializer(TokenRefreshSerializer):
    """
    Refresh token 时按 JWT 内嵌的 schema_name 切换到正确租户 schema，
    避免 public schema 下找不到租户用户的 DoesNotExist 500 错误。
    """

    def validate(self, attrs):
        # 先解码 refresh token 取出 schema_name，不验证用户
        try:
            refresh = RefreshToken(attrs['refresh'])
        except TokenError as e:
            raise InvalidToken(e.args[0])

        schema_name = refresh.payload.get('schema_name', get_public_schema_name())

        if schema_name and schema_name != connection.schema_name:
            with schema_context(schema_name):
                return super().validate(attrs)
        return super().validate(attrs)
