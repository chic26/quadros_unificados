-- Schema PostgreSQL / Neon.tech unificado e idempotente (13 tabelas sem colisões)
-- Não executa DROP nem sobrescreve registros existentes.

-- ===== Módulo 1: quadro_escolar_3gre (9 tabelas) =====
CREATE TABLE IF NOT EXISTS escola_gestao (
    id SERIAL PRIMARY KEY,
    unidade_escolar VARCHAR(255) NOT NULL DEFAULT 'ECIT ESCOLA MODELO - 3ª GRE',
    codigo_inep VARCHAR(20) UNIQUE NOT NULL,
    gre VARCHAR(50) DEFAULT '3ª GRE',
    modalidade VARCHAR(50),
    gestor VARCHAR(255),
    senha_hash VARCHAR(255),
    senha_alterada BOOLEAN DEFAULT FALSE,
    is_gre BOOLEAN DEFAULT FALSE,
    endereco VARCHAR(300),
    municipio VARCHAR(100) DEFAULT 'MUNICÍPIO MODELO',
    email VARCHAR(100),
    telefone VARCHAR(50),
    zona VARCHAR(50),
    responsavel_preenchimento VARCHAR(255),
    cargo_funcao VARCHAR(100),
    confirmacao_responsavel VARCHAR(50),
    status_confirmacao BOOLEAN DEFAULT FALSE,
    data_confirmacao TIMESTAMP,
    observacoes TEXT,
    qtd_professores INTEGER DEFAULT 0,
    qtd_turmas INTEGER DEFAULT 8,
    competencia VARCHAR(50) DEFAULT 'AGOSTO/2026',
    ultima_atualizacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    lideres_turma VARCHAR(10),
    reconhecimento_conselho VARCHAR(10),
    gremio_estudantil VARCHAR(10),
    oferta_eja VARCHAR(10),
    turnos_funcionamento VARCHAR(50),
    conselho_escolar_ativo VARCHAR(10),
    mandato_conselho_vigente VARCHAR(10),
    seguranca_armada VARCHAR(10),
    situacao_secretario VARCHAR(10),
    nome_secretario VARCHAR(150),
    matricula_secretario VARCHAR(20),
    telefone_secretario VARCHAR(20),
    qtd_coord_pedagogico INTEGER DEFAULT 0,
    coord_ped_1_nome VARCHAR(150),
    coord_ped_1_mat VARCHAR(20),
    coord_ped_1_tel VARCHAR(20),
    coord_ped_2_nome VARCHAR(150),
    coord_ped_2_mat VARCHAR(20),
    coord_ped_2_tel VARCHAR(20),
    situacao_caf VARCHAR(10),
    nome_caf VARCHAR(150),
    matricula_caf VARCHAR(20),
    telefone_caf VARCHAR(20),
    situacao_rpp VARCHAR(10),
    nome_rpp VARCHAR(150),
    matricula_rpp VARCHAR(20),
    telefone_rpp VARCHAR(20)
);

CREATE TABLE IF NOT EXISTS apoio_clt (
    id SERIAL PRIMARY KEY,
    escola_id INTEGER NOT NULL REFERENCES escola_gestao(id),
    cpf VARCHAR(14) NOT NULL,
    nome VARCHAR(150) NOT NULL,
    registro_empresa VARCHAR(50),
    empresa_contrato VARCHAR(150) NOT NULL,
    funcao_contratada VARCHAR(100) NOT NULL,
    funcao_exercida VARCHAR(100) NOT NULL,
    setor_atuacao VARCHAR(100) NOT NULL,
    atividade_principal VARCHAR(200),
    carga_horaria INTEGER DEFAULT 40,
    turnos VARCHAR(50) NOT NULL,
    dias VARCHAR(50) NOT NULL,
    telefone VARCHAR(20),
    data_inicio DATE,
    situacao VARCHAR(50) DEFAULT 'EM EXERCÍCIO',
    observacoes TEXT,
    conferencia VARCHAR(50) DEFAULT 'CONFORME DECLARADO',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS professores (
    id SERIAL PRIMARY KEY,
    escola_id INTEGER REFERENCES escola_gestao(id),
    escola_inep VARCHAR(20),
    matricula VARCHAR(30),
    cpf VARCHAR(14),
    nome VARCHAR(255) NOT NULL,
    email VARCHAR(100),
    telefone VARCHAR(20),
    cargo VARCHAR(100),
    componente_curricular VARCHAR(150),
    carga_horaria VARCHAR(20),
    vinculo VARCHAR(50) DEFAULT 'EFETIVO',
    situacao VARCHAR(50) DEFAULT 'ATIVO',
    utb_esta_escola VARCHAR(10) DEFAULT 'SIM',
    utb_informada VARCHAR(100),
    forma_atuacao VARCHAR(150),
    carga_horaria_original DOUBLE PRECISION DEFAULT 40.0,
    possui_ch_fora VARCHAR(10) DEFAULT 'NÃO',
    outra_unidade VARCHAR(150),
    ch_fora DOUBLE PRECISION DEFAULT 0.0,
    conselho_escolar VARCHAR(100),
    areas_planejamento VARCHAR(150),
    dias_planejamento VARCHAR(100),
    reducao_legal_vigente VARCHAR(10) DEFAULT 'NÃO',
    carga_horaria_autorizada DOUBLE PRECISION DEFAULT 40.0,
    regencia_autorizada DOUBLE PRECISION,
    ato_autorizacao VARCHAR(100),
    fundamento_legal VARCHAR(255),
    validade_ato DATE,
    situacao_cadastro VARCHAR(50) DEFAULT 'COMPLETO',
    observacoes TEXT
);

CREATE TABLE IF NOT EXISTS atuacao (
    id SERIAL PRIMARY KEY,
    professor_id INTEGER NOT NULL REFERENCES professores(id),
    escola_id INTEGER NOT NULL REFERENCES escola_gestao(id),
    componente_curricular VARCHAR(150) NOT NULL,
    atividade VARCHAR(150) DEFAULT 'REGÊNCIA',
    turno VARCHAR(50),
    etapa_modalidade VARCHAR(100),
    area VARCHAR(100),
    turmas_atendidas VARCHAR(200),
    dias_atuacao VARCHAR(100),
    ch_semanal DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    grupo_atuacao VARCHAR(100),
    natureza_ch VARCHAR(100),
    impacta_matriz BOOLEAN DEFAULT TRUE,
    compoe_bloco_regencia BOOLEAN DEFAULT TRUE,
    contabiliza_ch BOOLEAN DEFAULT TRUE,
    observacoes TEXT
);

CREATE TABLE IF NOT EXISTS aulas (
    id SERIAL PRIMARY KEY,
    escola_id INTEGER REFERENCES escola_gestao(id),
    professor_id INTEGER REFERENCES professores(id),
    disciplina VARCHAR(100),
    turma VARCHAR(100),
    carga_horaria INTEGER DEFAULT 0,
    turno VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS manifestacao_componente (
    id SERIAL PRIMARY KEY,
    escola_id INTEGER NOT NULL REFERENCES escola_gestao(id),
    componente VARCHAR(150) NOT NULL,
    manifestacao VARCHAR(255),
    justificativa TEXT
);

CREATE TABLE IF NOT EXISTS planejamento_area (
    id SERIAL PRIMARY KEY,
    escola_id INTEGER NOT NULL REFERENCES escola_gestao(id),
    area_conhecimento VARCHAR(100) NOT NULL,
    dia_semana VARCHAR(50) NOT NULL,
    horario_inicio TIME,
    horario_fim TIME,
    turnos VARCHAR(50),
    responsavel_articulador VARCHAR(255),
    observacoes TEXT
);

CREATE TABLE IF NOT EXISTS profissionais (
    id SERIAL PRIMARY KEY,
    escola_id INTEGER NOT NULL REFERENCES escola_gestao(id),
    nome VARCHAR(255) NOT NULL,
    cargo VARCHAR(100),
    matricula VARCHAR(50),
    cpf VARCHAR(20),
    email VARCHAR(100),
    telefone VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS salas (
    id SERIAL PRIMARY KEY,
    escola_id INTEGER NOT NULL REFERENCES escola_gestao(id),
    nome VARCHAR(150) NOT NULL,
    tipo VARCHAR(100),
    capacidade INTEGER DEFAULT 0,
    metragem DOUBLE PRECISION DEFAULT 0.0
);

-- ===== Módulo 2: appFlask / Quadro de Aulas (4 tabelas) =====
CREATE TABLE IF NOT EXISTS escola (
    id SERIAL PRIMARY KEY,
    id_interno VARCHAR(100) UNIQUE,
    inep_visual VARCHAR(20),
    nome VARCHAR(200),
    ute VARCHAR(20),
    senha VARCHAR(50) DEFAULT '123456',
    endereco VARCHAR(300),
    municipio VARCHAR(100),
    email VARCHAR(100),
    telefone VARCHAR(50),
    zona VARCHAR(50) DEFAULT 'URBANA',
    json_equipe TEXT,
    json_turmas TEXT,
    total_alunos INTEGER DEFAULT 0,
    json_apoio TEXT DEFAULT '[]',
    pdf_assinado BYTEA
);

CREATE TABLE IF NOT EXISTS sala (
    id SERIAL PRIMARY KEY,
    escola_id INTEGER NOT NULL REFERENCES escola(id),
    id_sala_siage VARCHAR(50),
    nome VARCHAR(100),
    tipo VARCHAR(100),
    categoria VARCHAR(20),
    observacao VARCHAR(255),
    largura DOUBLE PRECISION DEFAULT 0.0,
    comprimento DOUBLE PRECISION DEFAULT 0.0,
    area DOUBLE PRECISION DEFAULT 0.0,
    fator DOUBLE PRECISION DEFAULT 1.4,
    capacidade_alunos INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS lista_profissionais (
    id SERIAL PRIMARY KEY,
    curso_id VARCHAR(100) UNIQUE,
    matricula VARCHAR(50),
    nome VARCHAR(200),
    cpf VARCHAR(50),
    status VARCHAR(50),
    formacao VARCHAR(100),
    formacao_completa VARCHAR(500),
    ch_concurso VARCHAR(50),
    escola_nome_siage VARCHAR(200),
    escola_id_siage VARCHAR(100),
    email VARCHAR(100),
    contato VARCHAR(50),
    origem VARCHAR(20) DEFAULT 'SIAGE',
    observacao VARCHAR(500),
    observacao_2 VARCHAR(500),
    formacao_superior VARCHAR(250),
    anexo_nome VARCHAR(200),
    anexo_caminho VARCHAR(500)
);

CREATE TABLE IF NOT EXISTS aula (
    id SERIAL PRIMARY KEY,
    profissional_id VARCHAR(100) REFERENCES lista_profissionais(curso_id),
    formacao_id VARCHAR(150),
    turno VARCHAR(50),
    ano_serie VARCHAR(50),
    turma_letra VARCHAR(10),
    disciplina VARCHAR(100),
    ch_semanal INTEGER
);
