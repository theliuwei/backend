"""
Django settings for config project.

PostgreSQL + django-tenants：public schema 存租户登记与域名；各租户业务数据在独立 schema。
"""
from datetime import timedelta
from pathlib import Path

from decouple import config
from django.utils.translation import gettext_lazy as _

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config('DJANGO_SECRET_KEY', default='django-insecure-rdkyx&uh+nd=2s$!u=(ai4r^fbl9xkzldk29x32sw#vs+gb3so')
DEBUG = config('DJANGO_DEBUG', default=True, cast=bool)
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='*').split(',')

# ---------------------------------------------------------------------------
# django-tenants：SHARED_APPS 仅在 public；TENANT_APPS 在每个租户 schema 创建
# ---------------------------------------------------------------------------
SHARED_APPS = [
    'django_tenants',
    'tenant_registry',
    # simpleui 必须排在 django.contrib.admin 之前，模板才会覆盖默认 admin 皮肤
    'simpleui',
    'django.contrib.contenttypes',
    'django.contrib.auth',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.admin',
    'django.contrib.staticfiles',
    # 以下 app 在 public + 各租户 schema 均建表；
    # public schema 供超管维护全局配置，租户 schema 存各自业务数据（schema 级隔离）。
    'users',
    'menus',
    'core',
    'brands',
    'products',
    'company',
    'regions',
    # 与 TENANT_APPS 重叠：这些表在 public 与各租户 schema 均存在；若仅放在 TENANT_APPS，
    # migrate public 时不会创建表，而 api 在 public 上的迁移会引用 Customer/Order 导致失败。
    'customers',
    'orders',
    'api',
]

TENANT_APPS = [
    # simpleui 必须排在 django.contrib.admin 之前，租户 schema 的 admin 也用同一皮肤
    'simpleui',
    'django.contrib.contenttypes',
    'django.contrib.auth',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.admin',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt',
    'corsheaders',
    'django_filters',
    'import_export',
    'drf_spectacular',
    'django_extensions',
    'debug_toolbar',
    'ckeditor',
    'rosetta',
    'simple_history',
    'core',
    'brands',
    'products',
    'customers',
    'orders',
    'company',
    'users',
    'menus',
    'regions',
    'api',
]

INSTALLED_APPS = list(SHARED_APPS) + [a for a in TENANT_APPS if a not in SHARED_APPS]

AUTH_USER_MODEL = 'users.UserInfo'
USER_LOCKOUT_DURATION = timedelta(minutes=30)

TENANT_MODEL = 'tenant_registry.Tenant'
TENANT_DOMAIN_MODEL = 'tenant_registry.Domain'
DATABASE_ROUTERS = ('django_tenants.routers.TenantSyncRouter',)
PUBLIC_SCHEMA_NAME = 'public'
SHOW_PUBLIC_IF_NO_TENANT_FOUND = config('SHOW_PUBLIC_IF_NO_TENANT_FOUND', default=True, cast=bool)

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django_tenants.middleware.main.TenantMainMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'debug_toolbar.middleware.DebugToolbarMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django_tenants.postgresql_backend',
        'NAME': config('POSTGRES_DB', default='achievers_db'),
        'USER': config('POSTGRES_USER', default='postgres'),
        'PASSWORD': config('POSTGRES_PASSWORD', default='123456'),
        'HOST': config('POSTGRES_HOST', default='localhost'),
        'PORT': config('POSTGRES_PORT', default='5432'),
    }
}

CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': config('REDIS_URL', default='redis://127.0.0.1:6379/1'),
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
        },
    }
}
SESSION_ENGINE = 'django.contrib.sessions.backends.cache'
SESSION_CACHE_ALIAS = 'default'

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'static'

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

CORS_ALLOWED_ORIGINS = [
    'http://localhost:3000',
    'http://127.0.0.1:3000',
    'http://localhost:3001',
    'http://127.0.0.1:3001',
    # 本地 hosts 指向 127.0.0.1 时 storefront（Vite :3001）与 Django 分离部署的 Origin
    'http://bhsupplier.com:3001',
    'http://www.bhsupplier.com:3001',
]
CORS_ALLOW_CREDENTIALS = True

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_FILTER_BACKENDS': ['django_filters.rest_framework.DjangoFilterBackend'],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

SPECTACULAR_SETTINGS = {
    'TITLE': 'Achievers Automation API',
    'DESCRIPTION': '工业自动化产品后台管理系统 API',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}

# django-simpleui：替换默认 admin 皮肤
SIMPLEUI_DEFAULT_THEME = 'admin.lte.css'  # 主题：admin.lte.css / element.css / x-2.0.css 等
SIMPLEUI_LOGO = ''  # 自定义 logo URL；留空则使用默认
SIMPLEUI_HOME_TITLE = '外贸 SaaS 管理后台'
SIMPLEUI_HOME_ICON = 'fa fa-home'
SIMPLEUI_HOME_INFO = False  # 不展示首页系统信息卡片
SIMPLEUI_ANALYSIS = False  # 关闭官方使用统计上报
SIMPLEUI_STATIC_OFFLINE = True  # 使用本地静态资源（不依赖 CDN）
SIMPLEUI_LOGIN_PARTICLES = False  # 关闭登录页粒子动画

LANGUAGE_CODE = 'zh-hans'
LANGUAGES = [
    ('en', _('English')),
    ('zh-hans', _('Simplified Chinese')),
    ('id', _('Indonesian')),
    ('vi', _('Vietnamese')),
    ('ru', _('Russian')),
    ('de', _('German')),
    ('fr', _('French')),
    ('es', _('Spanish')),
    ('it', _('Italian')),
    ('pt', _('Portuguese')),
    ('pl', _('Polish')),
    ('nl', _('Dutch')),
    ('th', _('Thai')),
]
LOCALE_PATHS = [BASE_DIR / 'locale']
TIME_ZONE = 'Asia/Shanghai'
USE_I18N = True
USE_TZ = True

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
INTERNAL_IPS = ['127.0.0.1']

# Django Debug Toolbar 的 SQLPanel 会在响应后读取 ``psycopg.IsolationLevel``；在 Python 3.14 + psycopg 3.x
# 某些加载顺序下 ``import psycopg`` 成功但模块尚无 IsolationLevel，导致请求末尾 AttributeError。
# 禁用 SQL 面板即可（其余 History/Timer/Headers 等仍可用）。
if DEBUG:
    DEBUG_TOOLBAR_CONFIG = {
        'DISABLE_PANELS': {
            'debug_toolbar.panels.profiling.ProfilingPanel',
            'debug_toolbar.panels.redirects.RedirectsPanel',
            'debug_toolbar.panels.sql.SQLPanel',
        },
    }

SILENCED_SYSTEM_CHECKS = ['ckeditor.W001']
