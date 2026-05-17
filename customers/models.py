from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel


class Customer(BaseModel):
    """
    CRM customer company — lives in the tenant's own PostgreSQL schema.
    No tenant FK needed: django-tenants schema isolation provides the boundary.
    """

    class Currency(models.TextChoices):
        USD = 'USD', _('USD')
        EUR = 'EUR', _('EUR')
        CNY = 'CNY', _('CNY')

    company_name = models.CharField(
        _('Company Name'),
        max_length=200,
        help_text=_('Registered or trading name of the customer company.'),
    )
    contact_person = models.CharField(
        _('Contact Person'),
        max_length=100,
        blank=True,
        default='',
        help_text=_('Primary contact person at the customer company.'),
    )
    email = models.EmailField(
        _('Email'),
        blank=True,
        default='',
        db_index=True,
        help_text=_('Primary business email address.'),
    )
    phone = models.CharField(
        _('Phone'),
        max_length=50,
        blank=True,
        default='',
        help_text=_('Primary phone number.'),
    )
    country = models.CharField(
        _('Country'),
        max_length=100,
        blank=True,
        default='',
        help_text=_('Customer country or region.'),
    )
    address = models.TextField(
        _('Address'),
        blank=True,
        default='',
        help_text=_('Billing or shipping address.'),
    )
    tax_number = models.CharField(
        _('Tax Number'),
        max_length=100,
        blank=True,
        default='',
        help_text=_('VAT, tax, or company registration number.'),
    )
    credit_limit = models.DecimalField(
        _('Credit Limit'),
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text=_('Maximum approved credit amount.'),
    )
    currency = models.CharField(
        _('Currency'),
        max_length=3,
        choices=Currency.choices,
        default=Currency.USD,
        help_text=_('Default transaction currency for this customer.'),
    )
    is_active = models.BooleanField(
        _('Active'),
        default=True,
        db_index=True,
        help_text=_('Whether this customer is available for new business documents.'),
    )

    class Meta:
        ordering = ['company_name', 'id']
        verbose_name = _('Customer')
        verbose_name_plural = _('Customers')
        indexes = [
            models.Index(fields=['is_active'], name='idx_customer_active'),
            models.Index(fields=['company_name'], name='idx_customer_company'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['company_name'],
                condition=models.Q(is_deleted=False),
                name='uniq_customer_company_active',
            ),
        ]

    def __str__(self) -> str:
        return self.company_name
