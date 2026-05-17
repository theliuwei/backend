from django.db import models
from django.utils.translation import gettext_lazy as _

from customers.models import Customer
from core.models import BaseModel


class Inquiry(BaseModel):
    class Status(models.TextChoices):
        NEW = 'new', _('New')
        CONTACTED = 'contacted', _('Contacted')
        QUOTED = 'quoted', _('Quoted')
        WON = 'won', _('Won')
        INVALID = 'invalid', _('Invalid')

    customer = models.ForeignKey(
        Customer,
        verbose_name=_('Customer'),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='inquiries',
    )
    subject = models.CharField(_('Inquiry Subject'), max_length=240)
    product_name = models.CharField(_('Product Name'), max_length=240, blank=True, default='')
    message = models.TextField(_('Inquiry Message'), blank=True, default='')
    country = models.CharField(_('Country/Region'), max_length=120, blank=True, default='')
    source = models.CharField(_('Source'), max_length=120, blank=True, default='Website')
    status = models.CharField(_('Status'), max_length=20, choices=Status.choices, default=Status.NEW)
    assignee = models.ForeignKey(
        'users.UserInfo',
        verbose_name=_('Assignee'),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_inquiries',
    )

    class Meta:
        ordering = ['-created_at', 'id']
        verbose_name = _('Inquiry')
        verbose_name_plural = _('Inquiries')

    def __str__(self) -> str:
        return self.subject


class Quotation(BaseModel):
    class Status(models.TextChoices):
        DRAFT = 'draft', _('Draft')
        SENT = 'sent', _('Sent')
        CONFIRMED = 'confirmed', _('Confirmed')
        WON = 'won', _('Won')
        LOST = 'lost', _('Lost')

    customer = models.ForeignKey(
        Customer,
        verbose_name=_('Customer'),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='quotations',
    )
    inquiry = models.ForeignKey(
        Inquiry,
        verbose_name=_('Related Inquiry'),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='quotations',
    )
    quote_no = models.CharField(_('Quote Number'), max_length=64, unique=True, db_index=True)
    currency = models.CharField(_('Currency'), max_length=12, default='USD')
    total_amount = models.DecimalField(_('Total Amount'), max_digits=12, decimal_places=2, default=0)
    trade_term = models.CharField(_('Trade Term'), max_length=120, blank=True, default='')
    status = models.CharField(_('Status'), max_length=20, choices=Status.choices, default=Status.DRAFT)
    valid_until = models.DateField(_('Valid Until'), null=True, blank=True)
    owner = models.ForeignKey(
        'users.UserInfo',
        verbose_name=_('Owner'),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='owned_quotations',
    )

    class Meta:
        ordering = ['-created_at', 'id']
        verbose_name = _('Quotation')
        verbose_name_plural = _('Quotations')

    def __str__(self) -> str:
        return self.quote_no


class QuotationItem(BaseModel):
    quotation = models.ForeignKey(
        Quotation,
        verbose_name=_('Quotation'),
        on_delete=models.CASCADE,
        related_name='items',
    )
    product = models.ForeignKey(
        'products.Product',
        verbose_name=_('Product'),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='quotation_items',
    )
    product_name = models.CharField(_('Product Name'), max_length=240)
    sku = models.CharField('型号/SKU', max_length=120, blank=True, default='')
    quantity = models.PositiveIntegerField(_('Quantity'), default=1)
    unit_price = models.DecimalField(_('Unit Price'), max_digits=12, decimal_places=2, default=0)
    total_price = models.DecimalField(_('Subtotal'), max_digits=12, decimal_places=2, default=0)
    remark = models.CharField(_('Remark'), max_length=240, blank=True, default='')

    class Meta:
        ordering = ['quotation_id', 'id']
        verbose_name = _('Quotation Item')
        verbose_name_plural = _('Quotation Items')

    def __str__(self) -> str:
        return self.product_name


class VATRate(BaseModel):
    """Tax rate configuration by country/region + date range."""
    country_code = models.CharField(_('Country Code'), max_length=8, db_index=True)
    name = models.CharField(_('VAT Name'), max_length=100)
    rate = models.DecimalField(_('VAT Rate (%)'), max_digits=5, decimal_places=2)
    is_price_included_default = models.BooleanField(_('Default Tax Included'), default=False)
    effective_from = models.DateField(_('Effective From'))
    effective_to = models.DateField(_('Effective To'), null=True, blank=True)
    is_active = models.BooleanField(_('Active'), default=True, db_index=True)

    class Meta:
        verbose_name = _('VAT Rate')
        verbose_name_plural = _('VAT Rates')
        ordering = ['country_code', '-effective_from', '-id']

    def __str__(self) -> str:
        return f'{self.country_code}:{self.rate}%'


class ConsentLog(BaseModel):
    """Record user consent operations for GDPR/compliance."""

    class ConsentType(models.TextChoices):
        COOKIE = 'cookie', _('Cookie Consent')
        PRIVACY_POLICY = 'privacy_policy', _('Privacy Policy')
        MARKETING = 'marketing', _('Marketing Consent')
        TERMS = 'terms', _('Terms Agreement')

    class Action(models.TextChoices):
        ACCEPTED = 'accepted', _('Accepted')
        REVOKED = 'revoked', _('Revoked')
        UPDATED = 'updated', _('Updated')

    user = models.ForeignKey(
        'users.UserInfo',
        verbose_name=_('User'),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='consent_logs',
    )
    consent_type = models.CharField(_('Consent Type'), max_length=32, choices=ConsentType.choices, db_index=True)
    action = models.CharField(_('Action'), max_length=16, choices=Action.choices, db_index=True)
    policy_version = models.CharField(_('Policy Version'), max_length=50, blank=True, default='')
    ip_address = models.GenericIPAddressField(_('IP Address'), null=True, blank=True)
    user_agent = models.CharField('User Agent', max_length=500, blank=True, default='')
    metadata = models.JSONField(_('Metadata'), default=dict, blank=True)

    class Meta:
        verbose_name = _('Consent Log')
        verbose_name_plural = _('Consent Logs')
        ordering = ['-created_at', '-id']


class TenantSite(BaseModel):
    """Independent website configuration (one logical site per tenant schema)."""

    domain = models.CharField(_('Domain'), max_length=255, blank=True, default='')
    site_name = models.CharField(_('Site Name'), max_length=120, blank=True, default='')
    logo_url = models.URLField(_('Logo URL'), max_length=500, blank=True, default='')
    default_language = models.CharField(_('Default Language'), max_length=16, default='en')
    default_currency = models.CharField(_('Default Currency'), max_length=16, default='USD')
    footer_privacy_policy_url = models.URLField(
        _('Footer Privacy Policy URL'),
        max_length=500,
        blank=True,
        default='',
    )
    footer_tagline = models.CharField(
        _('Footer Tagline'),
        max_length=500,
        blank=True,
        default='',
        help_text=_('Short line under footer links, e.g. supplier positioning.'),
    )
    footer_copyright = models.CharField(
        _('Footer Copyright'),
        max_length=500,
        blank=True,
        default='',
    )
    contact_address = models.CharField(
        _('Contact Address'),
        max_length=500,
        blank=True,
        default='',
        help_text=_('Office mailing address shown on About / Contact pages.'),
    )
    contact_phone = models.CharField(
        _('Contact Phone'),
        max_length=64,
        blank=True,
        default='',
        help_text=_('Primary contact phone (digits / +country code, used for tel: link).'),
    )
    contact_email = models.EmailField(
        _('Contact Email'),
        max_length=254,
        blank=True,
        default='',
        help_text=_('Primary contact email (used for mailto: link).'),
    )
    about_title = models.CharField(
        _('About Page Title'),
        max_length=200,
        blank=True,
        default='',
        help_text=_('Heading shown on the About Us page; falls back to i18n default if empty.'),
    )
    about_intro = models.CharField(
        _('About Page Intro'),
        max_length=500,
        blank=True,
        default='',
        help_text=_('Short subtitle/tagline on About Us page, shown below the title.'),
    )
    about_body = models.TextField(
        _('About Page Body'),
        blank=True,
        default='',
        help_text=_('Main company description paragraph(s) on the About Us page.'),
    )
    is_active = models.BooleanField(_('Active'), default=True, db_index=True)

    class Meta:
        ordering = ['id']
        verbose_name = _('Tenant Site')
        verbose_name_plural = _('Tenant Sites')

    def __str__(self) -> str:
        return self.site_name or self.domain or f'Site #{self.pk}'


class TenantSitePrivacyPolicySection(BaseModel):
    """One section of the storefront privacy policy.

    Each row represents one heading + body block (e.g. "Privacy Policy", "Use Of Cookie").
    Multi-language is achieved with one row per language; section order is controlled by
    `sort_order` and is independent across languages so different language teams can
    re-arrange or add sections without affecting each other.
    """

    site = models.ForeignKey(
        TenantSite,
        verbose_name=_('Tenant Site'),
        on_delete=models.CASCADE,
        related_name='privacy_policy_sections',
    )
    language = models.CharField(
        _('Language'),
        max_length=16,
        db_index=True,
        default='zh-hans',
        help_text=_('Language for this section; visitors get rows matching their locale.'),
    )
    title = models.CharField(_('Section title'), max_length=200)
    body = models.TextField(
        _('Section body'),
        help_text=_('Plain text; line breaks are preserved when rendered.'),
    )
    sort_order = models.PositiveSmallIntegerField(_('Sort order'), default=0)
    is_visible = models.BooleanField(_('Visible'), default=True, db_index=True)

    class Meta:
        ordering = ['site_id', 'language', 'sort_order', 'id']
        verbose_name = _('Tenant Site Privacy Policy Section')
        verbose_name_plural = _('Tenant Site Privacy Policy Sections')
        constraints = [
            models.UniqueConstraint(
                fields=['site', 'language', 'sort_order'],
                condition=models.Q(is_deleted=False),
                name='uniq_pp_section_site_lang_sort_alive',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.language}:{self.sort_order} {self.title[:60]}'


class TenantSiteHeroSlide(BaseModel):
    """Homepage carousel slide for tenant independent storefront."""

    site = models.ForeignKey(
        TenantSite,
        verbose_name=_('Tenant Site'),
        on_delete=models.CASCADE,
        related_name='hero_slides',
    )
    language = models.CharField(_('Language'), max_length=16, db_index=True, default='zh-hans')
    image_url = models.URLField(_('Image URL'), max_length=500)
    title = models.CharField(_('Title'), max_length=120, blank=True, default='')
    subtitle = models.CharField(_('Subtitle'), max_length=200, blank=True, default='')
    link_url = models.CharField(
        _('Link URL or path'),
        max_length=500,
        blank=True,
        default='',
        help_text=_('Absolute URL, or site-internal path starting with /, e.g. /products.'),
    )
    open_in_new_tab = models.BooleanField(_('Open in new tab'), default=False)
    sort_order = models.PositiveSmallIntegerField(_('Sort Order'), default=0)
    is_visible = models.BooleanField(_('Visible'), default=True, db_index=True)

    class Meta:
        ordering = ['site_id', 'language', 'sort_order', 'id']
        verbose_name = _('Tenant Site Hero Slide')
        verbose_name_plural = _('Tenant Site Hero Slides')
        constraints = [
            models.UniqueConstraint(
                fields=['site', 'language', 'sort_order'],
                condition=models.Q(is_deleted=False),
                name='uniq_hero_slide_site_lang_sort_alive',
            ),
        ]

    def __str__(self) -> str:
        return self.title or f'Slide #{self.pk}'


class TenantSiteHomeSpotlight(BaseModel):
    """Homepage spotlight row for independent storefront (slots by sort_order; link product or supplier showcase)."""

    site = models.ForeignKey(
        TenantSite,
        verbose_name=_('Tenant Site'),
        on_delete=models.CASCADE,
        related_name='home_spotlights',
    )
    product = models.ForeignKey(
        'products.Product',
        verbose_name=_('Product'),
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='tenant_site_spotlights',
    )
    supplier_page_url = models.URLField(
        _('Supplier page URL'),
        max_length=500,
        blank=True,
        default='',
        help_text=_('External supplier landing page (e.g. Achievers Automation); used as card link when set.'),
    )
    spotlight_image_url = models.URLField(
        _('Spotlight image URL'),
        max_length=500,
        blank=True,
        default='',
        help_text=_('Shown on homepage spotlight card when set (overrides product cover).'),
    )
    spotlight_display_name = models.CharField(
        _('Spotlight display name'),
        max_length=200,
        blank=True,
        default='',
        help_text=_('Card title when set (overrides localized product name).'),
    )
    sort_order = models.PositiveSmallIntegerField(_('Spot index'), default=0)
    is_visible = models.BooleanField(_('Visible'), default=True, db_index=True)

    class Meta:
        ordering = ['site_id', 'sort_order', 'id']
        verbose_name = _('Tenant Site Homepage Spotlight Product')
        verbose_name_plural = _('Tenant Site Homepage Spotlight Products')
        constraints = [
            models.UniqueConstraint(
                fields=['site', 'sort_order'],
                condition=models.Q(is_deleted=False),
                name='uniq_homespot_site_slot_alive',
            ),
            models.UniqueConstraint(
                fields=['site', 'product'],
                condition=models.Q(is_deleted=False) & models.Q(product__isnull=False),
                name='uniq_homespot_site_product_alive',
            ),
        ]

    def __str__(self) -> str:
        if self.product_id:
            return f'{self.site_id}:{self.sort_order} → product {self.product_id}'
        return f'{self.site_id}:{self.sort_order} → showcase "{self.spotlight_display_name}"'


class TenantSiteFeaturedCard(BaseModel):
    """Curated cards for the independent storefront “featured products” grid (e.g. Achievers automation sheet)."""

    class HomepageCardBadge(models.TextChoices):
        """Optional corner ribbon on storefront landing featured cards."""

        NONE = '', _('None')
        HOT = 'hot', _('Hot')
        NEW = 'new', _('New')

    site = models.ForeignKey(
        TenantSite,
        verbose_name=_('Tenant Site'),
        on_delete=models.CASCADE,
        related_name='featured_cards',
    )
    product = models.ForeignKey(
        'products.Product',
        verbose_name=_('Product'),
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='tenant_site_featured_cards',
    )
    product_detail_url = models.URLField(
        _('Product detail URL'),
        max_length=500,
        blank=True,
        default='',
        help_text=_('External product page (sale/video URL); opens in a new tab on the storefront when set.'),
    )
    card_image_url = models.URLField(
        _('Card image URL'),
        max_length=500,
        blank=True,
        default='',
    )
    card_title = models.CharField(_('Card title'), max_length=300, blank=True, default='')
    card_summary = models.CharField(
        _('Card subtitle'),
        max_length=500,
        blank=True,
        default='',
        help_text=_('Short line under the title (optional).'),
    )
    card_badge = models.CharField(
        _('Landing card badge'),
        max_length=16,
        choices=HomepageCardBadge.choices,
        blank=True,
        default='',
        help_text=_('Optional HOT/NEW ribbon on independent site landing product cards.'),
    )
    sort_order = models.PositiveSmallIntegerField(_('Sort order'), default=0)
    is_visible = models.BooleanField(_('Visible'), default=True, db_index=True)

    class Meta:
        ordering = ['site_id', 'sort_order', 'id']
        verbose_name = _('Tenant Site Featured Card')
        verbose_name_plural = _('Tenant Site Featured Cards')
        constraints = [
            models.UniqueConstraint(
                fields=['site', 'sort_order'],
                condition=models.Q(is_deleted=False),
                name='uniq_featured_card_site_sort_alive',
            ),
            models.UniqueConstraint(
                fields=['site', 'product'],
                condition=models.Q(is_deleted=False) & models.Q(product__isnull=False),
                name='uniq_featured_card_site_product_alive',
            ),
        ]

    def __str__(self) -> str:
        if self.product_id:
            return f'{self.site_id}:{self.sort_order} → product {self.product_id}'
        return f'{self.site_id}:{self.sort_order} → "{self.card_title}"'


class TenantSitePartnerShowcaseBlock(BaseModel):
    """Partner supplier sections on the storefront product listing page (achievers-automation3 sheet rows)."""

    site = models.ForeignKey(
        TenantSite,
        verbose_name=_('Tenant Site'),
        on_delete=models.CASCADE,
        related_name='partner_showcase_blocks',
    )
    partner_company = models.ForeignKey(
        'TenantPartnerCompany',
        verbose_name=_('Partner Company'),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='partner_showcase_blocks',
        help_text=_('Optional link to a tenant-managed partner record.'),
    )
    column_heading = models.CharField(
        _('Section heading'),
        max_length=400,
        help_text=_('Partner column title shown above the product row (spreadsheet main_con).'),
    )
    supplier_page_url = models.URLField(
        _('Supplier landing URL'),
        max_length=500,
        help_text=_('Link for the section heading (spreadsheet main_con href).'),
    )
    product_count_label = models.CharField(
        _('Product count label'),
        max_length=64,
        blank=True,
        default='',
        help_text=_('Optional suffix next to the heading, e.g. "(112)".'),
    )
    sort_order = models.PositiveSmallIntegerField(_('Sort order'), default=0)
    is_visible = models.BooleanField(_('Visible'), default=True, db_index=True)

    class Meta:
        ordering = ['site_id', 'sort_order', 'id']
        verbose_name = _('Tenant Site Partner Showcase Block')
        verbose_name_plural = _('Tenant Site Partner Showcase Blocks')
        constraints = [
            models.UniqueConstraint(
                fields=['site', 'sort_order'],
                condition=models.Q(is_deleted=False),
                name='uniq_partner_showcase_block_site_sort_alive',
            ),
        ]

    def __str__(self) -> str:
        return self.column_heading[:80] if self.column_heading else f'Block #{self.pk}'


class TenantSitePartnerShowcaseItem(BaseModel):
    """One external product card inside a partner showcase block (up to four slots per block)."""

    block = models.ForeignKey(
        TenantSitePartnerShowcaseBlock,
        verbose_name=_('Showcase block'),
        on_delete=models.CASCADE,
        related_name='items',
    )
    slot_index = models.PositiveSmallIntegerField(
        _('Slot index'),
        default=0,
        help_text=_('Column position 0–3 (left to right).'),
    )
    detail_url = models.URLField(_('Product detail URL'), max_length=500)
    image_url = models.URLField(_('Image URL'), max_length=500)
    title = models.CharField(_('Title'), max_length=500)

    class Meta:
        ordering = ['block_id', 'slot_index', 'id']
        verbose_name = _('Tenant Site Partner Showcase Item')
        verbose_name_plural = _('Tenant Site Partner Showcase Items')
        constraints = [
            models.UniqueConstraint(
                fields=['block', 'slot_index'],
                condition=models.Q(is_deleted=False),
                name='uniq_partner_showcase_item_block_slot_alive',
            ),
        ]

    def __str__(self) -> str:
        return self.title[:60] if self.title else f'Item #{self.pk}'


class TenantPartnerCompany(BaseModel):
    """Partner/supplier company managed by a trading company tenant."""

    name = models.CharField(_('Partner Company Name'), max_length=200)
    short_name = models.CharField(_('Short Name'), max_length=100, blank=True, default='')
    country = models.CharField(_('Country/Region'), max_length=120, blank=True, default='')
    website = models.URLField(_('Website'), max_length=500, blank=True, default='')
    logo_url = models.URLField(_('Logo URL'), max_length=500, blank=True, default='')
    contact_name = models.CharField(_('Contact Name'), max_length=100, blank=True, default='')
    contact_email = models.EmailField(_('Contact Email'), blank=True, default='')
    contact_phone = models.CharField(_('Contact Phone'), max_length=64, blank=True, default='')
    address = models.TextField(_('Address'), blank=True, default='')
    description = models.TextField(_('Description'), blank=True, default='')
    is_active = models.BooleanField(_('Active'), default=True, db_index=True)

    class Meta:
        ordering = ['name', 'id']
        verbose_name = _('Tenant Partner Company')
        verbose_name_plural = _('Tenant Partner Companies')
        constraints = [
            models.UniqueConstraint(
                fields=['name'],
                name='uniq_partner_company_name',
            ),
        ]

    def __str__(self) -> str:
        return self.name


class TenantSiteNavItem(BaseModel):
    """Navigation item for a tenant independent website."""

    class Location(models.TextChoices):
        HEADER = 'header', _('Header')
        FOOTER = 'footer', _('Footer')
        MOBILE = 'mobile', _('Mobile')

    class TargetType(models.TextChoices):
        HOME = 'home', _('Home')
        PAGE = 'page', _('Page')
        PRODUCT_CATEGORY = 'product_category', _('Product Category')
        PRODUCT = 'product', _('Product')
        EXTERNAL_URL = 'external_url', _('External URL')
        CUSTOM_PATH = 'custom_path', _('Custom Path')

    site = models.ForeignKey(
        TenantSite,
        verbose_name=_('Tenant Site'),
        on_delete=models.CASCADE,
        related_name='nav_items',
    )
    parent = models.ForeignKey(
        'self',
        verbose_name=_('Parent'),
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='children',
    )
    partner_company = models.ForeignKey(
        TenantPartnerCompany,
        verbose_name=_('Partner Column'),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='footer_nav_items',
        help_text=_('If set, marks this footer column header as belonging to that partner (product links as children).'),
    )
    title = models.CharField(_('Title'), max_length=120)
    language = models.CharField(
        _('Language'),
        max_length=16,
        db_index=True,
        default='zh-hans',
        help_text=_('Language for this menu row; public navigation filters by visitor locale.'),
    )
    location = models.CharField(
        _('Location'),
        max_length=20,
        choices=Location.choices,
        default=Location.HEADER,
        db_index=True,
    )
    target_type = models.CharField(
        _('Target Type'),
        max_length=32,
        choices=TargetType.choices,
        default=TargetType.CUSTOM_PATH,
    )
    target_value = models.CharField(
        _('Target Value'),
        max_length=255,
        blank=True,
        default='',
        help_text=_('Path, external URL, product ID, category ID, or page slug.'),
    )
    icon = models.CharField(_('Icon'), max_length=64, blank=True, default='')
    open_in_new_tab = models.BooleanField(_('Open In New Tab'), default=False)
    sort_order = models.PositiveSmallIntegerField(_('Sort Order'), default=0)
    is_visible = models.BooleanField(_('Visible'), default=True, db_index=True)

    class Meta:
        ordering = ['site_id', 'language', 'location', 'sort_order', 'id']
        verbose_name = _('Tenant Site Navigation Item')
        verbose_name_plural = _('Tenant Site Navigation Items')

    def __str__(self) -> str:
        return self.title


class TenantSiteNavItemTranslation(BaseModel):
    """Localized title for a tenant site navigation item."""

    nav_item = models.ForeignKey(
        TenantSiteNavItem,
        verbose_name=_('Navigation Item'),
        on_delete=models.CASCADE,
        related_name='translations',
    )
    language = models.CharField(_('Language'), max_length=16, db_index=True)
    title = models.CharField(_('Title'), max_length=120)
    subtitle = models.CharField(_('Subtitle'), max_length=200, blank=True, default='')

    class Meta:
        unique_together = [('nav_item', 'language')]
        ordering = ['nav_item_id', 'language']
        verbose_name = _('Tenant Site Navigation Translation')
        verbose_name_plural = _('Tenant Site Navigation Translations')

    def __str__(self) -> str:
        return f'{self.nav_item} ({self.language})'
