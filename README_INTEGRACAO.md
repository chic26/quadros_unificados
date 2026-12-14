# Sistema Unificado 3ª GRE (`quadro_escolar_3gre` + `appFlask`)

Aplicação Flask consolidada reunindo os dois sistemas sob um único ponto de entrada (`run.py`) e preservando integralmente os arquivos de PostgreSQL/Neon e bancos locais originais de ambos os projetos.

## Arquivos PostgreSQL, Neon e bancos preservados
- `NEONconnectionStrings.txt` (string de conexão Neon.tech preservada do `appFlask`)
- `.env` (variáveis `SIAGE_CPF`, `SIAGE_SENHA`, `MB_USER`, `MB_PASS`, `MB_CARD_ID` preservadas)
- `instance/quadro_aulas_v01.db` e `instancedb/quadro_aulas_v01.db` (ambas as cópias originais de 774.144 bytes mantidas intactas)
- `requirements_quadro_escolar.txt` e `requirements_quadro_aulas.txt` (originais individuais) + `requirements.txt` (unificado)
- `legacy_configs/config.quadro_escolar.py`, `legacy_configs/Dockerfile.appFlask` e `legacy_configs/flask_quadro_aulas_app.original.py` (backups exatos dos arquivos originais)
- `sql/schema_postgresql_unificado.sql` (DDL idempotente `CREATE TABLE IF NOT EXISTS` das 13 tabelas, com `BYTEA` para `escola.pdf_assinado`)

## Ordem de resolução do banco (`app/config.py`)
1. `DATABASE_URL` no ambiente ou no `.env`
2. Primeira URL válida em `NEONconnectionStrings.txt` (desative com `USE_NEON_FILE=false` se desejar rodar apenas offline no SQLite)
3. Fallback local `instance/quadro_aulas_v01.db`

Em qualquer conexão PostgreSQL, a URI converte `postgres://` para `postgresql://`, garante `client_encoding=utf8` e `sslmode=require` (para hosts `neon.tech`) e habilita `pool_pre_ping=True` e `pool_recycle=300`.

## Mapa principal de rotas
- `/` — `quadro_escolar_3gre` (escolas, planejamento, apoio CLT em `/step5`, professores, atuação, quadro informado, quadro escolar, conferência e confirmação final)
- `/quadro-aulas/` — `appFlask` integrado (login, primeiro acesso, sincronização SIAGE/Metabase, `/quadro-aulas/step2`, `/quadro-aulas/step3`, `/quadro-aulas/step4`, `/quadro-aulas/step4_edit/<curso_id>`, `/quadro-aulas/step5`, `/quadro-aulas/step6`, `/quadro-aulas/quadro_geral_professores` e APIs de PDF)
- `/integracao/` e `/integracao/status` — diagnóstico das 13 tabelas e sincronização não destrutiva (`POST /integracao/sincronizar`)

## Como executar
```bash
pip install -r requirements.txt
# Conectado ao Neon PostgreSQL (usa DATABASE_URL ou NEONconnectionStrings.txt):
python run.py
# Ou apenas offline usando instance/quadro_aulas_v01.db:
USE_NEON_FILE=false python run.py
```
Para deploy via Docker (Hugging Face Spaces na porta `7860`):
```bash
docker build -t sistema-unificado-3gre .
docker run -p 7860:7860 sistema-unificado-3gre
```
