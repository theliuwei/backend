"""
为某个租户的独立站灌入隐私政策章节（TenantSitePrivacyPolicySection）。

- 幂等：按 (site, language, sort_order) 主轴 update_or_create；多次执行不会产生重复行。
- 可裁剪：用 --languages 控制写入哪些语言（默认 zh-hans / en / id / vi / fr，与独立站语言切换一致）。
- 默认载荷为 platform 同款 6 段官方文案；如需自定义请传 --json 指向自定义结构文件。

例：
    python manage.py seed_independent_site_privacy_policy --tenant-code nanjing-pengyaoze
    python manage.py seed_independent_site_privacy_policy --tenant-code nanjing-pengyaoze --languages en
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django_tenants.utils import schema_context

from api.models import TenantSite, TenantSitePrivacyPolicySection
from tenant_registry.models import Tenant

from .privacy_policy_default_sections_extra import (
    DEFAULT_SECTIONS_FR,
    DEFAULT_SECTIONS_ID,
    DEFAULT_SECTIONS_VI,
)

# 6-section privacy policy text supplied by the platform owner.
# 各语言段落顺序一致；admin 可以在 Django admin 里覆写翻译。
DEFAULT_SECTIONS_EN = [
    {
        'title': 'Prompt Clause',
        'body': (
            'This platform reminds you: please read and understand this statement '
            'carefully before using the services of the platform.'
        ),
    },
    {
        'title': 'Limitation Of Liability',
        'body': (
            'We are responsible for the content of our own uploads within the legal '
            'framework; we are not responsible for any statements made by users themselves.'
        ),
    },
    {
        'title': 'Privacy Policy',
        'body': (
            "We respect the protection of users' personal information. When you use the "
            'services provided by the platform, we will collect, use and share your personal '
            'information in accordance with this privacy policy. This privacy policy contains '
            'our terms for the collection, storage, use, sharing and protection of your '
            'personal information. We recommend that you read this policy in its entirety to '
            'help you understand how to maintain your privacy. If you have any questions about '
            'this privacy policy, you can contact us via the contact information published on '
            'the platform. If you do not agree to any content of this privacy policy, you shall '
            'immediately stop using the platform services. By continuing to use any of the '
            'services of the platform, you agree that we will lawfully collect, use, store and '
            'share your information in accordance with this privacy policy.'
        ),
    },
    {
        'title': 'Use Of Cookie',
        'body': (
            'To give you an easier access experience, when you visit our platform-related '
            'websites or use the services provided by the platform, we may use cookies, flash '
            'cookies, or other local storage provided by your browser or associated applications '
            '(collectively Cookies) to provide you with a personalized user experience and '
            'service. Please understand that some of our services can only be implemented by '
            'using cookies. You may modify the acceptance of cookies or refuse cookies if your '
            "browser or browser's additional services allow it, but this may affect your secure "
            'access to the platform-related websites and the services provided by the platform.'
        ),
    },
    {
        'title': 'Protection Of Your Personal Information',
        'body': (
            'In order to protect your information security, we strive to take all reasonable '
            'security measures to protect your information, in case of information leakage, '
            'damage or loss, including but not limited to SSL, information encryption storage, '
            'data center access control. We also strictly manage employees or outsourcers who '
            'may be exposed to your information, including but not limited to signing '
            'confidentiality agreements with them, taking different authority controls depending '
            'on the position, and monitoring their operations.'
        ),
    },
    {
        'title': 'Minor Protection',
        'body': (
            "We attach importance to the protection of minors' personal information. If you are "
            'a minor, we suggest that you ask your guardian to carefully read this privacy '
            'policy and use our services or provide information to us under the premise of '
            'obtaining the consent of your guardian.'
        ),
    },
]

DEFAULT_SECTIONS_ZH = [
    {
        'title': '提示条款',
        'body': (
            '本平台提醒您：在使用本平台服务前，请您仔细阅读并充分理解本声明的全部内容。'
        ),
    },
    {
        'title': '免责声明',
        'body': (
            '在法律框架内，我们仅对自身上传发布的内容负责；对于用户自行发表的言论及上传内容，'
            '本平台不承担相应责任。'
        ),
    },
    {
        'title': '隐私政策',
        'body': (
            '我们尊重并依法保护用户的个人信息。当您使用本平台提供的服务时，我们将依据本隐私政策'
            '收集、使用和共享您的个人信息。本隐私政策包含我们对您个人信息的收集、存储、使用、共享'
            '及保护的相关条款。建议您完整阅读本政策，帮助您了解如何维护自身隐私。如果您对本隐私政策'
            '存在任何疑问，欢迎通过本平台公布的联系方式与我们沟通。如果您不同意本隐私政策的任何内容，'
            '请立即停止使用本平台的服务。继续使用任何本平台服务，即视为您同意我们将按照本隐私政策'
            '合法收集、使用、存储和共享您的信息。'
        ),
    },
    {
        'title': 'Cookie 的使用',
        'body': (
            '为了让您拥有更便捷的访问体验，当您访问本平台相关网站或使用本平台服务时，我们可能会使用'
            'cookies、flash cookies 以及您的浏览器或关联应用提供的其他本地存储（统称 Cookies），'
            '为您提供更个性化的用户体验与服务。请您理解，部分服务必须借助 Cookies 才能实现。如果'
            '您的浏览器或浏览器附加服务允许，您可以修改对 Cookies 的接受程度，甚至拒绝 Cookies；'
            '但这可能影响您安全访问本平台相关网站以及本平台提供的服务。'
        ),
    },
    {
        'title': '个人信息的保护',
        'body': (
            '为保障您的信息安全，我们将尽力采取一切合理的安全措施保护您的信息，防止信息泄露、损坏或丢失，'
            '包括但不限于使用 SSL、信息加密存储、数据中心访问控制等手段。我们也会严格管理可能接触您信息'
            '的员工或外包人员，包括但不限于与其签署保密协议、根据岗位实施差异化权限控制并持续监控其操作。'
        ),
    },
    {
        'title': '未成年人保护',
        'body': (
            '我们高度重视未成年人个人信息的保护。如果您是未成年人，建议您请监护人仔细阅读本隐私政策，'
            '并在获得监护人同意后再使用我们的服务或向我们提供信息。'
        ),
    },
]


class Command(BaseCommand):
    help = 'Seed TenantSitePrivacyPolicySection rows for a tenant (idempotent).'

    def add_arguments(self, parser) -> None:
        parser.add_argument('--tenant-code', required=True, help='Tenant.code, e.g. nanjing-pengyaoze')
        parser.add_argument(
            '--languages',
            nargs='+',
            default=['zh-hans', 'en', 'id', 'vi', 'fr'],
            help='Languages to seed; default zh-hans en id vi fr.',
        )
        parser.add_argument(
            '--json',
            help=(
                'Optional path to a JSON file with shape '
                '{"zh-hans": [{title, body}, ...], "en": [...], "id": [...], ...}. '
                'When provided, overrides the built-in default content.'
            ),
        )

    def handle(self, *args, **options):
        tenant_code: str = options['tenant_code']
        languages: list[str] = options['languages']
        custom_json: str | None = options.get('json')

        tenant = Tenant.objects.filter(code=tenant_code, is_deleted=False).first()
        if tenant is None:
            raise CommandError(f'Tenant not found: {tenant_code}')

        with schema_context(tenant.schema_name):
            site = TenantSite.objects.filter(is_deleted=False).order_by('id').first()
            if site is None:
                raise CommandError(f'TenantSite not configured in schema for tenant: {tenant_code}')

            payload = self._load_payload(custom_json)
            for lang in languages:
                sections = payload.get(lang)
                if not sections:
                    self.stdout.write(self.style.WARNING(f'  - skip {lang}: no payload'))
                    continue
                self._seed_for_language(site, lang, sections)

        self.stdout.write(self.style.SUCCESS(
            f'OK: privacy policy seeded for tenant={tenant_code} languages={",".join(languages)}'
        ))

    def _load_payload(self, custom_json_path: str | None) -> dict[str, list[dict[str, str]]]:
        if not custom_json_path:
            return {
                'zh-hans': DEFAULT_SECTIONS_ZH,
                'en': DEFAULT_SECTIONS_EN,
                'id': DEFAULT_SECTIONS_ID,
                'vi': DEFAULT_SECTIONS_VI,
                'fr': DEFAULT_SECTIONS_FR,
            }

        path = Path(custom_json_path)
        if not path.exists():
            raise CommandError(f'JSON payload not found: {custom_json_path}')
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except json.JSONDecodeError as exc:
            raise CommandError(f'Invalid JSON: {exc}') from exc
        if not isinstance(data, dict):
            raise CommandError('JSON root must be an object keyed by language code.')
        return data

    @transaction.atomic
    def _seed_for_language(
        self,
        site: TenantSite,
        language: str,
        sections: list[dict[str, str]],
    ) -> None:
        for index, section in enumerate(sections):
            title = (section.get('title') or '').strip()
            body = (section.get('body') or '').strip()
            if not title or not body:
                continue
            TenantSitePrivacyPolicySection.objects.update_or_create(
                site=site,
                language=language,
                sort_order=index,
                defaults={
                    'title': title,
                    'body': body,
                    'is_visible': True,
                    'is_deleted': False,
                },
            )
        self.stdout.write(f'  + {language}: {len(sections)} sections written')
