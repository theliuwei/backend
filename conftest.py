"""
Pytest bootstrap for django-tenants tests.

Why this file is non-trivial:
    Django's stock ``setup_databases()`` is unaware of django-tenants' router,
    so it migrates every app in INSTALLED_APPS into the ``public`` schema.
    Apps listed only in TENANT_APPS (e.g. ``customers``, ``orders``) end up
    with a stray table in public, which then collides with the per-tenant
    ``CREATE TABLE`` issued by ``migrate_schemas`` for each new tenant.

    To keep ``public`` schema clean we drop those tenant-only tables right
    after ``setup_databases()`` so the first tenant's ``create_schema()``
    succeeds. Migration history rows for those apps are removed too, so
    ``migrate_schemas`` re-applies them inside each new tenant schema.
"""
import os

import django
import pytest

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.conf import settings  # noqa: E402
from django.test.utils import (  # noqa: E402
    setup_databases,
    setup_test_environment,
    teardown_databases,
    teardown_test_environment,
)

_DB_CFG = None


def _shared_app_labels() -> set[str]:
    return {dotted.split('.')[-1] for dotted in settings.SHARED_APPS}


def _purge_tenant_only_tables_from_public() -> None:
    """Drop tables and migration markers for apps that should live only in tenant schemas."""
    from django.apps import apps
    from django.db import connection

    shared = _shared_app_labels()
    tenant_only_labels: set[str] = set()
    tenant_only_tables: list[str] = []

    for model in apps.get_models():
        label = model._meta.app_label
        if label in shared:
            continue
        # Only look at apps that are in TENANT_APPS but not in SHARED_APPS
        # (django-tenants' INSTALLED_APPS = SHARED + tenant-only extras).
        tenant_only_labels.add(label)
        tenant_only_tables.append(model._meta.db_table)

    if not tenant_only_tables:
        return

    with connection.cursor() as cursor:
        cursor.execute('SET search_path TO public')
        for table in tenant_only_tables:
            cursor.execute(f'DROP TABLE IF EXISTS "{table}" CASCADE')
        cursor.execute(
            "DELETE FROM django_migrations WHERE app = ANY(%s)",
            [list(tenant_only_labels)],
        )


def pytest_sessionstart(session):
    global _DB_CFG
    setup_test_environment()
    force_recreate = os.environ.get('PYTEST_RECREATE_DB', '0') == '1'
    _DB_CFG = setup_databases(verbosity=0, interactive=False, keepdb=not force_recreate)
    _purge_tenant_only_tables_from_public()


def pytest_sessionfinish(session, exitstatus):
    teardown_databases(_DB_CFG, verbosity=0)
    teardown_test_environment()


@pytest.fixture(autouse=True)
def isolate_db():
    """
    Per-test cleanup is handled by tenant fixtures themselves: each fixture
    creates a tenant and tears it down with ``force_drop=True``, which drops
    the entire schema. No cross-test residue remains.
    """
    yield
