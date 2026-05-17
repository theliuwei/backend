from django.core.management.base import BaseCommand
from django_tenants.utils import schema_context

from api.models import TenantPartnerCompany
from tenant_registry.models import Tenant
from tenant_registry.utils import slug_to_schema_name


PARTNER_COMPANIES = [
    ('ALLEN BRADLEY PLC Products', 'Allen Bradley', 'United States', 'https://www.rockwellautomation.com'),
    ('PEPPERL FUCHS Isolated Barrier', 'Pepperl+Fuchs', 'Germany', 'https://www.pepperl-fuchs.com'),
    ('YOKOGAWA Instruments', 'Yokogawa', 'Japan', 'https://www.yokogawa.com'),
    ('Endress+Hauser Instruments', 'Endress+Hauser', 'Switzerland', 'https://www.endress.com'),
    ('MTL Instruments', 'MTL', 'United Kingdom', 'https://www.eaton.com'),
    ('ASCO Solenoid Valve', 'ASCO', 'United States', 'https://www.emerson.com'),
    ('Rosemount PH Sensors', 'Rosemount', 'United States', 'https://www.emerson.com'),
    ('Bently Nevada Proximity Probe', 'Bently Nevada', 'United States', 'https://www.bakerhughes.com'),
    ('Bently Nevada Vibration Monitoring System', 'Bently Nevada', 'United States', 'https://www.bakerhughes.com'),
    ('AUMA Actuator Parts', 'AUMA', 'Germany', 'https://www.auma.com'),
    ('ABB Valve Positioner', 'ABB', 'Switzerland', 'https://global.abb'),
    ('HONEYWELL Transmitter', 'Honeywell', 'United States', 'https://www.honeywell.com'),
    ('VEGA Level Meter', 'VEGA', 'Germany', 'https://www.vega.com'),
    ('EMERSON TREX Device Communicator', 'Emerson', 'United States', 'https://www.emerson.com'),
    ('SIEMENS Transmitter', 'Siemens', 'Germany', 'https://www.siemens.com'),
    ('SICK Instruments', 'SICK', 'Germany', 'https://www.sick.com'),
    ('SMC Instruments', 'SMC', 'Japan', 'https://www.smcworld.com'),
    ('IFM Sensor', 'IFM', 'Germany', 'https://www.ifm.com'),
    ('Beckhoff PLC Module', 'Beckhoff', 'Germany', 'https://www.beckhoff.com'),
    ('Festo Cylinder & Fittings', 'Festo', 'Germany', 'https://www.festo.com'),
]


class Command(BaseCommand):
    help = 'Seed mock partner companies for tenant independent site testing.'

    def add_arguments(self, parser):
        parser.add_argument('--tenant-code', default='nanjing-pengyaoze')
        parser.add_argument('--tenant-name', default='南京鹏耀泽商贸有限公司')

    def handle(self, *args, **options):
        tenant_code = options['tenant_code']
        tenant_name = options['tenant_name']
        schema_name = slug_to_schema_name(tenant_code)
        tenant, _ = Tenant.objects.update_or_create(
            code=tenant_code,
            defaults={'schema_name': schema_name, 'name': tenant_name, 'is_active': True},
        )

        created_count = 0
        updated_count = 0
        with schema_context(tenant.schema_name):
            for index, (name, short_name, country, website) in enumerate(PARTNER_COMPANIES, start=1):
                _, created = TenantPartnerCompany.objects.update_or_create(
                    name=name,
                    defaults={
                        'short_name': short_name,
                        'country': country,
                        'website': website,
                        'contact_name': f'{short_name} Sales',
                        'contact_email': f'sales{index}@partner-demo.test',
                        'contact_phone': f'+86-025-88{index:04d}',
                        'address': f'{country} authorized distribution partner',
                        'description': f'Mock partner company for {name} independent site category.',
                        'is_active': True,
                    },
                )
                created_count += int(created)
                updated_count += int(not created)

        self.stdout.write(
            self.style.SUCCESS(
                f'Seeded partner companies for {tenant.name} (schema={tenant.schema_name}): '
                f'created={created_count}, updated={updated_count}'
            )
        )
