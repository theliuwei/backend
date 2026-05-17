"""
将 TenantSiteNavItem.title 与同一条「菜单语言」下的翻译表文案对齐。

典型场景：language=en 的行主表 title 仍是中文，但 TenantSiteNavItemTranslation(language=en)
已是英文；独立站按语言拆行后应以主表 title 为准，本命令用翻译修正主表。

用法：
  python manage.py fix_nav_menu_titles_by_language
  python manage.py fix_nav_menu_titles_by_language --tenant-code nanjing-pengyaoze
  python manage.py fix_nav_menu_titles_by_language --dry-run
"""

from django.core.management.base import BaseCommand
from django_tenants.utils import schema_context

from api.models import TenantSiteNavItem, TenantSiteNavItemTranslation
from api.serializers import _normalize_language_code
from tenant_registry.models import Tenant


class Command(BaseCommand):
    help = (
        'Align TenantSiteNavItem.title with TenantSiteNavItemTranslation for the same '
        'language code as the row (fixes EN rows still storing Chinese in title).'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Only list changes, do not write.',
        )
        parser.add_argument(
            '--tenant-code',
            type=str,
            default='',
            help='Limit to sites under this tenant code.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        tenant_code = (options.get('tenant_code') or '').strip()

        if tenant_code:
            tenants = list(Tenant.objects.filter(code=tenant_code, is_deleted=False))
        else:
            tenants = list(Tenant.objects.filter(is_deleted=False))

        total_updated = 0
        for tenant in tenants:
            with schema_context(tenant.schema_name):
                updated = self._fix_schema(dry_run, tenant.schema_name)
                total_updated += updated

        if dry_run:
            self.stdout.write(self.style.WARNING(f'DRY-RUN: would update {total_updated} rows across {len(tenants)} tenant(s)'))
        else:
            self.stdout.write(self.style.SUCCESS(f'Updated {total_updated} TenantSiteNavItem.title values across {len(tenants)} tenant(s).'))

    def _fix_schema(self, dry_run: bool, schema_name: str) -> int:
        qs = (
            TenantSiteNavItem.objects.filter(is_deleted=False)
            .prefetch_related('translations')
        )

        updated = 0
        samples: list[tuple[int, str, str]] = []

        for item in qs.iterator(chunk_size=200):
            row_lang = _normalize_language_code(item.language or '')
            if not row_lang:
                continue

            match_tr = None
            for tr in item.translations.all():
                if getattr(tr, 'is_deleted', False):
                    continue
                if _normalize_language_code(tr.language) == row_lang:
                    match_tr = tr
                    break

            if not match_tr:
                continue
            want = (match_tr.title or '').strip()
            if not want:
                continue
            cur = (item.title or '').strip()
            if cur == want:
                continue

            samples.append((item.pk, cur, want))
            if not dry_run:
                TenantSiteNavItem.objects.filter(pk=item.pk).update(title=want)
            updated += 1

        if dry_run:
            for pk, cur, want in samples[:40]:
                self.stdout.write(f'  [{schema_name}] id={pk}: {cur!r} -> {want!r}')
            if len(samples) > 40:
                self.stdout.write(f'  ... and {len(samples) - 40} more')

        return updated
