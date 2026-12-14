# key franciscogambarra@see.pb.gov.br = rdresavxegovlbbb
import os
import re
import json
import time
import unicodedata
import numpy as np
import requests
import pandas as pd
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_from_directory, make_response
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text, func
from dotenv import load_dotenv

# --- MOTOR DE DADOS ---
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# --- Fazer pdf e enviar por e-mail ---
import io
import pdfkit
import smtplib
from email.message import EmailMessage
from datetime import datetime
import base64
from xhtml2pdf import pisa

load_dotenv()

app = Flask(__name__)
# Mantemos a secret_key lendo do ambiente
app.secret_key = os.environ.get('SECRET_KEY', 'trocar-por-chave-forte-em-producao')

# ==============================================================================
# --- NOVO BLOCO DE BANCO DE DADOS (Substitua as linhas antigas por este) ---
# ==============================================================================
database_url = os.environ.get('DATABASE_URL')

if database_url:
    # Ajuste para compatibilidade do SQLAlchemy com URLs do tipo postgres://
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
        "pool_pre_ping": True,
    }
else:
    # Se estiver rodando no seu PC (sem a variável DATABASE_URL), usa o SQLite
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///quadro_aulas_v01.db'
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = { "connect_args": {"timeout": 30} }

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
# ==============================================================================

# Esta linha DEVE vir depois das configurações acima
db = SQLAlchemy(app)

# ==============================================================================
# 1. MODELOS
# ==============================================================================

class Escola(db.Model):
    __tablename__ = 'escola'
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
    
    # ---> NOVA COLUNA PARA SALVAR O PDF ASSINADO <---
    pdf_assinado = db.Column(db.LargeBinary, nullable=True)

    salas = db.relationship('Sala', backref='escola', lazy=True, cascade="all, delete-orphan")

class Sala(db.Model):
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
    
    id = db.Column(db.Integer, primary_key=True)
    curso_id = db.Column(db.String(100), unique=True)
    matricula = db.Column(db.String(50))   # CAMPO DE FILTRAGEM
    nome = db.Column(db.String(200))
    cpf = db.Column(db.String(50))
    status = db.Column(db.String(50))
    
    formacao = db.Column(db.String(100)) # Formação curta que vem do SIAGE (ex: "Curso Superior")
    formacao_completa = db.Column(db.String(500), nullable=True) # NOVA COLUNA: Formação longa digitada no step4_edit
    ch_concurso = db.Column(db.String(50), nullable=True)
    
    escola_nome_siage = db.Column(db.String(200))
    escola_id_siage = db.Column(db.String(100))
    email = db.Column(db.String(100))      # CAMPO DE DADOS
    contato = db.Column(db.String(50))     # CAMPO DE DADOS
    origem = db.Column(db.String(20), default='SIAGE')
    
    # ==========================================
    # COLUNAS DE OBSERVAÇÃO
    # ==========================================
    observacao = db.Column(db.String(500), nullable=True)   # Salva a observação feita na tela inicial (step4_professores.html)
    observacao_2 = db.Column(db.String(500), nullable=True) # Salva a justificativa de Carga Horária (step4_professor_edit.html)

    # NOVAS COLUNAS PARA RESOLVER A DUPLICAÇÃO E ANEXOS DO SIAGE
    # ==========================================
    formacao_superior = db.Column(db.String(250), nullable=True) # Ex: Biologia formação de professor - Licenciatura
    anexo_nome = db.Column(db.String(200), nullable=True)        # Ex: screenshot_whatsapp.jpeg
    anexo_caminho = db.Column(db.String(500), nullable=True)     # Caminho real do arquivo
    
class Aula(db.Model):
    __tablename__ = 'aula'
    id = db.Column(db.Integer, primary_key=True)
    # Aqui estava o erro! Mudamos de 'profissional.curso_id' para 'lista_profissionais.curso_id'
    profissional_id = db.Column(db.String(100), db.ForeignKey('lista_profissionais.curso_id'))
    
    # ADICIONE ESSA LINHA PARA O BANCO RECONHECER O CAMPO
    formacao_id = db.Column(db.String(150), nullable=True)
    turno = db.Column(db.String(50))
    ano_serie = db.Column(db.String(50))
    turma_letra = db.Column(db.String(10))
    disciplina = db.Column(db.String(100))
    ch_semanal = db.Column(db.Integer)
    
    # Relação com o professor
    profissional = db.relationship('Profissional', backref=db.backref('aulas', lazy=True))

# with app.app_context():
#     db.create_all()

with app.app_context():
    db.create_all() # Essa linha já deve existir no seu código
    
    # --- CÓDIGO TEMPORÁRIO PARA INJETAR A NOVA COLUNA ---
    try:
        col_type = 'BYTEA' if db.engine.dialect.name == 'postgresql' else 'BLOB'
        db.session.execute(text(f'ALTER TABLE escola ADD COLUMN pdf_assinado {col_type}'))
        db.session.commit()
        print("✅ SUCESSO: Coluna 'pdf_assinado' adicionada ao banco de dados!")
    except Exception as e:
        # Se der erro, é porque a coluna já foi criada antes, então apenas ignoramos
        pass

# ==============================================================================
# 2. UTILS
# ==============================================================================

URL_SIAGE_BASE = "https://api.escola.see.pb.gov.br"
URL_METABASE = "http://metabase.seect.pb.gov.br"
CARD_ID_2026 = "7656"
ID_GRE_3 = "222018a3-2be4-4004-9999-7e7c65daa69c"
CONFIG_ANOS = { "2026": { "id": "50018994-3fec-4ed7-baec-cc3b869ade81" } }
FAKE_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

def normalizar_texto(texto):
    if not isinstance(texto, str): return str(texto)
    return ''.join(c for c in unicodedata.normalize('NFD', texto) if unicodedata.category(c) != 'Mn').upper().strip()

def limpar_float(valor):
    if valor is None: return 0.0
    s_val = str(valor).strip()
    if not s_val or s_val.lower() == 'none': return 0.0
    try: return float(s_val.replace(',', '.'))
    except: return 0.0

def encontrar_lista_oculta(obj, profundidade=0):
    if profundidade > 6: return []
    if isinstance(obj, list):
        if len(obj) > 0 and isinstance(obj[0], dict): return obj
        return []
    if isinstance(obj, dict):
        chaves_alvo = ['data', 'salas', 'itens', 'result', 'lista', 'rows', 'content', 'turmas']
        for k in chaves_alvo:
            if k in obj and isinstance(obj[k], list):
                lista = obj[k]
                if len(lista) > 0 and isinstance(lista[0], dict): return lista
                elif len(lista) == 0: return []
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                res = encontrar_lista_oculta(v, profundidade + 1)
                if res: return res
    return []

def api_fetch(url, token, params=None):
    if not token: return {}
    headers = {'Authorization': f'Bearer {token}', 'User-Agent': FAKE_USER_AGENT}
    try:
        r = requests.get(url, headers=headers, params=params, timeout=30)
        if r.status_code == 200: return r.json()
    except: pass
    return {}

def auto_login_selenium_robusto():
    cpf = os.getenv("SIAGE_CPF")
    senha = os.getenv("SIAGE_SENHA")
    if not cpf or not senha: return None
    print(f"🔄 [ROBÔ] Iniciando Login Automático ({cpf})...")
    
    options = webdriver.ChromeOptions()
    options.add_argument("--start-maximized")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    
    # --- INÍCIO DA ALTERAÇÃO (Modo Invisível) ---
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1920,1080")
    # --- FIM DA ALTERAÇÃO ---

    driver = None; token = None
    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        driver.get("https://escola.see.pb.gov.br")
        wait = WebDriverWait(driver, 25)
        time.sleep(3)
        try: wait.until(EC.presence_of_element_located((By.XPATH, '/html/body/app-root/app-layout-no-auth/app-login/div/div/div[1]/form/div[3]/div/div/div/input'))).send_keys(cpf)
        except: driver.find_element(By.XPATH, '//input[@formcontrolname="cpf"]').send_keys(cpf)            
        try: wait.until(EC.presence_of_element_located((By.XPATH, '/html/body/app-root/app-layout-no-auth/app-login/div/div/div[1]/form/div[4]/div/div[1]/div/input'))).send_keys(senha)
        except: driver.find_element(By.XPATH, '//input[@type="password"]').send_keys(senha)
        time.sleep(1)
        # Tenta clicar no botão
        try: driver.find_element(By.XPATH, '/html/body/app-root/app-layout-no-auth/app-login/div/div/div[1]/form/div[5]/div/button').click()
        except: driver.execute_script("document.querySelector('button[type=submit]').click()")
        time.sleep(4)
        print("⏳ [ROBÔ] Aguardando Token...")
        start_time = time.time()
        while time.time() - start_time < 30:
            token = driver.execute_script("return window.localStorage.getItem('seectpb.token');")
            if token and len(token) > 20:
                print("✅ [ROBÔ] Token capturado!")
                break
            time.sleep(1)
    except Exception as e: print(f"❌ Erro Selenium: {e}")
    finally:
        if driver: driver.quit()
    return token.replace('"', '').replace("'", "") if token else None

# ==============================================================================
# 3. LÓGICA DE DADOS (V125 - CORREÇÃO TOTAL)
# ==============================================================================

def definir_categoria_sala(nome, tipo, atribuicao):
    n = str(nome).upper()
    t = str(tipo).upper()
    a = str(atribuicao).upper()
    
    # 1. FILTRO ANTI-LIXO (Barrando as duplicadas do SIAGE)
    if 'CORREÇÃO' in n or 'CORRECAO' in n or 'INATIV' in n:
        return 'DIVERSOS'
        
    # 2. LABORATÓRIOS E AEE (Barrando a Robótica que vem com tipo errado)
    if 'AEE' in t or 'AEE' in a or 'MULTIFUNCIONAL' in t or 'MULTIFUNCIONAL' in a or 'RECURSO' in t or 'RECURSO' in a: 
        return 'LABORATORIO' 
    if 'LAB' in n or 'LAB' in t or 'ROBOT' in n or 'INFO' in n or 'TECNOL' in n or 'CIENCIA' in n: 
        return 'LABORATORIO'
    
    # 3. ADMINISTRATIVO E APOIO
    if 'DIRET' in n or 'SECRET' in n or 'COORD' in n or 'PROF' in n or 'ARQUIV' in n or 'ALMOX' in n or 'REUNIAO' in n: 
        return 'ADMIN'
    
    # 4. SALAS DE AULA EFETIVAS (Agora limpas e perfeitas!)
    if 'AULA' in t or 'AULA' in a or 'AULA' in n or 'CLASSE' in t or 'CLASSE' in n: 
        return 'PEDAGOGICA'
    
    return 'DIVERSOS'

def atualizar_salas_banco(escola_db, token, ano_id, forcar_atualizacao=False):
    print(f"📂 Verificando sincronia do SIAGE para: {escola_db.nome}")
    
    # 1. Busca a Lista Geral (Rápida - Só traz o Nome e a Área)
    url_lista = f"{URL_SIAGE_BASE}/api/escola/{escola_db.id_interno}/salas"
    data_lista = api_fetch(url_lista, token, {'anoLetivoId': ano_id})
    try: lista_salas_api = data_lista['data']['salas']
    except: lista_salas_api = []
    
    if not lista_salas_api: 
        print("⚠️ API retornou lista vazia.")
        return 0
    
    # 2. Carrega nosso Banco de Dados para a Memória (Ultra Rápido)
    salas_banco_lista = Sala.query.filter_by(escola_id=escola_db.id).all()
    # Cria um dicionário para busca instantânea usando o ID do SIAGE
    salas_banco_dict = {s.id_sala_siage: s for s in salas_banco_lista}
    
    count_novas = 0
    count_atualizadas = 0
    count_mantidas = 0
    ids_api_atuais = set()

    # 3. Varredura Inteligente
    for item in lista_salas_api:
        if item.get('ativo') is False: continue 
        
        sala_id_api = str(item.get('id'))
        ids_api_atuais.add(sala_id_api)
        
        nome_sala = item.get('nome', 'S/N')
        tipo_obj = item.get('tipoSalaId')
        tipo_str = str(tipo_obj.get('nome', '')) if isinstance(tipo_obj, dict) else str(item.get('tipo', ''))
        atrib_obj = item.get('atribuicaoSalaId')
        atrib_str = str(atrib_obj.get('nome', '')) if isinstance(atrib_obj, dict) else ""
        categoria = definir_categoria_sala(nome_sala, tipo_str, atrib_str)

        # A área (tamanho) sempre vem certa na lista principal
        area_api = limpar_float(item.get('tamanho'))
        
        # Procura se já temos essa sala salva no nosso SQLite
        sala_existente = salas_banco_dict.get(sala_id_api)
        
        precisa_buscar_detalhe_lento = False
        
        # --- O MOTOR DE INTELIGÊNCIA ---
        if not sala_existente or forcar_atualizacao:
            # Sala não existe no banco ou usuário apertou pra forçar
            precisa_buscar_detalhe_lento = True
        else:
            # Sala existe! Mas a área mudou lá no SIAGE? (Margem de erro de 0.1m)
            # Ou o banco está com largura/comprimento zerados por algum erro antigo?
            if abs(sala_existente.area - area_api) > 0.1 or sala_existente.largura == 0 or sala_existente.comprimento == 0:
                precisa_buscar_detalhe_lento = True
        
        if precisa_buscar_detalhe_lento:
            print(f"   ↳ 🔍 Baixando medidas atualizadas da API para: {nome_sala}...")
            larg, comp, area = 0.0, 0.0, area_api
            try:
                url_detalhe = f"{URL_SIAGE_BASE}/api/escola/salas/{sala_id_api}"
                r_detalhe = api_fetch(url_detalhe, token)
                d_det = r_detalhe.get('data', {})
                if d_det:
                    larg = limpar_float(d_det.get('largura'))
                    comp = limpar_float(d_det.get('comprimento'))
                    area = limpar_float(d_det.get('tamanho'))
                    print(f"     ✅ Salvo: {larg}m x {comp}m = {area}m²")
            except Exception as e:
                print(f"     ❌ Erro no detalhe: {e}")
            
            # Fallbacks de Matemática
            if larg > 0 and comp > 0: 
                area = larg * comp
            elif area > 0 and (larg == 0 or comp == 0):
                larg = float(f"{np.sqrt(area):.2f}")
                comp = float(f"{np.sqrt(area):.2f}")
            
            if categoria == 'PEDAGOGICA' and area == 0: 
                area = 36.0; larg = 6.0; comp = 6.0 

            fator_inicial = 1.4
            cap_calc = int(area / fator_inicial) if area > 0 else 0
            tipo_final = f"{tipo_str} / {atrib_str}".strip(" /")
            
            if not sala_existente:
                # Criar nova no Banco
                nova = Sala(
                    escola_id=escola_db.id, id_sala_siage=sala_id_api, nome=nome_sala,
                    tipo=tipo_final, observacao=tipo_final, categoria=categoria,
                    largura=larg, comprimento=comp, area=area, fator=fator_inicial, capacidade_alunos=cap_calc
                )
                db.session.add(nova)
                count_novas += 1
            else:
                # Atualizar a Existente
                sala_existente.nome = nome_sala
                sala_existente.tipo = tipo_final
                sala_existente.categoria = categoria
                sala_existente.largura = larg
                sala_existente.comprimento = comp
                sala_existente.area = area
                sala_existente.capacidade_alunos = int(area / sala_existente.fator)
                count_atualizadas += 1
        else:
            # --- CACHE ATIVADO: A sala está perfeita no nosso banco! ---
            tipo_final = f"{tipo_str} / {atrib_str}".strip(" /")
            
            # Atualizamos se o nome, tipo OU a nossa nova regra de Categoria mudou
            if sala_existente.nome != nome_sala or sala_existente.tipo != tipo_final or sala_existente.categoria != categoria:
                sala_existente.nome = nome_sala
                sala_existente.tipo = tipo_final
                sala_existente.categoria = categoria
            
            count_mantidas += 1
        # else:
        #     # --- CACHE ATIVADO: A sala está perfeita no nosso banco! ---
        #     tipo_final = f"{tipo_str} / {atrib_str}".strip(" /")
        #     # Atualizamos apenas textos que não dependem de requisição lenta, caso tenham mudado
        #     if sala_existente.nome != nome_sala or sala_existente.tipo != tipo_final:
        #         sala_existente.nome = nome_sala
        #         sala_existente.tipo = tipo_final
        #         sala_existente.categoria = categoria
            
        #     count_mantidas += 1

    # 4. Limpeza Automática: Remove do banco salas que foram excluídas no SIAGE
    for id_banco, sala_obj in salas_banco_dict.items():
        if id_banco not in ids_api_atuais:
            db.session.delete(sala_obj)
            print(f"   🗑️ Removendo sala que foi apagada no SIAGE: {sala_obj.nome}")

    try:
        db.session.commit()
        print(f"✅ Sincronia Rápida Concluída! {count_novas} Baixadas, {count_atualizadas} Modificadas, {count_mantidas} Lidas do Cache (Instantâneo).")
    except Exception as e:
        db.session.rollback()
        print(f"❌ Erro ao gravar no banco: {e}")
    
    return count_novas + count_atualizadas + count_mantidas

def api_get_corpo_diretivo_completo(escola_id_interno, token, ano_id):
    url = f"{URL_SIAGE_BASE}/api/QuadroFuncional/escola/alocacao/corpo-diretivo-alocados-v2"
    params = {'anoLetivoId': ano_id, 'escolaId': escola_id_interno, 'page': 1, 'numPerpage': 100, 'tipoOrdenacao': 'DESC'}
    data = api_fetch(url, token, params)
    lista = encontrar_lista_oculta(data)
    equipe = []
    if lista:
        for p in lista:
            nome = p.get('nomeServidor') or p.get('nome')
            if not nome: continue
            equipe.append({'nome': nome, 'matricula': p.get('matricula'), 'cargo': str(p.get('descricaoFuncao') or p.get('funcao') or ''), 'telefone': p.get('telefone') or ''})
    equipe.sort(key=lambda x: 1 if 'DIRETOR' in normalizar_texto(x['cargo']) else 99)
    return equipe

def api_get_turmas_metabase(escola_nome_filtro):
    user = os.getenv("MB_USER") or os.getenv("SIAGE_CPF")
    password = os.getenv("MB_PASS") or os.getenv("SIAGE_SENHA")
    sess = requests.Session()
    try:
        r_login = sess.post(f"{URL_METABASE}/api/session", json={"username": user, "password": password}, timeout=30)
        if r_login.status_code != 200: return [], 0
        headers = {"X-Metabase-Session": r_login.json()['id']}
        r_data = sess.post(f"{URL_METABASE}/api/card/{CARD_ID_2026}/query/json", headers=headers, timeout=60)
        if r_data.status_code != 200: return [], 0
        df = pd.DataFrame(r_data.json())
        if df.empty: return [], 0
        df.columns = [c.lower().strip() for c in df.columns]
        col_escola = next((c for c in df.columns if 'escola' in c), None)
        if not col_escola: return [], 0
        df = df[df[col_escola].apply(normalizar_texto).str.contains(normalizar_texto(escola_nome_filtro), na=False)]
        if df.empty: return [], 0
        col_turma = next((c for c in df.columns if c in ['turma', 'nome_turma', 'descricao']), 'turma')
        col_turno = next((c for c in df.columns if c in ['turno', 'nome_turno']), 'turno')
        col_qtd = next((c for c in df.columns if c in ['vagasocupadas', 'matriculados', 'total', 'qtd']), None)
        
        # --- FUNÇÃO INTERNA PARA PADRONIZAR TURNOS ---
        def limpar_turno(t):
            t_upper = str(t).upper().strip()
            if 'NOTURNO' in t_upper or 'NOITE' in t_upper: return 'NOITE'
            if 'MANH' in t_upper: return 'MANHÃ'
            if 'TARDE' in t_upper: return 'TARDE'
            if 'INTEGRAL' in t_upper: return 'INTEGRAL'
            return t_upper

        turmas = []
        if col_qtd:
             agrupado = df.groupby([col_turma, col_turno])[col_qtd].sum().reset_index()
             for _, row in agrupado.iterrows(): 
                 turmas.append({
                     'nome': str(row[col_turma]), 
                     'turno': limpar_turno(row[col_turno]), # Aplicação do filtro
                     'qtd': int(row[col_qtd])
                 })
        else:
             agrupado = df.groupby([col_turma, col_turno]).size().reset_index(name='qtd')
             for _, row in agrupado.iterrows(): 
                 turmas.append({
                     'nome': str(row[col_turma]), 
                     'turno': limpar_turno(row[col_turno]), # Aplicação do filtro
                     'qtd': int(row['qtd'])
                 })
                 
        return sorted(turmas, key=lambda x: x['nome']), sum(t['qtd'] for t in turmas)
    except: return [], 0

# ==============================================================================
# 4. ROTAS FLASK
# ==============================================================================

def garantir_carga_escolas():
    qtd = Escola.query.count()
    # Mantém a regra do Cache: se já tiver escola, não baixa do SIAGE.
    if qtd > 0: return 

    print("⚠️ Banco vazio. Acionando robô de login para busca COMPLETA...")
    token = auto_login_selenium_robusto()
    if not token: return

    session['token'] = token
    print("📥 Baixando TODAS as escolas da GRE 3...")
    try:
        url = f"{URL_SIAGE_BASE}/api/escola"
        params = {'greId': ID_GRE_3, 'gerenciaRegionalId': ID_GRE_3, 'somenteAtivas': 'true', 'numPerPage': 1000}
        data = api_fetch(url, token, params)
        lista = encontrar_lista_oculta(data)
        
        memo = {}
        count = 0
        for x in lista:
            eid_interno = x.get('id') or x.get('escolaId')
            enome = x.get('nome') or x.get('escola')
            inep_vis = x.get('codigoInep') or x.get('inep')
            
            if eid_interno and enome and eid_interno not in memo:
                nova = Escola(id_interno=str(eid_interno), inep_visual=str(inep_vis) if inep_vis else "...", nome=enome)
                db.session.add(nova)
                memo[eid_interno] = True
                count += 1
        db.session.commit()
        print(f"✅ Sucesso! {count} escolas salvas no banco.")
    except Exception as e:
        print(f"❌ Erro ao salvar escolas: {e}")

def garantir_carga_professores_global(token):
    qtd = Profissional.query.count()
    if qtd > 0:
        return # Já baixou os 3399 professores! Não precisa mais sofrer.

    print("\n⚠️ Banco de Professores VAZIO. Iniciando carga global (isso levará aprox. 1 minuto)...")
    url_lista = f"{URL_SIAGE_BASE}/api/Profissional/"
    page = 1
    tamanho_pagina = 100

    while True:
        print(f"   ↳ Baixando página {page} do SIAGE...")
        params = {
            'page': page, 'numPerPage': tamanho_pagina, 'limitarQuantidadePagina': 'false', 
            'chegouUltimaPagina': 'false', 'quantidadeRegistro': 99999,
            'anoLetivoId': CONFIG_ANOS['2026']['id'], 'greId': ID_GRE_3 
        }
        try:
            data = api_fetch(url_lista, token, params)
            lista = encontrar_lista_oculta(data)
            
            if not lista: break

            for p in lista:
                cid = str(p.get('cursoId') or p.get('id'))
                # O SIAGE esconde o nome da escola em chaves diferentes na lista geral:
                enome = str(p.get('nomeEscola') or p.get('escolaNome') or p.get('escola') or p.get('lotacao') or '')
                eid = str(p.get('escolaId') or p.get('lotacaoId') or '')

                existente = Profissional.query.filter_by(curso_id=cid).first()
                if not existente:
                    novo = Profissional(
                        curso_id=cid,
                        nome=p.get('servidor', 'SEM NOME'),
                        cpf=p.get('cpf', ''),
                        status=str(p.get('status', '')).upper(),
                        formacao=p.get('tipoFormacao', ''),
                        escola_nome_siage=enome,
                        escola_id_siage=eid
                    )
                    db.session.add(novo)
            
            db.session.commit()
            if len(lista) < tamanho_pagina: break
            page += 1
        except Exception as e:
            print(f"❌ Erro na página {page}: {e}")
            break
            
    print(f"✅ Carga Global Concluída! {Profissional.query.count()} professores salvos no banco.\n")

# Gera um número único baseado na hora que o servidor iniciou
# Exemplo de saída: "1715012345"
VERSAO_CACHE = str(int(time.time()))

@app.route('/sw.js')
def service_worker():
    # Renderiza o sw.js passando a versão gerada
    response = make_response(render_template('sw.js', versao=VERSAO_CACHE))
    # Avisa ao navegador que isso é um arquivo JavaScript
    response.headers['Content-Type'] = 'application/javascript'
    # O arquivo sw.js em si NUNCA deve ser guardado no cache do navegador
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    return response

# Opcional: Se quiser que o base.html também saiba a versão, 
# injete a variável globalmente para todos os templates:
@app.context_processor
def inject_version():
    return dict(versao_cache=VERSAO_CACHE)

@app.route('/api/version')
def rota_verificacao_cache():
    # Adicionamos o máximo de headers anti-cache conhecidos
    response = jsonify({'versao': VERSAO_CACHE})
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '-1'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response

@app.route('/api/version')
def get_version():
    """Rota invisível para o frontend consultar a versão em tempo real"""
    response = jsonify({'versao': VERSAO_CACHE})
    # O comando abaixo proíbe terminantemente o navegador de fazer cache desta resposta
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    return response

@app.route('/', methods=['GET', 'POST'])
def login():
    garantir_carga_escolas()

    # Puxa em ordem alfabética
    escolas_db = Escola.query.order_by(Escola.nome.asc()).all()

    # Formata a lista usando o INEP REAL (8 dígitos) e o Nome
    escolas_formatadas = []
    for e in escolas_db:
        escolas_formatadas.append({
            'id': e.id,
            'display_name': f"{e.inep_visual} - {e.nome}" # Aqui garante o formato exato!
        })

    if request.method == 'POST':
        escola_id_banco = request.form.get('escola_id')
        senha_digitada = request.form.get('senha')
        escola = db.session.get(Escola, escola_id_banco)
        
        if escola and escola.senha == senha_digitada:
            session['escola_id'] = escola.id_interno
            session['escola_db_id'] = escola.id
            if escola.senha == '123456': 
                return redirect(url_for('primeiro_acesso', db_id=escola.id))
            return redirect(url_for('step2'))
        else: 
            flash("Senha incorreta (Padrão: 123456)", "danger")
    
    return render_template('dashboard_escolas.html', escolas=escolas_formatadas)

@app.route('/primeiro_acesso/<int:db_id>', methods=['GET', 'POST'])
def primeiro_acesso(db_id):
    escola = db.session.get(Escola, db_id)
    if not escola: return redirect(url_for('login'))
    
    if request.method == 'POST':
        # Pegando os nomes exatos que estão no HTML novo e removendo espaços vazios
        nova_senha = request.form.get('new_password', '').strip()
        confirmar_senha = request.form.get('confirm_password', '').strip()
        
        # 1. Blindagem: Verifica se a pessoa não mandou tudo em branco
        if not nova_senha or not confirmar_senha:
            flash("Por favor, preencha os campos de senha.", "danger")
            
        # 2. Verifica se a senha é a padrão
        elif nova_senha == '123456': 
            flash("A nova senha não pode ser a padrão (123456).", "warning")
            
        # 3. Verifica se são iguais e MAIORES que 3 caracteres para ter segurança
        elif nova_senha == confirmar_senha and len(nova_senha) >= 4:
            escola.senha = nova_senha
            db.session.commit()
            flash("Senha criada com sucesso!", "success")
            # DEPOIS de salvar a senha, joga para a barra de progresso!
            return redirect(url_for('tela_sincronizacao'))
            
        # 4. Se a senha for muito curta (Opcional, mas previne erros)
        elif len(nova_senha) < 4:
            flash("A senha deve ter pelo menos 4 caracteres.", "warning")
            
        else: 
            flash("As senhas não conferem.", "danger")
            
    # SE NÃO FOR POST, MOSTRA A TELA PARA O USUÁRIO DIGITAR A SENHA!
    return render_template('change_password.html', school_name=escola.nome)

@app.route('/logout')
def logout():
    # Limpa todos os dados da sessão (desloga a escola)
    session.clear()
    # Redireciona para a página inicial (login)
    return redirect(url_for('login'))

@app.route('/tela_sincronizacao')
def tela_sincronizacao():
    # Essa rota apenas mostra a tela bonita de carregamento
    return render_template('tela_sincronizacao.html')

@app.route('/api/executar_sincronizacao', methods=['POST'])
def executar_sincronizacao():
    # Essa é a rota que a barra de progresso vai chamar para fazer o download
    if 'token' not in session or not session.get('token'): 
        session['token'] = auto_login_selenium_robusto()
    token = session.get('token')
    
    try:
        # 1. BAIXAR TODAS AS ESCOLAS E SEUS UTES
        url_escolas = f"{URL_SIAGE_BASE}/api/escola/?page=1&numPerPage=200&greId={ID_GRE_3}"
        dados_escolas = api_fetch(url_escolas, token)
        lista_escolas = encontrar_lista_oculta(dados_escolas)
        
        for e in lista_escolas:
            eid = str(e.get('id', ''))
            # Capturando o UTE direto da fonte!
            codigo_ute = str(e.get('codigoUte') or e.get('ute') or '0000') 
            
            existente = Escola.query.filter_by(id_interno=eid).first()
            if not existente:
                nova_escola = Escola(
                    id_interno=eid,
                    nome=e.get('nome', 'Sem Nome'),
                    ute=codigo_ute  # <--- Salvando o UTE no banco!
                )
                db.session.add(nova_escola)
            else:
                existente.ute = codigo_ute
                
        db.session.commit()
        
        # 2. AQUI VOCÊ PODE COLOCAR O DOWNLOAD DOS PROFESSORES (OPCIONAL)
        # garantir_carga_professores_global(token)
        
        return jsonify({"status": "sucesso", "mensagem": "Banco de dados sincronizado com sucesso!"})
        
    except Exception as e:
        print(f"Erro na sincronização: {e}")
        return jsonify({"status": "erro", "mensagem": str(e)}), 500
# ==============================================================================

# Regra rigorosa apenas para o Corpo Diretivo (Níveis 1 a 4)
HIERARQUIA_DIRETIVA = {
    'DIRETOR': 1,
    'DIRETORA': 1,
    'DIRETOR GERAL': 1,
    'VICE-DIRETOR': 2,
    'VICE-DIRETORA': 2,
    'COORDENADOR': 3,
    'COORDENADORA': 3,
    'COORDENADOR PEDAGOGICO': 3,
    'SECRETÁRIO': 4,
    'SECRETÁRIA': 4,
    'SECRETARIO': 4,
    'SECRETÁRIO ESCOLAR': 4
}

def obter_peso_diretoria(cargo):
    cargo_texto = cargo.strip().upper()
    for chave, peso in HIERARQUIA_DIRETIVA.items():
        if chave in cargo_texto:
            return peso
    return 99 # Se alguém colocar um cargo estranho aqui, vai pro final

@app.route('/step2', methods=['GET', 'POST'])
def step2():
    if 'escola_db_id' not in session: return redirect(url_for('login'))
    escola_db = db.session.get(Escola, session['escola_db_id'])
    if escola_db.senha == '123456': return redirect(url_for('primeiro_acesso', db_id=escola_db.id))
    
    if 'token' not in session: session['token'] = auto_login_selenium_robusto()
    
    atualizar_salas_banco(escola_db, session.get('token'), CONFIG_ANOS['2026']['id'])
    
    if request.method == 'POST':
        cargos = request.form.getlist('cargos[]')
        nomes = request.form.getlist('nomes[]')
        matriculas = request.form.getlist('matriculas[]')
        telefones = request.form.getlist('telefones[]')
        emails = request.form.getlist('emails[]')
        
        nova_equipe = []
        for c, n, m, t, e in zip(cargos, nomes, matriculas, telefones, emails):
            if n.strip(): 
                # nova_equipe.append({'cargo': c, 'nome': n, 'matricula': m, 'telefone': t, 'email': e})
                nova_equipe.append({'cargo': c.upper(), 'nome': n, 'matricula': m, 'telefone': t, 'email': e})
        
        # 2. A MÁGICA ACONTECE AQUI: Ordenamos a lista antes de salvar!
        nova_equipe.sort(key=lambda pessoa: obter_peso_diretoria(pessoa['cargo']))
        
        escola_db.json_equipe = json.dumps(nova_equipe)
        escola_db.endereco = request.form.get('endereco')
        escola_db.telefone = request.form.get('telefone_escola')
        escola_db.email = request.form.get('email')
        nova_s = request.form.get('nova_senha')
        if nova_s and len(nova_s) > 3: escola_db.senha = nova_s
        db.session.commit()
        return redirect(url_for('step3'))

    count_ped = Sala.query.filter_by(escola_id=escola_db.id, categoria='PEDAGOGICA').count()
    count_lab = Sala.query.filter_by(escola_id=escola_db.id, categoria='LABORATORIO').count()
    count_adm = Sala.query.filter_by(escola_id=escola_db.id, categoria='ADMIN').count()
    count_div = Sala.query.filter_by(escola_id=escola_db.id, categoria='DIVERSOS').count()

    # Separamos as lógicas: atualiza INEP/UTE se faltar, mas NÃO apaga a equipe manual!
    precisa_salvar = False

    if escola_db.inep_visual == "Carregando..." or not escola_db.ute or escola_db.ute == '0000':
        url_det = f"{URL_SIAGE_BASE}/api/escola/{escola_db.id_interno}/{CONFIG_ANOS['2026']['id']}"
        d_api = api_fetch(url_det, session.get('token')).get('data', {})
        if d_api.get('codigoInep'): escola_db.inep_visual = str(d_api.get('codigoInep'))
        end = d_api.get('endereco', {})
        escola_db.endereco = f"{end.get('rua','')}, {end.get('numero','')} - {end.get('bairro','')}".strip(', -')
        escola_db.municipio = end.get('municipio','')
        escola_db.telefone = d_api.get('telefone')
        escola_db.email = d_api.get('email')
        
        ute_data = d_api.get('ute', {})
        if isinstance(ute_data, dict) and ute_data.get('codigo'):
            escola_db.ute = str(ute_data.get('codigo'))
        elif d_api.get('codigoUte'):
            escola_db.ute = str(d_api.get('codigoUte'))
        elif isinstance(d_api.get('ute'), str):
             escola_db.ute = d_api.get('ute')
        
        precisa_salvar = True
        
    # Busca a equipe no SIAGE *SOMENTE* se o banco de dados estiver completamente vazio
    if not escola_db.json_equipe or escola_db.json_equipe == '[]':
        equipe = api_get_corpo_diretivo_completo(escola_db.id_interno, session.get('token'), CONFIG_ANOS['2026']['id'])
        escola_db.json_equipe = json.dumps(equipe)
        precisa_salvar = True

    if precisa_salvar:
        db.session.commit()

    dados = {
        'equipe_completa': json.loads(escola_db.json_equipe or '[]'),
        'endereco': escola_db.endereco,
        'municipio': escola_db.municipio,
        'email': escola_db.email,
        'telefone_escola': escola_db.telefone,
        'inep_oficial': escola_db.inep_visual,
        'count_pedagogica': count_ped,
        'count_laboratorio': count_lab,
        'count_admin': count_adm,
        'count_diversos': count_div
    }
    return render_template('step2.html', dados=dados, escola_nome=escola_db.nome, escola_senha=escola_db.senha)

@app.route('/editar_salas/<int:db_id>', methods=['GET', 'POST'])
def editar_salas(db_id):
    escola_db = db.session.get(Escola, db_id)
    if not escola_db: return redirect(url_for('login'))
    categoria_filtro = request.args.get('categoria')
    
    if request.method == 'POST':
        ids = request.form.getlist('sala_id[]')
        larguras = request.form.getlist('largura[]')
        comprimentos = request.form.getlist('comprimento[]')
        fatores = request.form.getlist('fator[]')
        observacoes = request.form.getlist('observacao[]')
        
        for sid, l, c, f, obs in zip(ids, larguras, comprimentos, fatores, observacoes):
            sala = db.session.get(Sala, sid)
            if sala:
                l_val = limpar_float(l)
                c_val = limpar_float(c)
                f_val = limpar_float(f)
                
                if f_val <= 0: f_val = 1.4 
                
                sala.largura = l_val
                sala.comprimento = c_val
                sala.fator = f_val
                sala.observacao = obs
                
                sala.area = sala.largura * sala.comprimento
                sala.capacidade_alunos = int(sala.area / sala.fator)
                
        db.session.commit()
        return redirect(url_for('step2'))
        
    query = Sala.query.filter_by(escola_id=escola_db.id)
    if categoria_filtro: query = query.filter_by(categoria=categoria_filtro)
    salas_filtradas = query.order_by(Sala.nome.asc()).all()
    return render_template('editar_salas.html', escola=escola_db, salas=salas_filtradas, categoria=categoria_filtro)

@app.route('/step3', methods=['GET', 'POST'])
def step3():
    if 'escola_db_id' not in session: return redirect(url_for('login'))
    escola_db = db.session.get(Escola, session['escola_db_id'])
    if request.method == 'POST':
        nomes = request.form.getlist('nomes[]')
        turnos = request.form.getlist('turnos[]')
        qtds = request.form.getlist('qtds[]')
        turmas = []
        total = 0
        for n, t, q in zip(nomes, turnos, qtds):
            if n.strip():
                try: q_int = int(q)
                except: q_int = 0
                turmas.append({'nome': n, 'turno': t, 'qtd': q_int})
                total += q_int
        escola_db.json_turmas = json.dumps(turmas)
        escola_db.total_alunos = total
        db.session.commit()
        return redirect(url_for('step4'))
    if not escola_db.json_turmas:
        turmas, total = api_get_turmas_metabase(escola_db.nome)
        if turmas: escola_db.json_turmas = json.dumps(turmas); escola_db.total_alunos = total; db.session.commit()
    dados = {'turmas': json.loads(escola_db.json_turmas or '[]'), 'total_alunos': escola_db.total_alunos}
    return render_template('step3.html', dados=dados, escola_nome=escola_db.nome)

# ==============================================================================
# STEP 4 - PROFESSORES (SINC INTELIGENTE + HERANÇA + ANTI-NONE)
# ==============================================================================
@app.route('/step4', methods=['GET', 'POST'])
def step4():
    if 'escola_db_id' not in session: 
        return redirect(url_for('login'))
    
    escola_db = db.session.get(Escola, session['escola_db_id'])
    id_interno_escola = str(escola_db.id_interno)

    professores_db = Profissional.query.filter_by(escola_id_siage=id_interno_escola).all()

    def peso_formacao(f):
        f_upper = str(f).upper()
        if 'DOUTOR' in f_upper: return 5
        if 'MESTRADO' in f_upper or 'MESTRE' in f_upper: return 4
        if 'PÓS' in f_upper or 'POS' in f_upper or 'ESPECIALIZA' in f_upper: return 3
        if 'SUPERIOR' in f_upper or 'GRADUA' in f_upper or 'LICENCIATURA' in f_upper or 'PEDAGÓGICA' in f_upper: return 2
        return 1

    # ⚠️ MANTENHA 'True' AGORA PARA FORÇAR A CORREÇÃO. DEPOIS TROQUE PARA: request.args.get('sync') == 'true'
    # forcar_sincronizacao = True
    forcar_sincronizacao = request.args.get('sync') == 'true'
    
    if not professores_db or forcar_sincronizacao:
        print(f"\n⚠️ Sincronizando lista da escola {escola_db.nome}...")
        session['token'] = auto_login_selenium_robusto()
        token = session.get('token')

        url_lista = f"{URL_SIAGE_BASE}/api/Profissional/"
        professores_agrupados_api = {}
        
        situacoes_para_buscar = ['APROVADO', 'PRE_APROVADO', 'REPROVADO']
        
        for situacao in situacoes_para_buscar:
            page = 1
            print(f"\n🔎 Buscando Aba SIAGE: {situacao}...")
            
            while True:
                params = {
                    'page': page, 'numPerPage': 100, 'limitarQuantidadePagina': 'false', 
                    'chegouUltimaPagina': 'false', 'quantidadeRegistro': 99999,
                    'anoLetivoId': CONFIG_ANOS['2026']['id'], 'greId': ID_GRE_3,
                    'escolaId': id_interno_escola,
                    'situacaoChaveEnum': situacao, 
                    'situacao': situacao 
                }
                
                try:
                    data = api_fetch(url_lista, token, params)
                    lista_prof = encontrar_lista_oculta(data)
                    
                    if not lista_prof: break
                    
                    for p in lista_prof:
                        eid_siage = str(p.get('escolaId', ''))
                        
                        if eid_siage == id_interno_escola:
                            mat = str(p.get('matricula', '')).strip()
                            if not mat or mat == 'None': mat = str(p.get('id', ''))
                            
                            f_bruta = str(p.get('formacao', '')).replace('None', '').strip()
                            c_bruto = str(p.get('curso') or p.get('cursoNome') or p.get('nomeCurso') or '').replace('None', '').strip()
                            
                            if c_bruto and c_bruto.upper() not in f_bruta.upper():
                                formacao_texto = f"{f_bruta} - {c_bruto}".strip(' -')
                            else:
                                formacao_texto = f_bruta if f_bruta else 'Não informada'
                            
                            status_atual = str(p.get('situacaoChaveEnum', '')).upper()
                            chave_formacao = p.get('formacaoChaveEnum', '')
                            curso_id_atual = p.get('cursoId') or p.get('id')
                            
                            chave_agrupamento = f"{mat}_{status_atual}"

                            if chave_agrupamento not in professores_agrupados_api:
                                professores_agrupados_api[chave_agrupamento] = {
                                    'cursoId': curso_id_atual,
                                    'matricula': mat, 
                                    'nome': p.get('servidor', 'SEM NOME'),
                                    'cpf': p.get('cpf', '---'),
                                    'status': status_atual, 
                                    'escola_nome': p.get('escola', ''),
                                    'formacoes': {formacao_texto} 
                                }
                            else:
                                professores_agrupados_api[chave_agrupamento]['formacoes'].add(formacao_texto)
                                
                                if chave_formacao == 'CURSO_SUPERIOR':
                                    professores_agrupados_api[chave_agrupamento]['cursoId'] = curso_id_atual

                    if len(lista_prof) < 100: break
                    page += 1
                    
                except Exception as e:
                    print(f"❌ Erro na API do SIAGE (Status {situacao}): {e}")
                    break
                
        # SALVANDO NO BANCO DE DADOS
        for chave_agrupamento, dados in professores_agrupados_api.items():
            cid = str(dados['cursoId'])
            mat = dados['matricula']
            
            formacoes_ordenadas = sorted(list(dados['formacoes']), key=peso_formacao, reverse=True)
            formacoes_string = " | ".join(formacoes_ordenadas) 
            
            oficial = Profissional.query.filter_by(curso_id=cid).first()
            if not oficial:
                oficial = Profissional.query.filter_by(matricula=mat, status=dados['status'], escola_id_siage=id_interno_escola).first()
            
            # 🛡️ FILTRO ANTI-NONE NA HERANÇA
            obs_herdada = ''
            registro_antigo = Profissional.query.filter_by(matricula=mat, escola_id_siage=id_interno_escola).first()
            if registro_antigo:
                obs_raw = getattr(registro_antigo, 'observacao', '')
                if obs_raw is not None and str(obs_raw).strip() != 'None':
                    obs_herdada = str(obs_raw)

            if oficial:
                oficial.curso_id = cid
                oficial.matricula = mat
                oficial.nome = dados['nome']
                oficial.status = dados['status']
                oficial.formacao = formacoes_string
            else:
                novo = Profissional(
                    curso_id=cid, matricula=mat, nome=dados['nome'], cpf=dados['cpf'],
                    status=dados['status'], formacao=formacoes_string,
                    escola_nome_siage=dados['escola_nome'], escola_id_siage=id_interno_escola,
                    origem='SIAGE',
                    observacao=obs_herdada
                )
                db.session.add(novo)
            
            try:
                duplicatas = Profissional.query.filter(
                    Profissional.matricula == mat, 
                    Profissional.status == dados['status'],
                    Profissional.escola_id_siage == id_interno_escola, 
                    Profissional.curso_id != cid
                ).all()
                for extra in duplicatas:
                    db.session.delete(extra)
            except:
                pass 
                
        db.session.commit()
        professores_db = Profissional.query.filter_by(escola_id_siage=id_interno_escola).all()
        
    # =========================================================================
    # APRESENTAÇÃO PARA O HTML
    # =========================================================================
    qtd_aprovados, qtd_pre, qtd_reprovados = 0, 0, 0
    professores_agrupados_tela = {}

    for prof in professores_db:
        mat = prof.matricula
        status_prof = prof.status
        
        chave_tela = f"{mat}_{status_prof}"
        formacoes_linha = prof.formacao.split(' | ') if prof.formacao else ['Não informada']
        
        origem_banco = getattr(prof, 'origem', 'SIAGE')
        eh_manual = (origem_banco == 'MANUAL') or ('MANUAL' in str(prof.curso_id))

        if chave_tela not in professores_agrupados_tela:
            if status_prof == 'APROVADO': qtd_aprovados += 1
            elif status_prof == 'PRE_APROVADO': qtd_pre += 1
            elif status_prof == 'REPROVADO': qtd_reprovados += 1
            
            aulas_prof = Aula.query.filter_by(profissional_id=prof.curso_id).all()
            ch_total = sum(a.ch_semanal for a in aulas_prof)
            
            if ch_total == 0: cor_botao = "danger"
            elif ch_total > 0 and ch_total < 20: cor_botao = "warning"
            else: cor_botao = "success"
                
            # 🛡️ FILTRO ANTI-NONE PARA A TELA
            obs_raw = getattr(prof, 'observacao', '')
            obs_limpa = '' if obs_raw is None or str(obs_raw).strip() == 'None' else str(obs_raw)
                
            professores_agrupados_tela[chave_tela] = {
                'curso_id': prof.curso_id, 
                'matricula': mat, 
                'nome': prof.nome,
                'status': status_prof, 
                'formacoes': [], 
                'cor_botao': cor_botao,
                'origem': origem_banco, 
                'eh_manual': eh_manual,
                'observacao': obs_limpa
            }
        
        for f in formacoes_linha:
            if f not in professores_agrupados_tela[chave_tela]['formacoes']:
                professores_agrupados_tela[chave_tela]['formacoes'].append(f)

    professores_formatados = list(professores_agrupados_tela.values())
    professores_formatados.sort(key=lambda x: str(x['nome']).upper())

    return render_template('step4_professores.html', 
                           professores=professores_formatados,
                           qtd_aprovados=qtd_aprovados,
                           qtd_pre=qtd_pre,
                           qtd_reprovados=qtd_reprovados,
                           escola_nome=escola_db.nome)

@app.route('/salvar_lista_professores', methods=['POST'])
def salvar_lista_professores():
    nomes = request.form.getlist('nome_prof[]')
    matriculas = request.form.getlist('matricula_prof[]')
    formacoes = request.form.getlist('formacao_prof[]')
    status_list = request.form.getlist('status_prof[]')
    origens = request.form.getlist('origem_prof[]')
    
    # === CAPTURANDO A NOVA OBSERVAÇÃO ===
    observacoes = request.form.getlist('observacao_prof[]')
    
    # === RECEBENDO OS DOIS TIPOS DE CHAVES ===
    matricula_abrir = request.form.get('matricula_abrir')
    curso_id_abrir = request.form.get('curso_id_abrir') # <-- NOVA CHAVE!
    
    # Pega o ID da escola da base (e não do SIAGE genérico, para evitar erros)
    if 'escola_db_id' not in session:
        flash("Sessão expirada. Por favor, volte ao início.", "danger")
        return redirect(url_for('login'))
        
    escola_db = db.session.get(Escola, session['escola_db_id'])
    escola_id_siage = str(escola_db.id_interno)
    
    # 1. Busca os professores que já estão no Banco de Dados
    profissionais_banco = Profissional.query.filter_by(escola_id_siage=escola_id_siage).all()
    
    # 🚀 MUDANÇA IMPORTANTE NO DICIONÁRIO:
    # Como uma pessoa pode ter duas linhas (mesma matrícula, status diferentes),
    # a chave do nosso dicionário agora também é "matrícula + status" (igual no HTML)
    dict_profs_banco = {f"{p.matricula}_{p.status}": p for p in profissionais_banco if p.matricula}
    
    # Lista com as matrículas que continuam na tela (usado para apagar os manuais antigos)
    matriculas_na_tela = set(m.strip() for m in matriculas if m.strip())
    
    # === PARTE 1: ATUALIZAR OS EXISTENTES OU CRIAR OS NOVOS ===
    for i in range(len(matriculas)):
        mat = matriculas[i].strip()
        nome_atual = nomes[i].strip() if i < len(nomes) else ''
        status_atual = status_list[i].strip() if i < len(status_list) else 'APROVADO'
        
        if not mat or not nome_atual:
            continue
            
        origem_atual = origens[i] if i < len(origens) else 'MANUAL'
        obs_atual = observacoes[i] if i < len(observacoes) else '' 
        
        # Cria a chave de busca (Ex: 6525415_APROVADO ou 6525415_REPROVADO)
        chave_busca = f"{mat}_{status_atual}"
        
        if chave_busca in dict_profs_banco:
            # Já existe, só atualiza os dados
            prof = dict_profs_banco[chave_busca]
            prof.nome = nome_atual
            prof.formacao = formacoes[i]
            prof.observacao = obs_atual 
            if origem_atual == 'SIAGE':
                prof.origem = 'SIAGE'
        else:
            # === CRIA UM NOVO PROFESSOR MANUAL ===
            novo_prof = Profissional(
                escola_id_siage=escola_id_siage,
                matricula=mat,
                nome=nome_atual,
                formacao=formacoes[i],
                status=status_atual,
                curso_id=f"MANUAL_{mat}", 
                origem=origem_atual,
                observacao=obs_atual 
            )
            db.session.add(novo_prof)
            # Adiciona ao dicionário para não duplicar caso venha repetido
            dict_profs_banco[chave_busca] = novo_prof 
            
    # === PARTE 2: A MÁGICA DE APAGAR O MANUAL QUE FOI REMOVIDO ===
    for prof in profissionais_banco:
        eh_manual = (prof.origem == 'MANUAL') or (prof.curso_id and 'MANUAL' in prof.curso_id)
        
        if eh_manual and prof.matricula not in matriculas_na_tela:
            # 1. Apaga as aulas dela para não quebrar o quadro
            Aula.query.filter_by(profissional_id=prof.curso_id).delete()
            # 2. Apaga o professor do banco
            db.session.delete(prof)
            
    # Salva todas as mudanças de uma vez no banco
    db.session.commit()
    
    # =========================================================
    # 🚀 PARTE 3: O REDIRECIONAMENTO INFALÍVEL (O BOTÃO ABRIR)
    # =========================================================
    
    # Se recebeu a impressão digital única (Aprovada ou Reprovada do SIAGE)
    if curso_id_abrir and curso_id_abrir.strip() != "":
        return redirect(url_for('step4_edit', curso_id=curso_id_abrir))
        
    # Se for um professor manual recém-criado, usa a matrícula como plano B
    elif matricula_abrir and matricula_abrir.strip() != "":
        prof_alvo = Profissional.query.filter_by(
            matricula=matricula_abrir, 
            escola_id_siage=escola_id_siage,
            origem='MANUAL' # Garante que vai pegar o manual
        ).first()
        
        if prof_alvo:
            return redirect(url_for('step4_edit', curso_id=prof_alvo.curso_id))
        else:
            # Fallback de segurança extremo
            return redirect(url_for('step4_edit', curso_id=f"MANUAL_{matricula_abrir}"))
            
    else:
        # Se clicou apenas em "Salvar Lista Base"
        flash("Lista salva e atualizada com sucesso!", "success")
        return redirect(url_for('step4'))
# @app.route('/salvar_lista_professores', methods=['POST'])
# def salvar_lista_professores():
#     nomes = request.form.getlist('nome_prof[]')
#     matriculas = request.form.getlist('matricula_prof[]')
#     formacoes = request.form.getlist('formacao_prof[]')
#     status_list = request.form.getlist('status_prof[]')
#     origens = request.form.getlist('origem_prof[]')
    
#     # === CAPTURANDO A NOVA OBSERVAÇÃO ===
#     observacoes = request.form.getlist('observacao_prof[]')
    
#     matricula_abrir = request.form.get('matricula_abrir')
    
#     escola_id_siage = session.get('escola_id') 
    
#     if not escola_id_siage:
#         flash("Sessão expirada ou escola não selecionada. Por favor, volte ao início.", "danger")
#         return redirect(url_for('login'))
    
#     # 1. Busca os professores que já estão no Banco de Dados
#     profissionais_banco = Profissional.query.filter_by(escola_id_siage=escola_id_siage).all()
#     dict_profs_banco = {p.matricula: p for p in profissionais_banco if p.matricula}
    
#     # Lista com as matrículas que continuam na tela
#     matriculas_na_tela = set(m.strip() for m in matriculas if m.strip())
    
#     # === PARTE 1: ATUALIZAR OS EXISTENTES OU CRIAR OS NOVOS ===
#     for i in range(len(matriculas)):
#         mat = matriculas[i].strip()
#         nome_atual = nomes[i].strip() if i < len(nomes) else ''
        
#         if not mat or not nome_atual:
#             continue
            
#         origem_atual = origens[i] if i < len(origens) else 'MANUAL'
#         obs_atual = observacoes[i] if i < len(observacoes) else '' # Captura a observação da linha
        
#         if mat in dict_profs_banco:
#             # Já existe, só atualiza os dados
#             prof = dict_profs_banco[mat]
#             prof.nome = nome_atual
#             prof.formacao = formacoes[i]
#             prof.status = status_list[i]
#             prof.observacao = obs_atual # Salva a observação!
#             if origem_atual == 'SIAGE':
#                 prof.origem = 'SIAGE'
#         else:
#             # === MUDANÇA IMPORTANTE: Removida a trava do nome! ===
#             # Agora professores com mesmo nome e matrícula diferente (Evaristo, Charles) passam!
#             novo_prof = Profissional(
#                 escola_id_siage=escola_id_siage,
#                 matricula=mat,
#                 nome=nome_atual,
#                 formacao=formacoes[i],
#                 status=status_list[i],
#                 curso_id=f"MANUAL_{mat}", 
#                 origem=origem_atual,
#                 observacao=obs_atual # Salva a observação!
#             )
#             db.session.add(novo_prof)
#             # Adiciona ao dicionário para não duplicar caso venha repetido no mesmo envio
#             dict_profs_banco[mat] = novo_prof 
            
#     # === PARTE 2: A MÁGICA DE APAGAR O MANUAL QUE FOI REMOVIDO ===
#     for prof in profissionais_banco:
#         eh_manual = (prof.origem == 'MANUAL') or (prof.curso_id and 'MANUAL' in prof.curso_id)
        
#         if eh_manual and prof.matricula not in matriculas_na_tela:
#             # 1. Apaga as aulas dela para não quebrar o quadro
#             Aula.query.filter_by(profissional_id=prof.curso_id).delete()
#             # 2. Apaga o professor do banco
#             db.session.delete(prof)
            
#     # Salva todas as mudanças de uma vez no banco
#     db.session.commit()
    
#     # Redireciona para o lugar certo
#     if matricula_abrir and matricula_abrir.strip() != "":
#         prof_abrir = Profissional.query.filter_by(escola_id_siage=escola_id_siage, matricula=matricula_abrir).first()
#         if prof_abrir:
#             return redirect(url_for('step4_edit', curso_id=prof_abrir.curso_id))
#         else:
#             return redirect(url_for('step4_edit', curso_id=f"MANUAL_{matricula_abrir}"))
#     else:
#         flash("Lista salva e atualizada com sucesso!", "success")
#         return redirect(url_for('step4'))

@app.route('/step4_edit/<curso_id>', methods=['GET', 'POST'])
def step4_edit(curso_id):
    if 'escola_db_id' not in session: 
        return redirect(url_for('login'))
    
    escola_db = db.session.get(Escola, session['escola_db_id'])
    prof_db = Profissional.query.filter_by(curso_id=curso_id).first()
    
    if not prof_db:
        flash("Professor não encontrado.", "danger")
        return redirect(url_for('step4'))

    origem_prof = prof_db.origem if (hasattr(prof_db, 'origem') and prof_db.origem) else 'SIAGE'
    
    print("\n" + "="*60)
    print(f"🚀 INICIANDO ROTA STEP4_EDIT: {prof_db.nome}")
    print(f"👉 Origem no Banco de Dados: {origem_prof}")
    print("="*60)
    
    # === 1. RECEBENDO E SALVANDO DADOS DO FORMULÁRIO (POST) ===
    if request.method == 'POST':
        prof_db.email = request.form.get('email')
        prof_db.contato = request.form.get('contato')
        
        if hasattr(prof_db, 'observacao_2'):
            prof_db.observacao_2 = request.form.get('observacao_2')
            
        # 🔴 AQUI ESTÁ A ADIÇÃO PARA SALVAR A CARGA HORÁRIA EDITADA PELO DIRETOR
        novo_ch = request.form.get('ch_concurso')
        if novo_ch:
            prof_db.ch_concurso = novo_ch
        
        if origem_prof == 'MANUAL':
            formacao_digitada = request.form.get('formacao')
            if formacao_digitada:
                prof_db.formacao_completa = formacao_digitada 
                
        db.session.commit()
        flash("Dados atualizados com sucesso!", "success")
        return redirect(url_for('step4_edit', curso_id=curso_id))
        
    # === 2. LOGIN SIAGE ===
    if 'token' not in session or not session.get('token'): 
        session['token'] = auto_login_selenium_robusto()
    token = session.get('token')
    
    # === 3. INTEGRAÇÃO SIAGE (BUSCA DA FICHA E PDF) ===
    anexo_id = None
    link_download = None
    formacao_texto = prof_db.formacao_completa if hasattr(prof_db, 'formacao_completa') else getattr(prof_db, 'formacao', '')
    prof_data = {}

    if prof_db and origem_prof == 'SIAGE':
        id_vinculo_api = curso_id
        matricula_limpa = ''.join(filter(str.isdigit, str(prof_db.matricula)))
        nome_servidor = prof_db.nome.replace(" ", "+")
        nome_escola = escola_db.nome.replace(" ", "+") if escola_db else "ECI+PADRE+HILDON+BANDEIRA"
        
        # Parâmetros vitais que descobrimos
        ano_letivo_id = '50018994-3fec-4ed7-baec-cc3b869ade81'
        escola_id_siage = escola_db.id_interno if (escola_db and hasattr(escola_db, 'id_interno')) else 'ae162ac4-e6af-4187-b237-82dfd8b98938'

        print(f"🕵️‍♂️ [PASSO 1] Buscando ficha de {prof_db.nome} (Matrícula: {matricula_limpa})")
        
        # Formações possíveis no sistema do estado
        tipos_para_testar = ['CURSO_SUPERIOR', 'POS_GRADUACAO', 'FORM_COMP_PEDAGOGICA']
        sucesso = False

        # --- TENTATIVA A: Usar o ID que já temos (Tiro Direto) ---
        for tipo in tipos_para_testar:
            url_montada = (
                f"{URL_SIAGE_BASE}/api/Profissional/{id_vinculo_api}/"
                f"?page=1&numPerPage=50&limitarQuantidadePagina=false&chegouUltimaPagina=false"
                f"&cursoId={id_vinculo_api}&tipoFormacao={tipo}&servidor={nome_servidor}"
                f"&matricula={matricula_limpa}&nomeEscola={nome_escola}"
            )
            resp = api_fetch(url_montada, token, {})
            if isinstance(resp, dict) and resp.get('success') and resp.get('data'):
                prof_data = resp.get('data')
                sucesso = True
                print(f"✅ Sucesso com o ID atual usando a chave: {tipo}")
                break

        # --- TENTATIVA B (AUTO-CURA MASTER): O ID antigo morreu. Vamos caçar o novo! ---
        if not sucesso:
            print("⚠️ O ID está defasado. Iniciando varredura profunda no SIAGE...")
            novo_id = None
            novo_tipo = 'CURSO_SUPERIOR'
            
            situacoes = ["APROVADO", "PRE_APROVADO", "REPROVADO"]
            
            for situacao in situacoes:
                url_busca = (
                    f"{URL_SIAGE_BASE}/api/Profissional/"
                    f"?page=1&numPerPage=500&limitarQuantidadePagina=true&quantidadeRegistro=600&chegouUltimaPagina=false"
                    f"&anoLetivoId={ano_letivo_id}&escolaId={escola_id_siage}&situacao={situacao}"
                )
                
                resp_busca = api_fetch(url_busca, token, {})
                
                lista_candidatos = []
                if isinstance(resp_busca, dict) and resp_busca.get('data') and isinstance(resp_busca['data'], dict):
                    lista_candidatos = resp_busca['data'].get('page', {}).get('data', [])
                    if not lista_candidatos: 
                        lista_candidatos = resp_busca['data'].get('data', [])
                
                for cand in lista_candidatos:
                    if str(cand.get('matricula', '')).strip() == matricula_limpa:
                        novo_id = cand.get('cursoId') or cand.get('id')
                        novo_tipo = cand.get('formacaoChaveEnum', 'CURSO_SUPERIOR')
                        print(f"🎯 NOVO ID ENCONTRADO NA ABA '{situacao}': {novo_id}")
                        break
                
                if novo_id:
                    break
            
            if novo_id:
                print(f"💾 Salvando NOVO ID no banco de dados...")
                try:
                    prof_db.curso_id = novo_id 
                    db.session.commit()
                except Exception as e:
                    print(f"⚠️ Erro ao salvar novo ID no banco: {e}")

                url_montada_nova = (
                    f"{URL_SIAGE_BASE}/api/Profissional/{novo_id}/"
                    f"?page=1&numPerPage=50&limitarQuantidadePagina=false&chegouUltimaPagina=false"
                    f"&cursoId={novo_id}&tipoFormacao={novo_tipo}&servidor={nome_servidor}"
                    f"&matricula={matricula_limpa}&nomeEscola={nome_escola}"
                )
                resp_nova = api_fetch(url_montada_nova, token, {})
                
                if isinstance(resp_nova, dict) and resp_nova.get('success') and resp_nova.get('data'):
                    prof_data = resp_nova.get('data')
                    sucesso = True
                    print(f"✅ BINGO! Ficha recuperada e banco curado com sucesso!")
            else:
                print("❌ Auto-Cura falhou: Professora não encontrada em NENHUMA situação na escola.")

        # --- PROCESSANDO OS DADOS DA FICHA ---
        if sucesso and prof_data:
            form_api = prof_data.get('formacaoSuperior') or prof_data.get('formacaoPosGraduacao') or prof_data.get('formacao') or ''
            
            nivel = prof_data.get('nivelGrauAcademico', '')
            if nivel and form_api and not form_api.upper().startswith(nivel.upper()):
                form_api = f"{nivel} - {form_api}".strip(' -')
                
            if form_api:
                formacao_texto = form_api
            
            if hasattr(prof_db, 'formacao_completa') and prof_db.formacao_completa != formacao_texto:
                print(f"💾 Atualizando formação no banco: '{formacao_texto}'")
                prof_db.formacao_completa = formacao_texto
                db.session.commit()

            anexo_obj = prof_data.get('anexo')
            if isinstance(anexo_obj, dict):
                anexo_id = anexo_obj.get('id')
            else:
                anexo_id = prof_data.get('anexoId')
                
            print(f"📄 Status: {prof_data.get('status', 'N/A')} | Anexo ID: {anexo_id}")
        else:
            print("⚠️ A Ficha Detalhada não pôde ser recuperada.")

    else:
        print("⚠️ Origem MANUAL. Pulando API.")

    print("="*60 + "\n")

    link_download = f"{URL_SIAGE_BASE}/api/arquivo/{anexo_id}/professor" if anexo_id else None

    # === 4. PREPARANDO O DICIONÁRIO PARA O TEMPLATE HTML ===
    prof = {
        'nome': (prof_db.nome if prof_db else prof_data.get('servidor')) or '',
        'matricula': (prof_db.matricula if prof_db else prof_data.get('matricula')) or '',
        'ute': (escola_db.ute if (escola_db and hasattr(escola_db, 'ute')) else '---') or '---',
        'formacao': formacao_texto or '', 
        'status': (prof_db.status if hasattr(prof_db, 'status') else 'DESCONHECIDO') or 'DESCONHECIDO',
        'email': getattr(prof_db, 'email') or '',
        'contato': getattr(prof_db, 'contato') or '',
        'observacao_2': getattr(prof_db, 'observacao_2') or '',
        'anexo': link_download,
        'origem': origem_prof 
    }
    
    # === 5. REGRA DE NEGÓCIO DA CARGA HORÁRIA (CONCURSO VS SALA) ===
    ch_salva_bd = getattr(prof_db, 'ch_concurso', None)
    ch_api = prof_data.get('cargaHoraria') or prof_data.get('jornada') or prof_data.get('jornadaTrabalho')
    ch_raw = str(ch_salva_bd or ch_api or '30')
    
    import re
    numeros = re.findall(r'\d+', ch_raw)
    ch_concurso = int(numeros[0]) if numeros else 30

    if ch_concurso == 30:
        ch_alvo = 20
    elif ch_concurso == 40:
        ch_alvo = 27
    else:
        ch_alvo = ch_concurso 
        
    prof['ch_concurso'] = ch_concurso
    prof['ch_alvo'] = ch_alvo
    
    # === 6. SOMANDO AS AULAS (INCLUI LABORATÓRIOS E BIBLIOTECAS) ===
    aulas_db = Aula.query.filter_by(profissional_id=curso_id).all()
    total_ch_distribuida = sum(aula.ch_semanal for aula in aulas_db)
    prof['ch_distribuida'] = total_ch_distribuida

    # === DEFININDO O STATUS E CORES DO QUADRO ===
    if total_ch_distribuida == 0:
        status_cor = "danger" 
        status_texto = "Falta Preencher"
    elif total_ch_distribuida < ch_alvo:
        status_cor = "danger"
        status_texto = "Abaixo da Meta"
    elif total_ch_distribuida == ch_alvo:
        status_cor = "success"
        status_texto = "Completo"
    else: 
        status_cor = "warning" 
        status_texto = "Acima da Meta"

    prof['status_cor'] = status_cor
    prof['status_texto'] = status_texto

    import json
    turmas_escola = json.loads(escola_db.json_turmas) if (escola_db and escola_db.json_turmas) else []

    return render_template('step4_professor_edit.html', 
                           prof=prof, 
                           turmas_escola=turmas_escola, 
                           escola=escola_db.nome if escola_db else "", 
                           aulas=aulas_db, 
                           id_url=curso_id)
# @app.route('/step4_edit/<curso_id>', methods=['GET', 'POST'])
# def step4_edit(curso_id):
#     if 'escola_db_id' not in session: 
#         return redirect(url_for('login'))
    
#     escola_db = db.session.get(Escola, session['escola_db_id'])
#     prof_db = Profissional.query.filter_by(curso_id=curso_id).first()
    
#     if not prof_db:
#         flash("Professor não encontrado.", "danger")
#         return redirect(url_for('step4'))

#     origem_prof = prof_db.origem if (hasattr(prof_db, 'origem') and prof_db.origem) else 'SIAGE'
    
#     print("\n" + "="*60)
#     print(f"🚀 INICIANDO ROTA STEP4_EDIT: {prof_db.nome}")
#     print(f"👉 Origem no Banco de Dados: {origem_prof}")
#     print("="*60)
    
#     # === 1. RECEBENDO E SALVANDO DADOS DO FORMULÁRIO (POST) ===
#     if request.method == 'POST':
#         prof_db.email = request.form.get('email')
#         prof_db.contato = request.form.get('contato')
        
#         if hasattr(prof_db, 'observacao_2'):
#             prof_db.observacao_2 = request.form.get('observacao_2')
        
#         if origem_prof == 'MANUAL':
#             formacao_digitada = request.form.get('formacao')
#             if formacao_digitada:
#                 prof_db.formacao_completa = formacao_digitada 
                
#         db.session.commit()
#         flash("Dados atualizados com sucesso!", "success")
#         return redirect(url_for('step4_edit', curso_id=curso_id))
        
#     # === 2. LOGIN SIAGE ===
#     if 'token' not in session or not session.get('token'): 
#         session['token'] = auto_login_selenium_robusto()
#     token = session.get('token')
    
#     # === 3. INTEGRAÇÃO SIAGE (BUSCA DA FICHA E PDF) ===
#     anexo_id = None
#     link_download = None
#     formacao_texto = prof_db.formacao_completa if hasattr(prof_db, 'formacao_completa') else getattr(prof_db, 'formacao', '')
#     prof_data = {}

#     if prof_db and origem_prof == 'SIAGE':
#         id_vinculo_api = curso_id
#         matricula_limpa = ''.join(filter(str.isdigit, str(prof_db.matricula)))
#         nome_servidor = prof_db.nome.replace(" ", "+")
#         nome_escola = escola_db.nome.replace(" ", "+") if escola_db else "ECI+PADRE+HILDON+BANDEIRA"
        
#         # Parâmetros vitais que descobrimos
#         ano_letivo_id = '50018994-3fec-4ed7-baec-cc3b869ade81'
#         escola_id_siage = escola_db.id_interno if (escola_db and hasattr(escola_db, 'id_interno')) else 'ae162ac4-e6af-4187-b237-82dfd8b98938'

#         print(f"🕵️‍♂️ [PASSO 1] Buscando ficha de {prof_db.nome} (Matrícula: {matricula_limpa})")
        
#         # Formações possíveis no sistema do estado
#         tipos_para_testar = ['CURSO_SUPERIOR', 'POS_GRADUACAO', 'FORM_COMP_PEDAGOGICA']
#         sucesso = False

#         # --- TENTATIVA A: Usar o ID que já temos (Tiro Direto) ---
#         for tipo in tipos_para_testar:
#             url_montada = (
#                 f"{URL_SIAGE_BASE}/api/Profissional/{id_vinculo_api}/"
#                 f"?page=1&numPerPage=50&limitarQuantidadePagina=false&chegouUltimaPagina=false"
#                 f"&cursoId={id_vinculo_api}&tipoFormacao={tipo}&servidor={nome_servidor}"
#                 f"&matricula={matricula_limpa}&nomeEscola={nome_escola}"
#             )
#             resp = api_fetch(url_montada, token, {})
#             if isinstance(resp, dict) and resp.get('success') and resp.get('data'):
#                 prof_data = resp.get('data')
#                 sucesso = True
#                 print(f"✅ Sucesso com o ID atual usando a chave: {tipo}")
#                 break

#         # --- TENTATIVA B (AUTO-CURA MASTER): O ID antigo morreu. Vamos caçar o novo! ---
#         if not sucesso:
#             print("⚠️ O ID está defasado. Iniciando varredura profunda no SIAGE...")
#             novo_id = None
#             novo_tipo = 'CURSO_SUPERIOR'
            
#             # Varremos todas as abas para ter certeza que acharemos, mesmo se estiver REPROVADO
#             situacoes = ["APROVADO", "PRE_APROVADO", "REPROVADO"]
            
#             for situacao in situacoes:
#                 url_busca = (
#                     f"{URL_SIAGE_BASE}/api/Profissional/"
#                     f"?page=1&numPerPage=500&limitarQuantidadePagina=true&quantidadeRegistro=600&chegouUltimaPagina=false"
#                     f"&anoLetivoId={ano_letivo_id}&escolaId={escola_id_siage}&situacao={situacao}"
#                 )
                
#                 resp_busca = api_fetch(url_busca, token, {})
                
#                 lista_candidatos = []
#                 if isinstance(resp_busca, dict) and resp_busca.get('data') and isinstance(resp_busca['data'], dict):
#                     lista_candidatos = resp_busca['data'].get('page', {}).get('data', [])
#                     if not lista_candidatos: # Fallback caso venha em outro formato
#                         lista_candidatos = resp_busca['data'].get('data', [])
                
#                 # Procura a matrícula da nossa professora no meio da lista
#                 for cand in lista_candidatos:
#                     if str(cand.get('matricula', '')).strip() == matricula_limpa:
#                         novo_id = cand.get('cursoId') or cand.get('id')
#                         novo_tipo = cand.get('formacaoChaveEnum', 'CURSO_SUPERIOR')
#                         print(f"🎯 NOVO ID ENCONTRADO NA ABA '{situacao}': {novo_id}")
#                         break
                
#                 if novo_id:
#                     break # Achou, pode parar de procurar!
            
#             # Se achou o ID novo, atualiza o banco e puxa a ficha
#             if novo_id:
#                 print(f"💾 Salvando NOVO ID no banco de dados...")
#                 try:
#                     prof_db.curso_id = novo_id 
#                     db.session.commit()
#                 except Exception as e:
#                     print(f"⚠️ Erro ao salvar novo ID no banco: {e}")

#                 # Busca a ficha detalhada final
#                 url_montada_nova = (
#                     f"{URL_SIAGE_BASE}/api/Profissional/{novo_id}/"
#                     f"?page=1&numPerPage=50&limitarQuantidadePagina=false&chegouUltimaPagina=false"
#                     f"&cursoId={novo_id}&tipoFormacao={novo_tipo}&servidor={nome_servidor}"
#                     f"&matricula={matricula_limpa}&nomeEscola={nome_escola}"
#                 )
#                 resp_nova = api_fetch(url_montada_nova, token, {})
                
#                 if isinstance(resp_nova, dict) and resp_nova.get('success') and resp_nova.get('data'):
#                     prof_data = resp_nova.get('data')
#                     sucesso = True
#                     print(f"✅ BINGO! Ficha recuperada e banco curado com sucesso!")
#             else:
#                 print("❌ Auto-Cura falhou: Professora não encontrada em NENHUMA situação na escola.")

#         # --- PROCESSANDO OS DADOS DA FICHA ---
#         if sucesso and prof_data:
#             form_api = prof_data.get('formacaoSuperior') or prof_data.get('formacaoPosGraduacao') or prof_data.get('formacao') or ''
            
#             # Tratamento de string (ex: "LICENCIATURA - Biologia")
#             nivel = prof_data.get('nivelGrauAcademico', '')
#             if nivel and form_api and not form_api.upper().startswith(nivel.upper()):
#                 form_api = f"{nivel} - {form_api}".strip(' -')
                
#             if form_api:
#                 formacao_texto = form_api
            
#             # Salva formação exata no BD se mudou
#             if hasattr(prof_db, 'formacao_completa') and prof_db.formacao_completa != formacao_texto:
#                 print(f"💾 Atualizando formação no banco: '{formacao_texto}'")
#                 prof_db.formacao_completa = formacao_texto
#                 db.session.commit()

#             # Extraindo o Anexo
#             anexo_obj = prof_data.get('anexo')
#             if isinstance(anexo_obj, dict):
#                 anexo_id = anexo_obj.get('id')
#             else:
#                 anexo_id = prof_data.get('anexoId')
                
#             print(f"📄 Status: {prof_data.get('status', 'N/A')} | Anexo ID: {anexo_id}")
#         else:
#             print("⚠️ A Ficha Detalhada não pôde ser recuperada.")

#     else:
#         print("⚠️ Origem MANUAL. Pulando API.")

#     print("="*60 + "\n")

#     # Monta o link do anexo se existir
#     link_download = f"{URL_SIAGE_BASE}/api/arquivo/{anexo_id}/professor" if anexo_id else None

#     # === 4. PREPARANDO O DICIONÁRIO PARA O TEMPLATE HTML ===
#     prof = {
#         'nome': prof_db.nome if prof_db else prof_data.get('servidor', ''),
#         'matricula': prof_db.matricula if prof_db else prof_data.get('matricula', ''),
#         'ute': escola_db.ute if (escola_db and hasattr(escola_db, 'ute')) else '---',
#         'formacao': formacao_texto, 
#         'status': prof_db.status if hasattr(prof_db, 'status') else 'DESCONHECIDO',
#         'email': getattr(prof_db, 'email', ''),
#         'contato': getattr(prof_db, 'contato', ''),
#         'observacao_2': getattr(prof_db, 'observacao_2', ''),
#         'anexo': link_download,
#         'origem': origem_prof 
#     }
            
#     # === 5. REGRA DE NEGÓCIO DA CARGA HORÁRIA (CONCURSO VS SALA) ===
#     ch_raw = str(prof_data.get('cargaHoraria') or prof_data.get('jornada') or prof_data.get('jornadaTrabalho') or getattr(prof_db, 'ch_concurso', '30'))
    
#     import re
#     numeros = re.findall(r'\d+', ch_raw)
#     ch_concurso = int(numeros[0]) if numeros else 30

#     # A Mágica: Traduzindo o concurso para a meta real na escola
#     if ch_concurso == 30:
#         ch_alvo = 20
#     elif ch_concurso == 40:
#         ch_alvo = 27
#     else:
#         ch_alvo = ch_concurso 
        
#     prof['ch_concurso'] = ch_concurso
#     prof['ch_alvo'] = ch_alvo

#     # === 6. SOMANDO AS AULAS (INCLUI LABORATÓRIOS E BIBLIOTECAS) ===
#     aulas_db = Aula.query.filter_by(profissional_id=curso_id).all()
#     total_ch_distribuida = sum(aula.ch_semanal for aula in aulas_db)
#     prof['ch_distribuida'] = total_ch_distribuida

#     # === DEFININDO O STATUS E CORES DO QUADRO ===
#     status_cor = "danger" 
#     status_texto = "Falta Preencher"
    
#     if total_ch_distribuida > 0 and total_ch_distribuida < ch_alvo:
#         status_cor = "warning"
#         status_texto = "Incompleto"
#     elif total_ch_distribuida >= ch_alvo:
#         status_cor = "success"
#         status_texto = "Completo"

#     prof['status_cor'] = status_cor
#     prof['status_texto'] = status_texto

#     import json
#     turmas_escola = json.loads(escola_db.json_turmas) if (escola_db and escola_db.json_turmas) else []

#     # Envia tudo prontinho para o frontend renderizar
#     return render_template('step4_professor_edit.html', 
#                            prof=prof, 
#                            turmas_escola=turmas_escola, 
#                            escola=escola_db.nome if escola_db else "", 
#                            aulas=aulas_db, 
#                            id_url=curso_id)

# ==========================================
# ROTA PARA REMOVER UMA AULA DO BANCO
# ==========================================
@app.route('/remover_aula/<int:aula_id>/<curso_id>', methods=['POST', 'GET'])
def remover_aula(aula_id, curso_id):
    aula = db.session.get(Aula, aula_id)
    if aula:
        db.session.delete(aula)
        db.session.commit()
        flash("Aula removida com sucesso!", "warning")
        
    return redirect(url_for('step4_edit', curso_id=curso_id))

# ==========================================
# ROTA PARA SALVAR A AULA NO BANCO DE DADOS
# ==========================================
@app.route('/adicionar_aula/<curso_id>', methods=['POST'])
def adicionar_aula(curso_id):
    turno = request.form.get('turno')
    # 🔴 MUDANÇA: Se não vier série, salva como '-' em vez de vazio ou erro
    serie = request.form.get('serie') or '-' 
    letras_selecionadas = request.form.getlist('letras[]')
    disciplina = request.form.get('disciplina')
    disciplina_outra = request.form.get('disciplina_outra')
    formacao_id = request.form.get('formacao_id') 
    
    ch_base = int(request.form.get('ch_semanal', 0))
    
    # 🔴 MUDANÇA PRINCIPAL: Se ele não marcou NENHUMA turma/letra, nós criamos 
    # uma lista com um tracinho só para o sistema registrar 1 linha com a carga horária pedida.
    if not letras_selecionadas:
        letras_selecionadas = ['-']
        
    qtd_turmas = len(letras_selecionadas)

    # === 1. BUSCANDO A REGRA DE NEGÓCIO DA CARGA HORÁRIA ===
    prof_db = db.session.get(Profissional, curso_id)
    
    ch_raw = str(getattr(prof_db, 'cargaHoraria', None) or getattr(prof_db, 'ch_concurso', '30'))
    numeros = re.findall(r'\d+', ch_raw)
    ch_concurso = int(numeros[0]) if numeros else 30

    if ch_concurso == 30:
        ch_alvo = 20
    elif ch_concurso == 40:
        ch_alvo = 27
    else:
        ch_alvo = ch_concurso

    # === 2. VERIFICANDO O LIMITE DE HORAS (Cálculo mantido, Trava removida) ===
    carga_tentativa = ch_base * qtd_turmas 

    carga_atual = db.session.query(func.sum(Aula.ch_semanal)).filter_by(
        profissional_id=curso_id
    ).scalar() or 0

    # === 3. SALVANDO AS AULAS INDIVIDUAIS ===
    disciplina_final = disciplina_outra.strip().upper() if (disciplina == 'Outras' and disciplina_outra) else (disciplina.strip().upper() if disciplina else '')
        
    for letra in letras_selecionadas:
        nova_aula = Aula(
            profissional_id=curso_id,
            formacao_id=formacao_id,
            turno=turno,
            ano_serie=serie,
            turma_letra=letra,
            disciplina=disciplina_final,
            ch_semanal=ch_base
        )
        db.session.add(nova_aula)
        
    db.session.commit()
    
    flash(f"Aulas/Ambiente salvas com sucesso!", "success")
    return redirect(url_for('step4_edit', curso_id=curso_id) + '#quadro-aulas')
# # ==========================================
# # ROTA PARA SALVAR A AULA NO BANCO DE DADOS
# # ==========================================
# @app.route('/adicionar_aula/<curso_id>', methods=['POST'])
# def adicionar_aula(curso_id):
#     turno = request.form.get('turno')
#     serie = request.form.get('serie')
#     letras_selecionadas = request.form.getlist('letras[]')
#     disciplina = request.form.get('disciplina')
#     disciplina_outra = request.form.get('disciplina_outra')
#     formacao_id = request.form.get('formacao_id') 
    
#     ch_base = int(request.form.get('ch_semanal', 0))
#     qtd_turmas = len(letras_selecionadas)
    
#     if qtd_turmas == 0:
#         flash("Nenhuma turma foi selecionada.", "warning")
#         return redirect(url_for('step4_edit', curso_id=curso_id) + '#quadro-aulas')

#     # === 1. BUSCANDO A REGRA DE NEGÓCIO DA CARGA HORÁRIA ===
#     prof_db = db.session.get(Profissional, curso_id)
    
#     ch_raw = str(getattr(prof_db, 'cargaHoraria', None) or getattr(prof_db, 'ch_concurso', '30'))
#     numeros = re.findall(r'\d+', ch_raw)
#     ch_concurso = int(numeros[0]) if numeros else 30

#     if ch_concurso == 30:
#         ch_alvo = 20
#     elif ch_concurso == 40:
#         ch_alvo = 27
#     else:
#         ch_alvo = ch_concurso

#     # === 2. VERIFICANDO O LIMITE DE HORAS (Cálculo mantido, Trava removida) ===
#     carga_tentativa = ch_base * qtd_turmas 

#     carga_atual = db.session.query(func.sum(Aula.ch_semanal)).filter_by(
#         profissional_id=curso_id
#     ).scalar() or 0
    
#     # 🔴 MUDANÇA: A trava foi desativada! O sistema calcula, mas permite que o gestor ultrapasse o limite.
#     # if (carga_atual + carga_tentativa) > ch_alvo:
#     #     flash(f"Limite excedido na matrícula! A meta total é {ch_alvo}h. Você já distribuiu {carga_atual}h entre as disciplinas e tentou adicionar mais {carga_tentativa}h.", "danger")
#     #     return redirect(url_for('step4_edit', curso_id=curso_id) + '#quadro-aulas')

#     # === 3. SALVANDO AS AULAS INDIVIDUAIS ===
#     disciplina_final = disciplina_outra.strip().upper() if (disciplina == 'Outras' and disciplina_outra) else (disciplina.strip().upper() if disciplina else '')
        
#     for letra in letras_selecionadas:
#         nova_aula = Aula(
#             profissional_id=curso_id,
#             formacao_id=formacao_id, # Gravamos a qual formação a aula pertence para exibir corretamente depois
#             turno=turno,
#             ano_serie=serie,
#             turma_letra=letra,
#             disciplina=disciplina_final,
#             ch_semanal=ch_base
#         )
#         db.session.add(nova_aula)
        
#     db.session.commit()
    
#     # Mensagem de sucesso garantida:
#     flash(f"Aulas salvas com sucesso!", "success")
#     return redirect(url_for('step4_edit', curso_id=curso_id) + '#quadro-aulas')

# # ==============================================================================
# # STEP 4 - MODO RAIO-X (DIAGNÓSTICO)
# # ==============================================================================

# @app.route('/step4', methods=['GET', 'POST'])
# def step4():
#     if 'token' not in session or not session.get('token'): 
#         session['token'] = auto_login_selenium_robusto()
    
#     token = session.get('token')
#     print("\n🔍 INICIANDO RAIO-X DA API DO SIAGE...")

#     url_lista = f"{URL_SIAGE_BASE}/api/Profissional/"
    
#     # Pedimos apenas 2 professores da GRE toda, sem filtro de escola, para ver como eles vêm!
#     params = {
#         'page': 1, 
#         'numPerPage': 2, 
#         'anoLetivoId': CONFIG_ANOS['2026']['id'], 
#         'greId': ID_GRE_3
#     }
    
#     try:
#         data = api_fetch(url_lista, token, params)
#         lista_prof = encontrar_lista_oculta(data)
        
#         import json
#         print("\n" + "="*60)
#         print("🕵️ DADOS SECRETOS DE 1 PROFESSOR (COPIE ISSO E ME MANDE):")
#         if lista_prof:
#             print(json.dumps(lista_prof[0], indent=4, ensure_ascii=False))
#         else:
#             print("A lista veio completamente vazia!")
#         print("="*60 + "\n")
        
#         return "<h1>✅ Raio-X concluído! Olhe a tela preta do seu terminal, copie o texto que apareceu entre as linhas ======= e mande para mim!</h1>"
        
#     except Exception as e:
#         print(f"❌ Erro no Raio-X: {e}")
#         return f"<h1>Deu erro: {e}</h1>"

import io
import requests
from flask import send_file, request, session, flash, redirect, url_for

@app.route('/baixar_pdf_professor')
def baixar_pdf_professor():
    url_arquivo = request.args.get('url')
    
    # 🕵️‍♂️ MUDANÇA AQUI: Trocamos 'siage_token' por 'token' que é o que você encontrou!
    token = session.get('token')
    
    if not token:
        flash("Sessão expirada. Faça login novamente.", "danger")
        # Certifique-se que o nome da sua rota de login é 'login' ou ajuste abaixo
        return redirect(url_for('login')) 
        
    if not url_arquivo:
        flash("URL do arquivo não encontrada.", "danger")
        return redirect(request.referrer or url_for('step4'))

    # Prepara os cabeçalhos com o token correto
    headers = {"Authorization": f"Bearer {token}"}

    try:
        # Faz a requisição para a API do SIAGE
        response = requests.get(url_arquivo, headers=headers)
        
        if response.status_code == 200:
            import io
            from flask import send_file
            
            # Pega o conteúdo binário do PDF (os caracteres estranhos) e coloca na memória
            buffer = io.BytesIO(response.content)
            buffer.seek(0) # Volta o ponteiro para o início do arquivo virtual
            
            # Entrega o arquivo para o navegador forçando o download
            return send_file(
                buffer,
                mimetype='application/pdf',
                as_attachment=True,
                download_name='Anexo_Formacao_Professor.pdf'
            )
        else:
            # Se der erro 401, 403 ou 404 na API do SIAGE
            flash(f"O SIAGE retornou um erro ao tentar baixar o arquivo. (Erro {response.status_code})", "danger")
            return redirect(request.referrer or url_for('step4'))
            
    except Exception as e:
        # Se houver erro de conexão (timeout, servidor fora do ar, etc)
        flash(f"Erro ao conectar com o SIAGE para baixar o PDF: {str(e)}", "danger")
        return redirect(request.referrer or url_for('step4'))

# =========================================================================
# 1. REGRA DE HIERARQUIA EXCLUSIVA PARA PESSOAL DE APOIO
# =========================================================================
HIERARQUIA_APOIO = {
    'AUX. SECRETARIA': 1,
    'AUXILIAR DE SECRETARIA': 1,
    'AUXILIAR': 1,
    'APOIO PEDAGÓGICO': 2,
    'APOIO': 2,
    'BIBLIOTECÁRIO': 3,
    'MONITOR': 3,
    'READAPTAÇÃO': 4,
    'READAPTADO': 4,
    'PORTEIRO': 5,
    'VIGIA': 5,
    'MERENDEIRA': 6,
    'COZINHEIRA': 6,
    'ZELADOR': 7,
    'ASG': 7,
    'AUXILIAR DE SERVIÇOS': 7
}

def obter_peso_apoio(funcao):
    texto = funcao.strip().upper()
    for chave, peso in HIERARQUIA_APOIO.items():
        if chave in texto:
            return peso
    return 99 # Funções desconhecidas vão para o final

# =========================================================================
# DELETAR O PROFESSOR QUE FOI COLOCADO MANUALMENTE
# =========================================================================
@app.route('/delete_prof_manual/<curso_id>', methods=['POST'])
def delete_prof_manual(curso_id):
    if 'escola_db_id' not in session: 
        return redirect(url_for('login'))
        
    prof = Profissional.query.filter_by(curso_id=curso_id).first()
    
    if not prof:
        flash("Professor não encontrado.", "danger")
        return redirect(url_for('step4'))
        
    origem_prof = getattr(prof, 'origem', 'SIAGE')
    
    # TRAVA: Só apaga se for MANUAL
    if origem_prof == 'MANUAL':
        # 1. Primeiro apaga as aulas vinculadas a ele (para não dar erro no banco)
        Aula.query.filter_by(profissional_id=curso_id).delete()
        
        # 2. Depois apaga o professor
        db.session.delete(prof)
        db.session.commit()
        
        flash(f"Professor manual '{prof.nome}' apagado com sucesso!", "success")
        return redirect(url_for('step4'))
    else:
        flash("Operação negada: Professores oficiais do SIAGE não podem ser apagados.", "danger")
        return redirect(url_for('step4_edit', curso_id=curso_id))

# =========================================================================
# 2. ROTA DO STEP 5 (EQUIPE DE APOIO)
# =========================================================================
@app.route('/step5', methods=['GET', 'POST'])
def step5():
    if 'escola_db_id' not in session: return redirect(url_for('login'))
    escola_db = db.session.get(Escola, session['escola_db_id'])
    
    if request.method == 'POST':
        matriculas = request.form.getlist('matricula[]')
        nomes = request.form.getlist('nome[]')
        funcoes = request.form.getlist('funcao[]')
        
        # Pega os turnos
        turnos_m = request.form.getlist('turno_m[]')
        turnos_t = request.form.getlist('turno_t[]')
        turnos_n = request.form.getlist('turno_n[]')
        
        equipe_apoio = []
        for m, n, f, tm, tt, tn in zip(matriculas, nomes, funcoes, turnos_m, turnos_t, turnos_n):
            if n.strip(): # Só salva se o nome foi preenchido
                equipe_apoio.append({
                    'matricula': m,
                    'nome': n.upper(),
                    'funcao': f.upper(),
                    'turno_m': tm,
                    'turno_t': tt,
                    'turno_n': tn
                })
        
        # A MÁGICA: Ordena a equipe baseada na função
        equipe_apoio.sort(key=lambda pessoa: obter_peso_apoio(pessoa['funcao']))
        
        # Salva no banco de dados na coluna json_apoio
        escola_db.json_apoio = json.dumps(equipe_apoio)
        db.session.commit()
        
        # MENSAGEM DE SUCESSO E PERMANECE NA MESMA PÁGINA (Evita o erro 500)
        flash("Quadro da equipe de apoio salvo com sucesso!", "success")
        return redirect(url_for('step5'))
    
    # Se for GET (carregando a página), recupera os dados salvos para exibir
    equipe_salva = json.loads(escola_db.json_apoio) if escola_db.json_apoio else []
    return render_template('step5.html', equipe=equipe_salva)

# =========================================================================
# 3. ROTA DO STEP 6 (TELA DE CONTROLE)
# =========================================================================
@app.route('/step6', methods=['GET'])
def step6():
    if 'escola_db_id' not in session: return redirect(url_for('login'))
    escola_db = db.session.get(Escola, session['escola_db_id'])
    
    ano_vigente = datetime.now().year
    
    # CORREÇÃO DE SEGURANÇA: Filtra apenas os professores desta escola específica!
    professores_db = Profissional.query.filter_by(escola_id_siage=escola_db.id_interno).all()
    
    professores_dados = []
    
    # Variáveis do Raio-X
    resumo = {
        'total': 0,
        'completos': 0,
        'incompletos': 0,
        'ch_total': 0
    }
    
    import re
    
    for prof in professores_db:
        aulas_prof = Aula.query.filter_by(profissional_id=prof.curso_id).all()
        ch_distribuida = sum(a.ch_semanal for a in aulas_prof)
        
        # --- Regra Matemática Oficial da Carga Horária ---
        ch_raw = str(getattr(prof, 'ch_concurso', 30))
        numeros = re.findall(r'\d+', ch_raw)
        ch_concurso = int(numeros[0]) if numeros else 30
        
        if ch_concurso == 30:
            ch_alvo = 20
        elif ch_concurso == 40:
            ch_alvo = 27
        else:
            ch_alvo = ch_concurso
        # -------------------------------------------------
        
        status = 'completo' if ch_distribuida >= ch_alvo else 'incompleto'
        
        # Preenchendo os dados do Raio-X
        resumo['total'] += 1
        resumo['ch_total'] += ch_distribuida
        if status == 'completo':
            resumo['completos'] += 1
        else:
            resumo['incompletos'] += 1
        
        professores_dados.append({
            'curso_id': prof.curso_id,
            'nome': prof.nome,
            'disciplina': getattr(prof, 'formacao_completa', prof.formacao),
            'ch_distribuida': ch_distribuida, # Necessário para mostrar na tabela
            'status': status,
        })
        
    # Mantém a sua ordenação alfabética    
    professores_dados.sort(key=lambda x: x['nome'])

    # Mantém a sua lógica original de buscar o e-mail do diretor
    import json
    diretivo = json.loads(escola_db.json_diretivo) if getattr(escola_db, 'json_diretivo', None) else []
    email_escola = next((d['email'] for d in diretivo if 'DIRETOR' in str(d.get('cargo', '')).upper()), '')
    if not email_escola and diretivo: email_escola = diretivo[0].get('email', '')

    return render_template('step6.html', 
                           escola=escola_db, 
                           ano=ano_vigente,
                           professores=professores_dados,
                           resumo=resumo,          # Envia o Raio-X para o HTML
                           email_escola=email_escola)

# =========================================================================
# 4. API PARA DISPARO DE E-MAIL E PDF COM XHTML2PDF (MÁGICA NO BACKEND)
# =========================================================================
@app.route('/api/enviar_pdf', methods=['POST'])
def api_enviar_pdf():
    if 'escola_db_id' not in session: 
        return jsonify({'status': 'error', 'msg': 'Sessão expirada. Faça login novamente.'}), 401
        
    dados = request.json
    professores_selecionados = dados.get('professores_ids', [])
    acao = dados.get('acao') # 'baixar' ou 'enviar'
    email_escola = dados.get('email_escola')
    
    ano_vigente = datetime.now().year
    escola_db = db.session.get(Escola, session['escola_db_id'])
    
    # 1. BUSCA EXATA DA EQUIPE (STEP 2)
    diretivo = json.loads(escola_db.json_equipe) if getattr(escola_db, 'json_equipe', None) else []
    
    # 2. BUSCA EXATA DA INFRAESTRUTURA (STEP 2) - Fazendo a contagem ao vivo
    count_ped = Sala.query.filter_by(escola_id=escola_db.id, categoria='PEDAGOGICA').count()
    count_lab = Sala.query.filter_by(escola_id=escola_db.id, categoria='LABORATORIO').count()
    count_adm = Sala.query.filter_by(escola_id=escola_db.id, categoria='ADMIN').count()
    count_div = Sala.query.filter_by(escola_id=escola_db.id, categoria='DIVERSOS').count()
    
    infra_counts = {
        'pedagogica': count_ped,
        'laboratorio': count_lab,
        'admin': count_adm,
        'diversos': count_div
    }
    
    # 3. BUSCA EXATA DAS TURMAS (STEP 3)
    turmas = json.loads(escola_db.json_turmas) if escola_db.json_turmas else []
    
    # 4. BUSCA EXATA DO APOIO (STEP 5)
    apoio = json.loads(escola_db.json_apoio) if getattr(escola_db, 'json_apoio', None) else []
    
    # 5. PREPARA OS PROFESSORES E AULAS
    todos_professores = Profissional.query.all()
    professores_para_pdf = []
    
    for prof in todos_professores:
        if prof.curso_id in professores_selecionados:
            aulas = Aula.query.filter_by(profissional_id=prof.curso_id).all()
            professores_para_pdf.append({
                'matricula': prof.matricula,
                'nome': prof.nome,
                'disciplina': getattr(prof, 'formacao_completa', prof.formacao),
                'email': prof.email,
                'contato': prof.contato,
                'aulas': aulas
            })
            
    professores_para_pdf.sort(key=lambda x: x['nome'])

    # 6. RENDERIZA O PDF
    html_renderizado = render_template('pdf_oficial.html', 
                                       ano=ano_vigente, 
                                       escola=escola_db, 
                                       turmas=turmas, 
                                       apoio=apoio, 
                                       diretivo=diretivo,
                                       infra=infra_counts,  # <--- Passamos os cálculos exatos!
                                       professores=professores_para_pdf)

    # 7. GERA E ENVIA (O resto continua igual)
    pdf_bytes = io.BytesIO()
    pisa_status = pisa.CreatePDF(html_renderizado, dest=pdf_bytes)
    
    if pisa_status.err:
        return jsonify({'status': 'error', 'msg': 'Erro interno ao desenhar o PDF.'}), 500

    pdf_data = pdf_bytes.getvalue()
    nome_arquivo = f"Quadro_Aulas_{escola_db.nome.replace(' ', '_')}_{ano_vigente}.pdf"

    if acao == 'baixar':
        pdf_base64 = base64.b64encode(pdf_data).decode('utf-8')
        return jsonify({'status': 'success', 'acao': 'baixar', 'nome_arquivo': nome_arquivo, 'pdf_base64': pdf_base64})
        
    elif acao == 'enviar':
        try:
            msg = EmailMessage()
            msg['Subject'] = f'Quadro de Aulas {ano_vigente} - {escola_db.nome}'
            
            email_sistema = 'franciscogambarra@see.pb.gov.br' 
            senha_app = 'rdresavxegovlbbb'
            
            msg['From'] = email_sistema
            msg['To'] = 'nudea.3gre@see.pb.gov.br'
            
            if email_escola and '@' in email_escola: msg['Reply-To'] = email_escola
            
            texto_email = f"Olá Equipe NUDEA / 3ª GRE,\n\nSegue em anexo o Quadro de Aulas de {ano_vigente} da escola {escola_db.nome}.\n"
            msg.set_content(texto_email)
            msg.add_attachment(pdf_data, maintype='application', subtype='pdf', filename=nome_arquivo)
            
            with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
                smtp.login(email_sistema, senha_app) 
                smtp.send_message(msg)
                
            return jsonify({'status': 'success', 'msg': 'Documento oficial gerado e enviado com sucesso!'})
        except Exception as e:
            return jsonify({'status': 'error', 'msg': f'Erro no envio: {str(e)}'}), 500

# =========================================================================
# 5. API PARA RECEBER PDF ASSINADO, SALVAR NO BD E ENVIAR POR E-MAIL
# =========================================================================
@app.route('/api/upload_enviar_pdf', methods=['POST'])
def api_upload_enviar_pdf():
    if 'escola_db_id' not in session: 
        return jsonify({'status': 'error', 'msg': 'Sessão expirada. Faça login novamente.'}), 401
        
    # Verifica se o arquivo veio na requisição
    if 'arquivo_pdf' not in request.files:
        return jsonify({'status': 'error', 'msg': 'Nenhum arquivo foi enviado.'}), 400
        
    arquivo = request.files['arquivo_pdf']
    email_escola = request.form.get('email_escola', '')
    
    if arquivo.filename == '':
        return jsonify({'status': 'error', 'msg': 'Você não selecionou nenhum arquivo.'}), 400
        
    if not arquivo.filename.lower().endswith('.pdf'):
        return jsonify({'status': 'error', 'msg': 'O arquivo deve ser obrigatoriamente um PDF.'}), 400

    try:
        escola_db = db.session.get(Escola, session['escola_db_id'])
        ano_vigente = datetime.now().year
        
        # Lê os bytes do arquivo enviado
        pdf_bytes = arquivo.read()
        
        # 1. SALVAR NO BANCO DE DADOS
        # ⚠️ TROQUE 'pdf_assinado' PELO NOME REAL DA SUA COLUNA NO BANCO DE DADOS
        escola_db.pdf_assinado = pdf_bytes 
        db.session.commit()

        # 2. ENVIAR O E-MAIL
        msg = EmailMessage()
        msg['Subject'] = f'Quadro de Aulas ASSINADO {ano_vigente} - {escola_db.nome}'
        
        # ⚠️ SUAS CREDENCIAIS AQUI
        email_sistema = 'franciscogambarra@see.pb.gov.br' 
        senha_app = 'rdresavxegovlbbb'
        
        msg['From'] = email_sistema
        msg['To'] = 'nudea.3gre@see.pb.gov.br'
        
        if email_escola and '@' in email_escola:
            msg['Reply-To'] = email_escola
        
        texto_email = f"Olá Equipe NUDEA / 3ª GRE,\n\nSegue em anexo o Quadro de Aulas de {ano_vigente} da escola {escola_db.nome}, devidamente validado e assinado via Gov.br.\n\nEste documento também já se encontra salvo no nosso Banco de Dados."
        msg.set_content(texto_email)
        
        nome_arquivo = f"Quadro_Assinado_{escola_db.nome.replace(' ', '_')}_{ano_vigente}.pdf"
        msg.add_attachment(pdf_bytes, maintype='application', subtype='pdf', filename=nome_arquivo)
        
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
            smtp.login(email_sistema, senha_app) 
            smtp.send_message(msg)
            
        return jsonify({'status': 'success', 'msg': 'Documento recebido, salvo no sistema e enviado com sucesso para a GRE!'})
        
    except Exception as e:
        return jsonify({'status': 'error', 'msg': f'Erro durante o processamento: {str(e)}'}), 500

# with app.app_context():
#     try:
#         from sqlalchemy import text
#         # Isso vai APENAS mudar a senha de volta para o padrão, mantendo todas as turmas e professores intactos!
#         db.session.execute(text("UPDATE escola SET senha = '123456'"))
#         db.session.commit()
#         print("✅ SUCESSO: A senha foi resetada para 123456. Nenhum dado foi perdido!")
#     except Exception as e:
#         print(f"Aviso: {e}")

from sqlalchemy import text # Certifique-se de que isso está no topo do seu arquivo, caso já não esteja!

@app.route('/atualizar_meu_banco')
def atualizar_meu_banco():
    # Lista de todas as colunas que precisamos garantir que existam
    comandos_sql = [
        "ALTER TABLE lista_profissionais ADD COLUMN observacao VARCHAR(500)",
        "ALTER TABLE lista_profissionais ADD COLUMN observacao_2 VARCHAR(500)",
        "ALTER TABLE lista_profissionais ADD COLUMN formacao_superior VARCHAR(250)",
        "ALTER TABLE lista_profissionais ADD COLUMN anexo_nome VARCHAR(200)",
        "ALTER TABLE lista_profissionais ADD COLUMN anexo_caminho VARCHAR(500)",
        
        # 🔴 AQUI ESTÁ A NOSSA NOVA COLUNA QUE VAI SALVAR O DIA:
        "ALTER TABLE aula ADD COLUMN formacao_id VARCHAR(150)",
        
        "ALTER TABLE lista_profissionais ADD COLUMN ch_concurso VARCHAR(50)"
    ]
    
    resultados = []
    
    for comando in comandos_sql:
        try:
            db.session.execute(text(comando))
            db.session.commit()
            resultados.append(f"✅ SUCESSO: {comando}")
        except Exception as e:
            # Se der erro (ex: coluna já existe), fazemos rollback para a próxima não travar
            db.session.rollback()
            resultados.append(f"⚠️ IGNORADO (Já existe): {comando.split('ADD COLUMN ')[1]}")
            
    # Cria uma resposta visual para você ver o que aconteceu
    html_resposta = "<h1>Status da Atualização do Banco:</h1><ul>"
    for r in resultados:
        html_resposta += f"<li>{r}</li>"
    html_resposta += "</ul><br><a href='/' style='padding: 10px 20px; background: #007bff; color: white; text-decoration: none; border-radius: 5px;'>Voltar para o Sistema</a>"
    
    return html_resposta

@app.route('/corrigir_diplomas')
def corrigir_diplomas():
    if 'escola_db_id' not in session: 
        return redirect(url_for('login'))
    
    escola_db = db.session.get(Escola, session['escola_db_id'])
    id_interno_escola = str(escola_db.id_interno)
    
    if 'token' not in session or not session.get('token'): 
        session['token'] = auto_login_selenium_robusto()
    token = session.get('token')
    
    url_lista = f"{URL_SIAGE_BASE}/api/Profissional/"
    
    # Função para ordenar os títulos (para ficar bonitinho na caixinha)
    def peso_formacao(f):
        f_upper = str(f).upper()
        if 'DOUTOR' in f_upper: return 5
        if 'MESTRADO' in f_upper or 'MESTRE' in f_upper: return 4
        if 'PÓS' in f_upper or 'POS' in f_upper or 'ESPECIALIZA' in f_upper: return 3
        if 'SUPERIOR' in f_upper or 'GRADUA' in f_upper or 'LICENCIATURA' in f_upper or 'PEDAGÓGICA' in f_upper: return 2
        return 1

    params = {
        'page': 1, 'numPerPage': 600, 'limitarQuantidadePagina': 'false', 
        'chegouUltimaPagina': 'false', 'quantidadeRegistro': 99999,
        'anoLetivoId': CONFIG_ANOS['2026']['id'], 'greId': ID_GRE_3,
        'escolaId': id_interno_escola 
    }
    
    try:
        data = api_fetch(url_lista, token, params)
        lista_prof = encontrar_lista_oculta(data)
        
        # Mapa para guardar o ID Oficial E a lista de todas as formações
        mapa_dados = {}
        if lista_prof:
            for p in lista_prof:
                mat = str(p.get('matricula', '')).strip()
                formacao_texto = p.get('formacao', 'Não informada')
                
                if mat not in mapa_dados:
                    mapa_dados[mat] = {'id_superior': None, 'todas_formacoes': set()}
                
                # Guarda a formação (Pós, Mestrado, etc)
                mapa_dados[mat]['todas_formacoes'].add(formacao_texto)
                
                # Acha qual é o ID do Curso Superior
                if p.get('formacaoChaveEnum') == 'CURSO_SUPERIOR':
                    mapa_dados[mat]['id_superior'] = p.get('cursoId')
                
        # Pega os professores do SEU BANCO
        profs_banco = Profissional.query.filter_by(escola_id_siage=id_interno_escola).all()
        
        profs_por_mat = {}
        for prof in profs_banco:
            if prof.origem == 'MANUAL':
                continue
            if prof.matricula not in profs_por_mat:
                profs_por_mat[prof.matricula] = []
            profs_por_mat[prof.matricula].append(prof)
            
        for mat, lista_clones in profs_por_mat.items():
            oficial = lista_clones[0]
            
            if len(lista_clones) > 1:
                for clone in lista_clones[1:]:
                    Aula.query.filter_by(profissional_id=clone.curso_id).update({'profissional_id': oficial.curso_id})
                    db.session.delete(clone)
            
            if mat in mapa_dados:
                # O CONSERTO ESTÁ AQUI: Reconstrói a string "Curso Superior | Pós-Graduação"
                formacoes_ordenadas = sorted(list(mapa_dados[mat]['todas_formacoes']), key=peso_formacao, reverse=True)
                oficial.formacao = " | ".join(formacoes_ordenadas)
                
                id_correto = mapa_dados[mat]['id_superior']
                if id_correto and oficial.curso_id != id_correto:
                    Aula.query.filter_by(profissional_id=oficial.curso_id).update({'profissional_id': id_correto})
                    oficial.curso_id = id_correto
                
                # Puxa os detalhes do Anexo da API
                if id_correto:
                    try:
                        url_detalhe = f"{URL_SIAGE_BASE}/api/Profissional/{id_correto}/"
                        detalhe_data = api_fetch(url_detalhe, token, {})
                        if isinstance(detalhe_data, dict) and 'data' in detalhe_data:
                            d = detalhe_data['data']
                            oficial.formacao_superior = d.get('formacaoSuperior')
                            anexo = d.get('anexo')
                            if anexo:
                                oficial.anexo_nome = anexo.get('nomeOriginal')
                                oficial.anexo_caminho = anexo.get('caminhoArquivo')
                    except Exception as e:
                        print(f"Erro ao baixar anexo da matricula {mat}: {e}")
                    
        db.session.commit()
        
        html_sucesso = """
        <div style="font-family: sans-serif; text-align: center; margin-top: 50px;">
            <h1 style="color: #28a745;">✅ SUCESSO ABSOLUTO!</h1>
            <p style="font-size: 18px;">Formações reconstruídas, professores unificados e anexos vinculados.</p>
            <br>
            <a href="/step4" style="padding: 10px 20px; background: #0056b3; color: white; text-decoration: none; border-radius: 5px; font-weight: bold;">Voltar para o Sistema</a>
        </div>
        """
        return html_sucesso
        
    except Exception as e:
        return f"<h1>Erro:</h1><p>{e}</p>"
    
@app.route('/quadro_geral_professores', methods=['GET'])
def quadro_geral_professores():
    if 'escola_db_id' not in session:
        return redirect(url_for('login'))

    # Mudança: Usamos request.args para pegar o termo da URL (Formulário GET)
    termo_busca = request.args.get('termo_busca', '').strip()
    resultados = []

    if termo_busca:
        # Busca profissionais pelo nome ou matrícula
        professores_encontrados = Profissional.query.filter(
            (Profissional.nome.ilike(f"%{termo_busca}%")) | 
            (Profissional.matricula.ilike(f"%{termo_busca}%"))
        ).all()

        profs_agrupados = {}

        for p in professores_encontrados:
            if p.matricula not in profs_agrupados:
                profs_agrupados[p.matricula] = {
                    'nome': p.nome,
                    'matricula': p.matricula,
                    'escolas': {},
                    'ch_total_rede': 0
                }

            # Lógica para identificar o nome da escola
            nome_escola = "Escola Não Encontrada"
            
            # 1ª Tentativa: Cadastro direto
            if p.escola_nome_siage and str(p.escola_nome_siage).strip() not in ["", "None"]:
                nome_escola = p.escola_nome_siage
            else:
                # 2ª Tentativa: Buscar na tabela Escola usando 'id_interno'
                try:
                    escola = Escola.query.filter_by(id_interno=p.escola_id_siage).first()
                    if escola and escola.nome:
                        nome_escola = escola.nome
                except Exception as e:
                    print(f"Erro ao buscar escola: {e}")

            # Busca as aulas alocadas para este registro
            aulas_prof = Aula.query.filter_by(profissional_id=p.curso_id).all()
            ch_na_escola = sum(a.ch_semanal for a in aulas_prof)

            # Agrupa os dados por escola (tratando o caso de múltiplas escolas)
            profs_agrupados[p.matricula]['escolas'][nome_escola] = {
                'aulas': aulas_prof,
                'ch_escola': ch_na_escola,
                'status': p.status,
                'observacao': getattr(p, 'observacao_2', '') or getattr(p, 'observacao', '')
            }

            # Soma a carga horária total na rede
            profs_agrupados[p.matricula]['ch_total_rede'] += ch_na_escola

        resultados = list(profs_agrupados.values())

    # Retorna o template com a variável versao_cache para sincronia com o base.html
    return render_template(
        'quadro_geral_professores.html', 
        termo_busca=termo_busca, 
        resultados=resultados,
        versao_cache=VERSAO_CACHE  # Certifique-se que VERSAO_CACHE está definida no seu app
    )

@app.after_request
def add_header(response):
    """
    Força o navegador a sempre baixar a versão mais recente da página HTML,
    ignorando o cache antigo (Resolve o problema do Hugging Face Embed).
    """
    # Aplica a regra de não fazer cache apenas para arquivos HTML
    if 'text/html' in response.headers.get('Content-Type', ''):
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, post-check=0, pre-check=0, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '-1'
    return response

if __name__ == '__main__':
    # O host='0.0.0.0' avisa ao Flask para aceitar conexões de qualquer IP da sua rede
    app.run(host='0.0.0.0', port=7860, debug=True)