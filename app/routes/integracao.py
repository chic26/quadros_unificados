"""
Rotas de integração e diagnóstico não destrutivo entre os 2 sistemas
no mesmo banco PostgreSQL (Neon.tech) ou SQLite local.
"""
import re
from flask import Blueprint, jsonify, render_template, redirect, url_for, flash
from sqlalchemy import inspect, text
from app.extensions import db
from app.models.escola import EscolaGestao
from app.models.professor import Professor
from app.quadro_aulas.models import Escola as EscolaQA, Profissional as ProfissionalQA

integracao_bp = Blueprint('integracao', __name__, url_prefix='/integracao')

TABELAS_QUADRO_ESCOLAR = [
    'escola_gestao',
    'apoio_clt',
    'atuacao',
    'aulas',
    'manifestacao_componente',
    'planejamento_area',
    'professores',
    'profissionais',
    'salas',
]

TABELAS_QUADRO_AULAS = [
    'escola',
    'sala',
    'lista_profissionais',
    'aula',
]


def _norm_doc(val):
    if not val:
        return ''
    return re.sub(r'\D+', '', str(val))


def coletar_resumo_banco():
    insp = inspect(db.engine)
    existentes = set(insp.get_table_names())
    tabelas = []
    for grupo, nomes in (
        ('quadro_escolar_3gre', TABELAS_QUADRO_ESCOLAR),
        ('quadro_aulas (appFlask)', TABELAS_QUADRO_AULAS),
    ):
        for nome in nomes:
            presente = nome in existentes
            contagem = None
            if presente:
                try:
                    contagem = db.session.execute(text(f'SELECT COUNT(*) FROM "{nome}"')).scalar()
                except Exception:
                    db.session.rollback()
                    contagem = None
            tabelas.append({
                'grupo': grupo,
                'tabela': nome,
                'presente': presente,
                'registros': contagem,
            })
    return {
        'dialeto': db.engine.dialect.name,
        'tabelas': tabelas,
        'total_esperado': len(TABELAS_QUADRO_ESCOLAR) + len(TABELAS_QUADRO_AULAS),
        'total_presentes': sum(1 for t in tabelas if t['presente']),
    }


@integracao_bp.route('/', methods=['GET'])
def painel():
    resumo = coletar_resumo_banco()
    return render_template('integracao.html', resumo=resumo)


@integracao_bp.route('/status', methods=['GET'])
def status():
    return jsonify(coletar_resumo_banco())


@integracao_bp.route('/sincronizar', methods=['POST'])
def sincronizar():
    """
    Sincronização não destrutiva:
    - Copia escolas presentes em `escola` (appFlask) para `escola_gestao` quando o INEP ainda não existe.
    - Copia docentes presentes em `lista_profissionais` para `professores` quando matrícula/CPF ainda não existe.
    - Nunca remove registros e nunca altera `escola.pdf_assinado`.
    """
    escolas_criadas = 0
    profs_criados = 0

    ineps_existentes = {
        (e.codigo_inep or '').strip(): e
        for e in EscolaGestao.query.all()
        if e.codigo_inep
    }

    for eq in EscolaQA.query.all():
        inep = (eq.inep_visual or eq.id_interno or '').strip()
        if not inep or inep in ineps_existentes:
            continue
        nova = EscolaGestao(
            codigo_inep=inep[:20],
            unidade_escolar=(eq.nome or f'ESCOLA {inep}')[:255],
            endereco=(eq.endereco or '')[:300] or None,
            municipio=(eq.municipio or 'MUNICÍPIO MODELO')[:100],
            email=(eq.email or '')[:100] or None,
            telefone=(eq.telefone or '')[:50] or None,
            zona=(eq.zona or 'URBANA')[:50],
        )
        db.session.add(nova)
        db.session.flush()
        ineps_existentes[inep] = nova
        escolas_criadas += 1

    matriculas_existentes = {
        (p.matricula or '').strip()
        for p in Professor.query.all()
        if (p.matricula or '').strip()
    }
    cpfs_existentes = {
        _norm_doc(p.cpf)
        for p in Professor.query.all()
        if _norm_doc(p.cpf)
    }

    for pq in ProfissionalQA.query.all():
        mat = (pq.matricula or '').strip()
        cpf_norm = _norm_doc(pq.cpf)
        if (mat and mat in matriculas_existentes) or (cpf_norm and cpf_norm in cpfs_existentes):
            continue
        novo_prof = Professor(
            matricula=mat[:30] if mat else None,
            cpf=(pq.cpf or '')[:14] or None,
            nome=(pq.nome or 'DOCENTE SEM NOME')[:255],
            email=(pq.email or '')[:100] or None,
            telefone=(pq.contato or '')[:20] or None,
            componente_curricular=(pq.formacao_superior or pq.formacao or '')[:150] or None,
            carga_horaria=(pq.ch_concurso or '')[:20] or None,
            situacao=(pq.status or 'ATIVO')[:50],
        )
        db.session.add(novo_prof)
        if mat:
            matriculas_existentes.add(mat)
        if cpf_norm:
            cpfs_existentes.add(cpf_norm)
        profs_criados += 1

    db.session.commit()
    flash(
        f'Sincronização concluída sem sobrescrita: {escolas_criadas} escola(s) e {profs_criados} professor(es) adicionados.',
        'success',
    )
    return redirect(url_for('integracao.painel'))
