# ~/menu_interface/menu_project/settings.py
import os
from pathlib import Path
from dotenv import load_dotenv

# Carregar .env
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

# ==================== SEGURANÇA ====================
SECRET_KEY = os.getenv('SECRET_KEY')
if not SECRET_KEY:
    raise ValueError("SECRET_KEY não definida no .env!")

DEBUG = os.getenv('DEBUG', 'False') == 'True'
ALLOWED_HOSTS = os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')

# ==================== PROXY HTTPS / COOKIES / HSTS ====================
# Atras do nginx (termina o TLS). SECURE_SSL_REDIRECT fica no nginx: o
# /health/ e' proxy sem X-Forwarded-Proto e um redirect no Django criaria loop.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')


def _flag_env(nome, padrao):
    return os.getenv(nome, '1' if padrao else '0').strip().lower() in (
        '1', 'true', 'yes', 'on')


# Em producao (DEBUG=False) cookies so' vao por HTTPS; em dev fica desligado
# para o runserver http. SECURE_COOKIES=0/1 sobrescreve por ambiente.
SECURE_COOKIES = _flag_env('SECURE_COOKIES', not DEBUG)
SESSION_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_SECURE = SECURE_COOKIES
SESSION_COOKIE_HTTPONLY = True

SECURE_HSTS_SECONDS = int(os.getenv(
    'SECURE_HSTS_SECONDS', '86400' if not DEBUG else '0') or 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = _flag_env(
    'SECURE_HSTS_INCLUDE_SUBDOMAINS', not DEBUG)
SECURE_HSTS_PRELOAD = _flag_env('SECURE_HSTS_PRELOAD', False)

# ==================== APPS ====================
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'core',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'menu_project.urls'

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

WSGI_APPLICATION = 'menu_project.wsgi.application'

# ==================== BANCO ====================
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

# ==================== INTERNACIONALIZAÇÃO ====================
LANGUAGE_CODE = 'pt-br'
TIME_ZONE = 'America/Sao_Paulo'
USE_I18N = True
USE_TZ = True

# ==================== ESTÁTICOS ====================
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'menu-health-cache',
        'TIMEOUT': 300,
    }
}
