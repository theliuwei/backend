from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django_tenants.models import DomainMixin, TenantMixin

from core.models import BaseModel
from users.models import TenantApplicationStatus


class Tenant(TenantMixin, BaseModel):
    """
    Public-schema row per customer company: maps Hostname → PostgreSQL schema_name.
    Business data lives only in the tenant schema, not here.
    """

    auto_create_schema = True
    auto_drop_schema = False

    name = models.CharField(_('Name'), max_length=200)
    code = models.SlugField(_('Tenant Code'), max_length=64, unique=True, db_index=True)
    address = models.TextField(_('Company Address'), blank=True, default='')
    contact_name = models.CharField(_('Contact Name'), max_length=100, blank=True, default='')
    contact_phone = models.CharField(_('Contact Phone'), max_length=32, blank=True, default='')
    contact_email = models.EmailField(_('Contact Email'), blank=True, default='')
    primary_admin_username = models.CharField(
        _('Primary Admin Username'),
        max_length=150,
        blank=True,
        default='',
        help_text=_('Filled after the admin user is created in the tenant schema (no cross-schema FK).'),
    )
    is_active = models.BooleanField(_('Active'), default=True, db_index=True)
    subscription_starts_at = models.DateTimeField(
        _('Subscription Start Time'),
        null=True,
        blank=True,
        db_index=True,
    )
    subscription_expires_at = models.DateTimeField(
        _('Subscription Expire Time'),
        null=True,
        blank=True,
        db_index=True,
        help_text=_('B2B SaaS: subscription is tracked per tenant, not per single user.'),
    )
    max_members = models.PositiveIntegerField(_('Max Members'), default=20)
    storage_quota_mb = models.PositiveIntegerField(_('Storage Quota (MB)'), default=1024)
    storage_used_mb = models.PositiveIntegerField(_('Storage Used (MB)'), default=0)
    locked_reason = models.CharField(_('Locked Reason'), max_length=200, blank=True, default='')

    class Meta:
        ordering = ['code', 'id']
        verbose_name = _('Tenant')
        verbose_name_plural = _('Tenants')

    def __str__(self) -> str:
        return f'{self.name} ({self.code})'

    @property
    def is_subscription_expired(self) -> bool:
        return bool(self.subscription_expires_at and self.subscription_expires_at <= timezone.now())

    @property
    def is_available(self) -> bool:
        return self.is_active and not self.is_subscription_expired and not self.is_deleted

    def active_member_count(self) -> int:
        from django_tenants.utils import schema_context
        from users.models import MembershipStatus, TenantMembership

        with schema_context(self.schema_name):
            return TenantMembership.objects.filter(
                status=MembershipStatus.ACTIVE,
                is_deleted=False,
                user__is_active=True,
                user__is_deleted=False,
            ).count()

    def can_add_member(self, extra_count: int = 1) -> bool:
        return self.active_member_count() + extra_count <= self.max_members

    def can_use_storage(self, add_mb: int = 0) -> bool:
        return self.storage_used_mb + max(add_mb, 0) <= self.storage_quota_mb


class Domain(DomainMixin):
    class Meta:
        verbose_name = _('Domain')
        verbose_name_plural = _('Domains')

    def __str__(self) -> str:
        return self.domain


class TenantRegistrationApplication(BaseModel):
    """Public registration for a new company; approved row creates a schema + domain."""

    company_name = models.CharField(_('Company Name'), max_length=200)
    company_code = models.SlugField(_('Company Code'), max_length=64, db_index=True)
    company_address = models.TextField(_('Company Address'), blank=True, default='')
    contact_name = models.CharField(_('Contact Name'), max_length=100, blank=True, default='')
    contact_phone = models.CharField(_('Contact Phone'), max_length=32, blank=True, default='')
    contact_email = models.EmailField(_('Contact Email'), blank=True, default='')
    admin_username = models.CharField(_('Admin Username'), max_length=150, db_index=True)
    admin_email = models.EmailField(_('Admin Email'), db_index=True)
    admin_first_name = models.CharField(_('Admin First Name'), max_length=150, blank=True, default='')
    admin_last_name = models.CharField(_('Admin Last Name'), max_length=150, blank=True, default='')
    admin_phone = models.CharField(_('Admin Phone'), max_length=32, blank=True, default='')
    admin_password_hash = models.CharField(_('Admin Password Hash'), max_length=128)
    requested_max_members = models.PositiveIntegerField(_('Requested Max Members'), default=20)
    requested_storage_quota_mb = models.PositiveIntegerField(_('Requested Storage Quota (MB)'), default=1024)
    status = models.CharField(
        _('Review Status'),
        max_length=16,
        choices=TenantApplicationStatus.choices,
        default=TenantApplicationStatus.PENDING,
        db_index=True,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_('Reviewed By'),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='reviewed_tenant_applications',
    )
    reviewed_at = models.DateTimeField(_('Reviewed At'), null=True, blank=True)
    reject_reason = models.TextField(_('Reject Reason'), blank=True, default='')
    tenant = models.OneToOneField(
        Tenant,
        verbose_name=_('Created Tenant'),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='registration_application',
    )

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = _('Tenant Registration Application')
        verbose_name_plural = _('Tenant Registration Applications')

    def __str__(self) -> str:
        return f'{self.company_name} ({self.get_status_display()})'
