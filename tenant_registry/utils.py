from __future__ import annotations

import re
from typing import TYPE_CHECKING

from django.db import connection
from django_tenants.utils import get_public_schema_name, get_tenant_model

if TYPE_CHECKING:
    from tenant_registry.models import Tenant


def slug_to_schema_name(code: str) -> str:
    """PostgreSQL schema name: lowercase [a-z0-9_], max 63 chars."""
    s = re.sub(r'[^a-z0-9_]', '_', (code or '').lower()).strip('_')
    if not s:
        s = 'tenant'
    if s[0].isdigit():
        s = 't_' + s
    return s[:63]


def get_registry_tenant_for_connection() -> Tenant | None:
    """Return the public-registry row for the PostgreSQL schema active on this connection."""
    if connection.schema_name == get_public_schema_name():
        return None
    model = get_tenant_model()
    return model.objects.filter(schema_name=connection.schema_name).first()
