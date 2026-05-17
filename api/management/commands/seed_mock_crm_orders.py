"""
询盘、报价（含明细）、销售订单（含明细）的演示数据。
依赖：各租户 schema 内已有 Customer / Product（见 seed_mock_customers、seed_mock_products --all-tenant-schemas）。
重复执行会先清理同一租户内 subject/单号以 DEMO 前缀标记的旧行，再写入，保证幂等。
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django_tenants.utils import schema_context

from api.models import Inquiry, Quotation, QuotationItem
from customers.models import Customer
from orders.models import Order, OrderItem
from products.models import Product
from tenant_registry.models import Tenant

# 与 seed_mock_customers 中分配客户的租户一致
TENANT_CODES = [
    'ningbo_huaxin_export',
    'shenzhen_bright_tech',
    'guangzhou_ocean_trade',
    'yiwu_global_supply',
    'hangzhou_silkroad',
    'xiamen_sea_star',
    'qingdao_harbor_machinery',
    'suzhou_precision_export',
    'foshan_homeware',
    'wenzhou_new_energy',
    'dongguan_smart_factory',
]

INQUIRY_STATUS_ROTATION = [
    Inquiry.Status.NEW,
    Inquiry.Status.CONTACTED,
    Inquiry.Status.QUOTED,
    Inquiry.Status.WON,
    Inquiry.Status.INVALID,
    Inquiry.Status.NEW,
    Inquiry.Status.CONTACTED,
    Inquiry.Status.QUOTED,
]


class Command(BaseCommand):
    help = '写入询盘、报价、订单演示数据（按租户 schema；可重复执行）。'

    def handle(self, *args, **options):
        tenants = list(Tenant.objects.filter(code__in=TENANT_CODES, is_deleted=False).order_by('id'))
        if not tenants:
            self.stderr.write(self.style.WARNING('未找到租户，请先执行 seed_mock_companies。'))
            return

        total_inq = total_qt = total_ord = 0
        for tenant in tenants:
            with schema_context(tenant.schema_name):
                n1, n2, n3 = self._seed_one_schema(tenant)
                total_inq += n1
                total_qt += n2
                total_ord += n3

        self.stdout.write(
            self.style.SUCCESS(
                f'完成：{len(tenants)} 个租户；询盘 {total_inq} 条，报价 {total_qt} 条，订单 {total_ord} 条（含行项目）。'
            )
        )

    def _seed_one_schema(self, tenant: Tenant) -> tuple[int, int, int]:
        User = get_user_model()
        assignee = User.objects.filter(is_active=True, is_staff=True).order_by('-is_superuser', 'id').first()

        customers = list(Customer.objects.order_by('id')[:12])
        products = list(
            Product.objects.filter(status=Product.Status.ACTIVE).order_by('id')[:12]
        )
        if not customers or not products:
            self.stdout.write(
                self.style.WARNING(
                    f'跳过 schema={tenant.schema_name}：需要先有客户与上架产品（seed_mock_customers / seed_mock_products）。'
                )
            )
            return (0, 0, 0)

        with transaction.atomic():
            OrderItem.objects.filter(order__order_number__startswith='DEMO-SO-').delete()
            Order.objects.filter(order_number__startswith='DEMO-SO-').delete()
            QuotationItem.objects.filter(quotation__quote_no__startswith='DEMO-QT-').delete()
            Quotation.objects.filter(quote_no__startswith='DEMO-QT-').delete()
            Inquiry.objects.filter(subject__startswith='[DEMO]').delete()

            inquiries: list[Inquiry] = []
            for i in range(min(8, len(customers))):
                c = customers[i]
                st = INQUIRY_STATUS_ROTATION[i % len(INQUIRY_STATUS_ROTATION)]
                p = products[i % len(products)]
                subj = f'[DEMO] RFQ #{i + 1:02d} — {tenant.code}'
                inq = Inquiry.objects.create(
                    customer=c,
                    subject=subj,
                    product_name=p.name[:200],
                    message='Please advise MOQ, lead time and best EXW/FOB price for industrial automation parts.',
                    country=c.country or 'United States',
                    source=['Website', 'Alibaba', 'Fair', 'Email'][i % 4],
                    status=st,
                    assignee=assignee,
                )
                inquiries.append(inq)

            # 3 张报价，挂在不同询盘与客户上
            quote_count = 0
            for j in range(3):
                if j >= len(inquiries):
                    break
                inq = inquiries[j]
                cust = inq.customer
                if cust is None:
                    continue
                quote_no = f'DEMO-QT-{tenant.pk:05d}-{j + 1:02d}'
                q = Quotation.objects.create(
                    customer=cust,
                    inquiry=inq,
                    quote_no=quote_no,
                    currency='USD',
                    total_amount=Decimal('0.00'),
                    trade_term='FOB Shanghai' if j % 2 == 0 else 'CIF',
                    status=[Quotation.Status.DRAFT, Quotation.Status.SENT, Quotation.Status.CONFIRMED][j],
                    valid_until=date.today() + timedelta(days=21 + j * 5),
                    owner=assignee,
                )
                p1, p2 = products[j % len(products)], products[(j + 1) % len(products)]
                u1, u2 = Decimal('1250.00'), Decimal('890.50')
                qn1, qn2 = 2, 1
                line_total = u1 * qn1 + u2 * qn2
                QuotationItem.objects.create(
                    quotation=q,
                    product=p1,
                    product_name=p1.name,
                    sku=p1.sku,
                    quantity=qn1,
                    unit_price=u1,
                    total_price=u1 * qn1,
                )
                QuotationItem.objects.create(
                    quotation=q,
                    product=p2,
                    product_name=p2.name,
                    sku=p2.sku,
                    quantity=qn2,
                    unit_price=u2,
                    total_price=u2 * qn2,
                )
                q.total_amount = line_total
                q.save(update_fields=['total_amount'])
                quote_count += 1

            # 2 张订单
            order_count = 0
            for k in range(2):
                if k + 1 >= len(customers):
                    break
                c = customers[k]
                p_a, p_b = products[k % len(products)], products[(k + 3) % len(products)]
                order_number = f'DEMO-SO-{tenant.pk:05d}-{k + 1:03d}'
                unit_a, unit_b = Decimal('2100.00'), Decimal('450.00')
                qty_a, qty_b = 1, 4
                sub_a = unit_a * qty_a
                sub_b = unit_b * qty_b
                freight = Decimal('350.00') if k == 0 else Decimal('0.00')
                total = sub_a + sub_b + freight

                order = Order.objects.create(
                    order_number=order_number,
                    customer=c,
                    incoterm=Order.Incoterm.FOB if k == 0 else Order.Incoterm.CIF,
                    port_of_loading='Shanghai' if k == 0 else 'Ningbo',
                    port_of_destination='Hamburg' if k == 0 else 'Los Angeles',
                    currency='USD',
                    exchange_rate=Decimal('1.0000'),
                    freight_charge=freight,
                    insurance_charge=Decimal('0.00'),
                    total_amount=total,
                    payment_terms='T/T 30% deposit, 70% before shipment.',
                    status=Order.Status.CONFIRMED if k == 0 else Order.Status.SHIPPED,
                )
                OrderItem.objects.create(
                    order=order,
                    product=p_a,
                    quantity=qty_a,
                    unit_price=unit_a,
                    subtotal=sub_a,
                )
                OrderItem.objects.create(
                    order=order,
                    product=p_b,
                    quantity=qty_b,
                    unit_price=unit_b,
                    subtotal=sub_b,
                )
                order_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"schema={tenant.schema_name}: 询盘 {len(inquiries)}，报价 {quote_count}，订单 {order_count}"
            )
        )
        return (len(inquiries), quote_count, order_count)
