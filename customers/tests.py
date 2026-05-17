"""
Multi-tenant isolation tests for the Customer CRM endpoint.

Architecture: django-tenants PostgreSQL schema isolation.
Each Tenant row creates its own PostgreSQL schema; Customer rows in schema A
are completely invisible from schema B without any filter code in views.
"""
import uuid

import pytest
from django_tenants.utils import get_public_schema_name, schema_context
from rest_framework import status
from rest_framework.test import APIClient

from customers.models import Customer
from tenant_registry.models import Domain, Tenant


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_tenant(suffix: str = '') -> Tenant:
    """Create a Tenant + primary Domain inside the public schema."""
    with schema_context(get_public_schema_name()):
        schema = f'test_{suffix}_{uuid.uuid4().hex[:8]}'
        tenant = Tenant.objects.create(
            schema_name=schema,
            name=f'Tenant {suffix}',
            code=f'tenant-{suffix}-{uuid.uuid4().hex[:8]}',
            is_active=True,
        )
        Domain.objects.create(
            domain=f'{schema}.localhost',
            tenant=tenant,
            is_primary=True,
        )
    return tenant


def _make_superuser(username_suffix: str = ''):
    from users.models import UserInfo
    return UserInfo.objects.create_superuser(
        username=f'admin-{username_suffix}-{uuid.uuid4().hex[:8]}',
        password='Test@123456',
        email=f'admin-{username_suffix}-{uuid.uuid4().hex[:8]}@example.com',
    )


def _tenant_client(tenant: Tenant, user=None) -> APIClient:
    """
    APIClient whose requests are routed to `tenant`'s schema via the
    SERVER_NAME header (picked up by TenantMainMiddleware).
    """
    client = APIClient()
    domain = tenant.domains.filter(is_primary=True).first()
    client.defaults['SERVER_NAME'] = domain.domain if domain else f'{tenant.schema_name}.localhost'
    if user is not None:
        client.force_authenticate(user=user)
    return client


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def tenant_a():
    t = _make_tenant('a')
    yield t
    t.delete(force_drop=True)


@pytest.fixture()
def tenant_b():
    t = _make_tenant('b')
    yield t
    t.delete(force_drop=True)


@pytest.fixture()
def user_a(tenant_a):
    with schema_context(tenant_a.schema_name):
        return _make_superuser('a')


@pytest.fixture()
def user_b(tenant_b):
    with schema_context(tenant_b.schema_name):
        return _make_superuser('b')


@pytest.fixture()
def client_a(tenant_a, user_a):
    return _tenant_client(tenant_a, user_a)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_tenant_a_cannot_see_tenant_b_customers(tenant_a, tenant_b, client_a):
    """Schema isolation: tenant_a's API client must not see tenant_b's rows."""
    with schema_context(tenant_a.schema_name):
        Customer.objects.create(company_name='A Corp', currency='USD')

    with schema_context(tenant_b.schema_name):
        customer_b = Customer.objects.create(company_name='B Corp', currency='USD')

    response = client_a.get('/api/v1/customers/')
    assert response.status_code == status.HTTP_200_OK

    result_ids = {item['id'] for item in response.data['results']}
    assert customer_b.id not in result_ids, (
        'Tenant B customer must be invisible when accessed through tenant A schema'
    )
    assert len(result_ids) == 1, "Only tenant A's own customer should appear"


@pytest.mark.django_db(transaction=True)
def test_no_tenant_context_returns_empty(tenant_a, user_a):
    """Unauthenticated requests to the customer endpoint must return 401/403."""
    with schema_context(tenant_a.schema_name):
        Customer.objects.create(company_name='A Corp', currency='USD')

    anon_client = _tenant_client(tenant_a)  # no user → anonymous
    response = anon_client.get('/api/v1/customers/')
    assert response.status_code in (
        status.HTTP_401_UNAUTHORIZED,
        status.HTTP_403_FORBIDDEN,
    ), f'Expected 401/403 for anonymous request, got {response.status_code}'


@pytest.mark.django_db(transaction=True)
def test_create_customer_auto_sets_tenant(tenant_a, client_a):
    """
    POSTing a customer through tenant_a's client stores the row in tenant_a's
    schema; querying from a different schema returns zero rows.
    """
    payload = {'company_name': 'Schema Test Co', 'currency': 'USD'}
    response = client_a.post('/api/v1/customers/', payload, format='json')
    assert response.status_code == status.HTTP_201_CREATED, response.data

    with schema_context(tenant_a.schema_name):
        assert Customer.objects.filter(company_name='Schema Test Co').exists()

    tenant_b = _make_tenant('b_check')
    try:
        with schema_context(tenant_b.schema_name):
            assert not Customer.objects.filter(company_name='Schema Test Co').exists(), (
                'Row must not bleed into another tenant schema'
            )
    finally:
        tenant_b.delete(force_drop=True)


@pytest.mark.django_db(transaction=True)
def test_duplicate_company_name_same_tenant_blocked(tenant_a, client_a):
    """
    Two POSTs with the same company_name in the same tenant schema must
    result in HTTP 400 on the second request (app-level uniqueness validation).
    """
    payload = {'company_name': 'Duplicate Corp', 'currency': 'USD'}

    first = client_a.post('/api/v1/customers/', payload, format='json')
    assert first.status_code == status.HTTP_201_CREATED, first.data

    second = client_a.post('/api/v1/customers/', payload, format='json')
    assert second.status_code == status.HTTP_400_BAD_REQUEST, (
        f'Expected 400 for duplicate company_name, got {second.status_code}: {second.data}'
    )
    assert 'company_name' in second.data
