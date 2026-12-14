"""
Modelos do módulo Quadro de Aulas / Professores (origem: appFlask).
Compartilham a mesma instância SQLAlchemy (app.extensions.db) sem colisão de nomes:
  - escola              (vs escola_gestao do quadro_escolar_3gre)
  - sala                (vs salas do quadro_escolar_3gre)
  - lista_profissionais (vs professores / profissionais do quadro_escolar_3gre)
  - aula                (vs aulas / atuacao do quadro_escolar_3gre)
"""
from app.extensions import db


class Escola(db.Model):
    __tablename__ = 'escola'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.Integer, primary_key=True)
    id_interno = db.Column(db.String(100), unique=True)
    inep_visual = db.Column(db.String(20))
    nome = db.Column(db.String(200))
    ute = db.Column(db.String(20))
    senha = db.Column(db.String(50), default='123456')

    endereco = db.Column(db.String(300))
    municipio = db.Column(db.String(100))
    email = db.Column(db.String(100))
    telefone = db.Column(db.String(50))
    zona = db.Column(db.String(50), default='URBANA')

    json_equipe = db.Column(db.Text)
    json_turmas = db.Column(db.Text)
    total_alunos = db.Column(db.Integer, default=0)

    json_apoio = db.Column(db.Text, nullable=True, default='[]')

    # BYTEA no PostgreSQL / BLOB no SQLite (gerenciado automaticamente por db.LargeBinary)
    pdf_assinado = db.Column(db.LargeBinary, nullable=True)

    salas = db.relationship('Sala', backref='escola', lazy=True, cascade='all, delete-orphan')


class Sala(db.Model):
    __tablename__ = 'sala'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.Integer, primary_key=True)
    escola_id = db.Column(db.Integer, db.ForeignKey('escola.id'), nullable=False)
    id_sala_siage = db.Column(db.String(50))
    nome = db.Column(db.String(100))
    tipo = db.Column(db.String(100))
    categoria = db.Column(db.String(20))
    observacao = db.Column(db.String(255))

    largura = db.Column(db.Float, default=0.0)
    comprimento = db.Column(db.Float, default=0.0)
    area = db.Column(db.Float, default=0.0)

    fator = db.Column(db.Float, default=1.4)
    capacidade_alunos = db.Column(db.Integer, default=0)


class Profissional(db.Model):
    __tablename__ = 'lista_profissionais'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.Integer, primary_key=True)
    curso_id = db.Column(db.String(100), unique=True)
    matricula = db.Column(db.String(50))
    nome = db.Column(db.String(200))
    cpf = db.Column(db.String(50))
    status = db.Column(db.String(50))

    formacao = db.Column(db.String(100))
    formacao_completa = db.Column(db.String(500), nullable=True)
    ch_concurso = db.Column(db.String(50), nullable=True)

    escola_nome_siage = db.Column(db.String(200))
    escola_id_siage = db.Column(db.String(100))
    email = db.Column(db.String(100))
    contato = db.Column(db.String(50))
    origem = db.Column(db.String(20), default='SIAGE')

    observacao = db.Column(db.String(500), nullable=True)
    observacao_2 = db.Column(db.String(500), nullable=True)

    formacao_superior = db.Column(db.String(250), nullable=True)
    anexo_nome = db.Column(db.String(200), nullable=True)
    anexo_caminho = db.Column(db.String(500), nullable=True)


class Aula(db.Model):
    __tablename__ = 'aula'
    __table_args__ = {'extend_existing': True}

    id = db.Column(db.Integer, primary_key=True)
    profissional_id = db.Column(db.String(100), db.ForeignKey('lista_profissionais.curso_id'))

    formacao_id = db.Column(db.String(150), nullable=True)
    turno = db.Column(db.String(50))
    ano_serie = db.Column(db.String(50))
    turma_letra = db.Column(db.String(10))
    disciplina = db.Column(db.String(100))
    ch_semanal = db.Column(db.Integer)

    profissional = db.relationship('Profissional', backref=db.backref('aulas', lazy=True))
