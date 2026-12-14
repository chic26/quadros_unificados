import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Carrega as variáveis do arquivo .env local, se existir (com suporte a UTF-8)
load_dotenv(BASE_DIR / '.env', encoding='utf-8')


def _read_neon_connection_file() -> str:
    """Lê a primeira string de conexão válida em NEONconnectionStrings.txt, se existir."""
    neon_file = BASE_DIR / 'NEONconnectionStrings.txt'
    if not neon_file.is_file():
        return ''
    try:
        for raw_line in neon_file.read_text(encoding='utf-8', errors='replace').splitlines():
            line = raw_line.strip()
            if not line or line.startswith('#'):
                continue
            if line.startswith(('postgres://', 'postgresql://', 'postgresql+')):
                return line
    except OSError:
        return ''
    return ''


def resolve_database_uri() -> str:
    """
    Ordem de resolução da URI do banco:
    1. Variável de ambiente DATABASE_URL (definida no ambiente ou no .env)
    2. Arquivo NEONconnectionStrings.txt preservado do appFlask (salvo se USE_NEON_FILE=0/false)
    3. Banco SQLite local preservado em instance/quadro_aulas_v01.db
    """
    db_url = (os.environ.get('DATABASE_URL') or '').strip()

    use_neon_file = os.environ.get('USE_NEON_FILE', 'true').strip().lower() not in ('0', 'false', 'no', 'nao', 'não')
    if not db_url and use_neon_file:
        db_url = _read_neon_connection_file()

    if not db_url:
        sqlite_path = (BASE_DIR / 'instance' / 'quadro_aulas_v01.db').resolve()
        return f'sqlite:///{sqlite_path.as_posix()}'

    # Compatibilidade com prefixo antigo 'postgres://' em provedores PaaS / Neon
    if db_url.startswith('postgres://'):
        db_url = db_url.replace('postgres://', 'postgresql://', 1)

    # Garante UTF-8 no cliente PostgreSQL (evita UnicodeDecodeError no psycopg2/Windows)
    if 'postgresql' in db_url and 'client_encoding=' not in db_url:
        sep = '&' if '?' in db_url else '?'
        db_url = f'{db_url}{sep}client_encoding=utf8'

    # Garante SSL obrigatório ao conectar em hosts Neon.tech
    if 'neon.tech' in db_url and 'sslmode=' not in db_url:
        sep = '&' if '?' in db_url else '?'
        db_url = f'{db_url}{sep}sslmode=require'

    return db_url


class Config:
    BASE_DIR = str(BASE_DIR)

    # Segurança (preserva SECRET_KEY do ambiente ou fallback seguro)
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'chave_secreta_desenvolvimento_3gre_2026_super_segura'

    # Banco de Dados Unificado (PostgreSQL / Neon.tech ou fallback SQLite local)
    SQLALCHEMY_DATABASE_URI = resolve_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    if SQLALCHEMY_DATABASE_URI.startswith('sqlite:'):
        SQLALCHEMY_ENGINE_OPTIONS = {
            'connect_args': {'timeout': 30},
        }
    else:
        # Previne conexões ociosas/encerradas no Neon.tech (PostgreSQL serverless)
        SQLALCHEMY_ENGINE_OPTIONS = {
            'pool_pre_ping': True,
            'pool_recycle': 300,
        }

    # Configurações do SMTP (Redefinição de Senha e envio de PDFs)
    MAIL_SERVER = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
    MAIL_PORT = int(os.environ.get('MAIL_PORT', 587))
    MAIL_USE_TLS = os.environ.get('MAIL_USE_TLS', 'true').lower() in ['true', 'on', '1']
    MAIL_USERNAME = os.environ.get('MAIL_USERNAME')
    MAIL_PASSWORD = os.environ.get('MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = os.environ.get('MAIL_DEFAULT_SENDER', MAIL_USERNAME)

    # Credenciais e URLs de Integração (SIAGE e Metabase — compatível com ambos os .env)
    SIAGE_BASE_URL = os.environ.get('SIAGE_BASE_URL')
    SIAGE_USER = os.environ.get('SIAGE_USER') or os.environ.get('SIAGE_CPF')
    SIAGE_PASSWORD = os.environ.get('SIAGE_PASSWORD') or os.environ.get('SIAGE_SENHA')
    SIAGE_CPF = os.environ.get('SIAGE_CPF') or os.environ.get('SIAGE_USER')
    SIAGE_SENHA = os.environ.get('SIAGE_SENHA') or os.environ.get('SIAGE_PASSWORD')

    METABASE_URL = os.environ.get('METABASE_URL')
    MB_USER = os.environ.get('MB_USER')
    MB_PASS = os.environ.get('MB_PASS')
    MB_CARD_ID = os.environ.get('MB_CARD_ID', '7656')
