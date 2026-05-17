"""
开发期破坏性恢复：重建 public schema 并执行 django-tenants 迁移。
仅用于本地/测试库。线上严禁使用。
"""

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import connection
from django.utils.translation import gettext as _


class Command(BaseCommand):
    help = _('Destructive: drop public schema (PostgreSQL) and run migrate_schemas (development only).')

    def add_arguments(self, parser):
        parser.add_argument(
            '--yes',
            action='store_true',
            help=_('Required confirmation flag; without it this command only prints planned actions.'),
        )

    def handle(self, *args, **options):
        if connection.vendor != 'postgresql':
            raise CommandError(_('This command supports PostgreSQL only.'))

        db_name = settings.DATABASES['default']['NAME']
        self.stdout.write(
            self.style.WARNING(
                _('Target database: %(db_name)s — will DROP SCHEMA public CASCADE and recreate.')
                % {'db_name': db_name}
            )
        )

        if not options['yes']:
            self.stdout.write(
                self.style.NOTICE(
                    _('\nMissing --yes, dry run only. Re-run to execute:')
                    + '\n  python manage.py reset_database --yes'
                )
            )
            return

        with connection.cursor() as cursor:
            cursor.execute('DROP SCHEMA IF EXISTS public CASCADE')
            cursor.execute('CREATE SCHEMA public')
            cursor.execute('GRANT ALL ON SCHEMA public TO PUBLIC')

        self.stdout.write(_('Running migrate_schemas --shared then tenant migrations...'))
        call_command('migrate_schemas', '--shared', interactive=False, verbosity=1)
        call_command('migrate_schemas', interactive=False, verbosity=1)
        self.stdout.write(self.style.SUCCESS(_('Database reset completed.')))
