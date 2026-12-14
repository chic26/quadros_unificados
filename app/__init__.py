import os
from pathlib import Path
from flask import Flask
from dotenv import load_dotenv
from sqlalchemy import inspect, text
from app.config import Config
from app.extensions import db

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env', encoding='utf-8')


def _garantir_colunas_compativeis():
    """Garante colunas incrementais respeitando o dialeto (BYTEA no PostgreSQL, BLOB no SQLite)."""
    try:
        insp = inspect(db.engine)
        tabelas = set(insp.get_table_names())
        dialeto = db.engine.dialect.name
        bin_type = 'BYTEA' if dialeto == 'postgresql' else 'BLOB'

        if 'escola' in tabelas:
            cols_escola = {c['name'] for c in insp.get_columns('escola')}
            if 'pdf_assinado' not in cols_escola:
                db.session.execute(text(f'ALTER TABLE escola ADD COLUMN pdf_assinado {bin_type}'))
                db.session.commit()

        if 'lista_profissionais' in tabelas:
            cols_prof = {c['name'] for c in insp.get_columns('lista_profissionais')}
            for col_name, col_def in (
                ('observacao', 'VARCHAR(500)'),
                ('observacao_2', 'VARCHAR(500)'),
                ('formacao_superior', 'VARCHAR(250)'),
                ('anexo_nome', 'VARCHAR(200)'),
                ('anexo_caminho', 'VARCHAR(500)'),
                ('ch_concurso', 'VARCHAR(50)'),
            ):
                if col_name not in cols_prof:
                    db.session.execute(text(f'ALTER TABLE lista_profissionais ADD COLUMN {col_name} {col_def}'))
                    db.session.commit()

        if 'aula' in tabelas:
            cols_aula = {c['name'] for c in insp.get_columns('aula')}
            if 'formacao_id' not in cols_aula:
                db.session.execute(text('ALTER TABLE aula ADD COLUMN formacao_id VARCHAR(150)'))
                db.session.commit()
    except Exception as e:
        db.session.rollback()
        print(f'Aviso na verificação incremental de colunas: {e}')


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db_uri = app.config.get('SQLALCHEMY_DATABASE_URI', '')
    if db_uri and 'postgresql' in db_uri and 'client_encoding=' not in db_uri:
        separador = '&' if '?' in db_uri else '?'
        app.config['SQLALCHEMY_DATABASE_URI'] = f'{db_uri}{separador}client_encoding=utf8'

    if not app.config.get('SECRET_KEY'):
        app.config['SECRET_KEY'] = (
            os.getenv('SECRET_KEY') or 'chave_secreta_desenvolvimento_3gre_2026_super_segura'
        )

    app.config.setdefault('SESSION_COOKIE_HTTPONLY', True)
    app.config.setdefault('SESSION_COOKIE_SAMESITE', 'Lax')
    app.config.setdefault('SESSION_COOKIE_SECURE', False)

    db.init_app(app)

    # Blueprints do sistema quadro_escolar_3gre
    from app.routes.auth import auth_bp
    from app.routes.escolas import escolas_bp
    from app.routes.professores import professores_bp
    from app.routes.apoio import apoio_bp
    from app.routes.planejamento import planejamento_bp
    from app.routes.atuacao import atuacao_bp
    from app.routes.api import api_bp
    from app.routes.quadro_informado import quadro_informado_bp
    from app.routes.quadro_escolar import quadro_escolar_bp
    from app.routes.conferencia_final import conferencia_final_bp
    from app.routes.confirmacao_final import confirmacao_final_bp
    from app.routes.integracao import integracao_bp

    # Blueprint integrado do sistema appFlask (prefixo /quadro-aulas)
    from app.quadro_aulas import quadro_aulas_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(escolas_bp)
    app.register_blueprint(planejamento_bp)
    app.register_blueprint(professores_bp)
    app.register_blueprint(apoio_bp)
    app.register_blueprint(atuacao_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(quadro_informado_bp)
    app.register_blueprint(quadro_escolar_bp)
    app.register_blueprint(conferencia_final_bp)
    app.register_blueprint(confirmacao_final_bp)
    app.register_blueprint(integracao_bp)
    app.register_blueprint(quadro_aulas_bp)

    with app.app_context():
        # Registra todos os 13 modelos (9 de quadro_escolar_3gre + 4 de quadro_aulas)
        import app.models  # noqa: F401
        from app.models.sala import Sala  # noqa: F401
        from app.models.profissional import Profissional  # noqa: F401
        from app.models.aula import Aula  # noqa: F401
        import app.quadro_aulas.models  # noqa: F401

        try:
            db.create_all()
            _garantir_colunas_compativeis()
        except Exception as e:
            print(f'Aviso na inicialização do db.create_all(): {e}')

    return app
