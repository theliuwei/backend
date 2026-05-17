from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

from core.models import BaseModel


class Order(BaseModel):
    """Tenant-scoped export sales order."""

    class Incoterm(models.TextChoices):
        EXW = 'EXW', _('EXW')
        FCA = 'FCA', _('FCA')
        FOB = 'FOB', _('FOB')
        CFR = 'CFR', _('CFR')
        CIF = 'CIF', _('CIF')
        CPT = 'CPT', _('CPT')
        CIP = 'CIP', _('CIP')
        DDP = 'DDP', _('DDP')

    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        CONFIRMED = 'confirmed', _('Confirmed')
        IN_PRODUCTION = 'in_production', _('In Production')
        SHIPPED = 'shipped', _('Shipped')
        COMPLETED = 'completed', _('Completed')
        CANCELLED = 'cancelled', _('Cancelled')

    order_number = models.CharField(
        _('Order Number'),
        max_length=50,
        unique=True,
        db_index=True,
        help_text=_('Unique sales order number.'),
    )
    customer = models.ForeignKey(
        'customers.Customer',
        verbose_name=_('Customer'),
        on_delete=models.PROTECT,
        related_name='orders',
        help_text=_('Customer placing this order.'),
    )
    order_date = models.DateTimeField(
        _('Order Date'),
        default=timezone.now,
        db_index=True,
        help_text=_('Date and time the order was created or confirmed.'),
    )
    incoterm = models.CharField(
        _('Incoterm'),
        max_length=3,
        choices=Incoterm.choices,
        default=Incoterm.FOB,
        help_text=_('International trade term for this order.'),
    )
    port_of_loading = models.CharField(
        _('Port of Loading'),
        max_length=100,
        blank=True,
        default='',
        help_text=_('Departure port or place of loading.'),
    )
    port_of_destination = models.CharField(
        _('Port of Destination'),
        max_length=100,
        blank=True,
        default='',
        help_text=_('Destination port or place of delivery.'),
    )
    currency = models.CharField(
        _('Currency'),
        max_length=3,
        default='USD',
        help_text=_('Settlement currency for this order.'),
    )
    exchange_rate = models.DecimalField(
        _('Exchange Rate'),
        max_digits=10,
        decimal_places=4,
        default=1,
        help_text=_('Exchange rate against the tenant base currency.'),
    )
    freight_charge = models.DecimalField(
        _('Freight Charge'),
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text=_('Freight charge included in the order total.'),
    )
    insurance_charge = models.DecimalField(
        _('Insurance Charge'),
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text=_('Insurance charge included in the order total.'),
    )
    total_amount = models.DecimalField(
        _('Total Amount'),
        max_digits=14,
        decimal_places=2,
        default=0,
        help_text=_('Total order amount including lines and charges.'),
    )
    payment_terms = models.TextField(
        _('Payment Terms'),
        blank=True,
        default='',
        help_text=_('Payment terms and collection notes.'),
    )
    shipping_marks = models.TextField(
        _('Shipping Marks'),
        blank=True,
        default='',
        help_text=_('Shipping marks printed on cartons or documents.'),
    )
    status = models.CharField(
        _('Status'),
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
        help_text=_('Current order fulfillment status.'),
    )
    history = HistoricalRecords()

    class Meta:
        ordering = ['-order_date', '-id']
        verbose_name = _('Order')
        verbose_name_plural = _('Orders')
        indexes = [
            models.Index(fields=['status'], name='idx_order_status'),
            models.Index(fields=['order_date'], name='idx_order_date'),
        ]

    def __str__(self) -> str:
        return self.order_number


class OrderItem(BaseModel):
    """Line item for an export sales order."""

    order = models.ForeignKey(
        Order,
        verbose_name=_('Order'),
        on_delete=models.CASCADE,
        related_name='items',
        help_text=_('Order that owns this line item.'),
    )
    product = models.ForeignKey(
        'products.Product',
        verbose_name=_('Product'),
        on_delete=models.PROTECT,
        related_name='order_items',
        help_text=_('Ordered product.'),
    )
    quantity = models.PositiveIntegerField(
        _('Quantity'),
        default=1,
        help_text=_('Ordered quantity.'),
    )
    unit_price = models.DecimalField(
        _('Unit Price'),
        max_digits=12,
        decimal_places=2,
        default=0,
        help_text=_('Unit selling price.'),
    )
    subtotal = models.DecimalField(
        _('Subtotal'),
        max_digits=14,
        decimal_places=2,
        default=0,
        help_text=_('Line subtotal, usually quantity multiplied by unit price.'),
    )

    class Meta:
        ordering = ['order_id', 'id']
        verbose_name = _('Order Item')
        verbose_name_plural = _('Order Items')

    def __str__(self) -> str:
        return f'{self.order_id}:{self.product_id}'
