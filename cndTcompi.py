# -*- coding: utf-8 -*-
import streamlit as st
import pandas as pd
import os
import requests
import re
import sqlite3
from datetime import datetime, timedelta
from io import BytesIO
from dotenv import load_dotenv
import time
import math
import threading
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import warnings
import traceback
import base64

# Bibliotecas para funcionalidades solicitadas
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.serialization import pkcs12
from apscheduler.schedulers.background import BackgroundScheduler
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
import smtplib
import plotly.graph_objects as go
from AesEverywhere import aes256

# Correção para o Streamlit em threads
from streamlit_patch import apply_patch
apply_patch()

# Funções auxiliares para paginação (VERSÃO FINAL E LIMPA)
def proxima_pagina():
    st.session_state.page_number += 1
    st.rerun()

def pagina_anterior():
    st.session_state.page_number -= 1
    st.rerun()

warnings.filterwarnings("ignore", message="missing ScriptRunContext")

# =============================================
# CONFIGURAÇÕES INICIAIS E VARIÁVEIS DE AMBIENTE
# =============================================
load_dotenv()
st.set_page_config(page_title="Painel de Consultas Fiscais", layout="wide")

INFOSIMPLES_TOKEN = os.getenv("INFOSIMPLES_TOKEN", "").strip()
INFOSIMPLES_CRYPTO_KEY = os.getenv("INFOSIMPLES_CRYPTO_KEY", "").strip()
CNPJA_TOKEN = os.getenv("CNPJA_TOKEN", "").strip()
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", 587))
EMAIL_USER = os.getenv("EMAIL_USER", "")
EMAIL_PASS = os.getenv("EMAIL_PASS", "")
CRYPTOGRAPHY_KEY = os.getenv("CRYPTOGRAPHY_KEY", "")

# Constantes
DB_FILE = "sistema_consultas2.db"
CERTIFICADOS_DIR = Path("certificados_grupos")
RESULTADOS_DIR = Path("resultados_consultas")
ERROS_DIR = Path("erros_consultas")
DOCUMENTOS_DIR = Path("documentos_empresas")
JSON_LOGS_DIR = Path("json_logs")

CERTIFICADOS_DIR.mkdir(exist_ok=True)
RESULTADOS_DIR.mkdir(exist_ok=True)
ERROS_DIR.mkdir(exist_ok=True)
DOCUMENTOS_DIR.mkdir(exist_ok=True)
JSON_LOGS_DIR.mkdir(exist_ok=True)

MAX_TENTATIVAS = 3
FAILURE_THRESHOLD = 3
PAUSE_DURATION_MINUTES = 30

TIPOS_CONSULTA = {
    "cnd_federal": {"desc": "CND Federal (com Sit. Fiscal)", "sheet_name": "CND Federal"},
    "cnd_estadual": {"desc": "CND Estadual (SEFAZ)", "sheet_name": "CND Estadual"},
    "cnd_trabalhista": {"desc": "CND Trabalhista (TST)", "sheet_name": "CND Trabalhista"},
    "cnd_fgts": {"desc": "Certidão de Regularidade do FGTS (CRF)", "sheet_name": "FGTS (CRF)"},
    "simples_nacional": {"desc": "Consulta Simples Nacional", "sheet_name": "Simples Nacional"},
    "caixa_postal_ecac": {"desc": "Caixa Postal e-CAC", "sheet_name": "Caixa Postal e-CAC"}
}

# =============================================
# MÓDULO DE DADOS E ESTRUTURA (NOVA SEÇÃO)
# =============================================

# Dicionário mestre que define a estrutura de CADA relatório
COLUNA_MOLDS = {
    "cnd_federal": {
        'CNPJ': '-', 'Nome': '-', 'Situação': '-', 'Tipo': '-', 'Validade': '-', 
        'Interpretação': '-', 'PENDÊNCIAS': '-', 'Link Certidão': '-'
    },
    "cnd_estadual": {
        'CNPJ': '-', 'Nome': '-', 'Situação': '-', 'Validade': '-', 'Interpretação': '-', 
        'PENDÊNCIAS': '-', 'Link Certidão': '-'
    },
    "cnd_trabalhista": {
        'CNPJ': '-', 'Nome': '-', 'Situação': '-', 'Validade': '-', 'Interpretação': '-', 
        'PENDÊNCIAS / PROCESSOS': '-', 'Link Certidão': '-'
    },
    "cnd_fgts": {
        'CNPJ': '-', 'Nome': '-', 'Situação': '-', 'Validade Início': '-', 'Validade Fim': '-', 
        'Interpretação': '-', 'Link CRF': '-'
    },
    "simples_nacional": {
        'CNPJ': '-', 'Nome': '-', 'Situação Atual': '-', 'Interpretação': '-', 
        'Histórico de Desenquadramentos': '-', 'Data da Consulta': '-', 'Link Consulta': '-'
    }
}

# Função mestre que cria o dicionário de resultado na ordem correta
def criar_molde_resultado(tipo_consulta):
    return COLUNA_MOLDS.get(tipo_consulta, {}).copy()

# =============================================
# MÓDULO DE DESIGN E ESTILO
# =============================================
def aplicar_estilo_customizado():
    st.markdown("""
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;600&display=swap');
            @import url('https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css');
            body { zoom: 0.8; }
            :root {
                --primary-color: #1c5af9;
                --background-color: #f0f2f6;
                --secondary-background-color: #ffffff;
                --text-color: #31333F;
                --sidebar-background: #ffffff;
                --card-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
                --card-border-radius: 12px;
            }
            html, body, [class*="st-"], button { font-family: 'Poppins', sans-serif; }
            .main .block-container { padding-top: 2rem; padding-bottom: 2rem; }
            [data-testid="stSidebar"] { border-right: 1px solid #e6eaf1; }
            [data-testid="stMetric"] { background-color: var(--secondary-background-color); border: 1px solid #e6eaf1; border-radius: var(--card-border-radius); padding: 1rem; box-shadow: var(--card-shadow); }
            [data-testid="stExpander"] { background-color: var(--secondary-background-color); border-radius: var(--card-border-radius) !important; border: 1px solid #e6eaf1; box-shadow: none; }
            .stButton>button { font-weight: 600; border-radius: 8px; border: 2px solid var(--primary-color); background-color: var(--primary-color); color: white; transition: all 0.2s ease-in-out; }
            .stButton>button:hover { background-color: white; color: var(--primary-color); }
            .stButton>button:focus { background-color: white; color: var(--primary-color); box-shadow: 0 0 0 2px var(--primary-color) !important; }
            div[data-testid*="stButton"] button[kind="secondary"] { background-color: #F63366; color: white; border: 2px solid #F63366; }
            div[data-testid*="stButton"] button[kind="secondary"]:hover { background-color: white; color: #F63366; }
            div[data-testid*="stButton"] button[kind="secondary"]:focus { background-color: white; color: #F63366; box-shadow: 0 0 0 2px #F63366 !important; }
            h1 { color: var(--primary-color); font-weight: 600; border-bottom: 2px solid #e6eaf1; padding-bottom: 0.5rem; }
            .card { background-color: white; padding: 15px; border-radius: 10px; border: 1px solid #e6eaf1; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05); margin-bottom: 15px; height: 280px; display: flex; flex-direction: column; justify-content: space-between; }
            .card-title { font-weight: 600; color: var(--primary-color); font-size: 1.1em; }
            .card-cnpj { font-size: 0.9em; color: #6c757d; }
            .status-pill-container { display: flex; flex-wrap: wrap; gap: 5px; }
            .status-pill { padding: 3px 8px; border-radius: 15px; font-size: 0.75em; font-weight: 600; color: white; }
            .pill-regular { background-color: #28a745; }
            .pill-irregular { background-color: #dc3545; }
            .pill-unknown { background-color: #6c757d; }
        </style>
    """, unsafe_allow_html=True)

# =============================================
# MÓDULO DE SEGURANÇA E CERTIFICADOS
# =============================================
def init_crypto():
    if not CRYPTOGRAPHY_KEY:
        if 'crypto_error_shown' not in st.session_state:
            st.error("⚠️ **ALERTA DE SEGURANÇA:** A chave de criptografia não está configurada.")
            st.session_state.crypto_error_shown = True
        return None
    return Fernet(CRYPTOGRAPHY_KEY.encode())

cipher_suite = init_crypto()

def encrypt_password(password: str) -> bytes:
    if not cipher_suite or not password: return b''
    return cipher_suite.encrypt(password.encode())

def decrypt_password(encrypted_password: bytes) -> str:
    if not cipher_suite or not encrypted_password: return ""
    try:
        return cipher_suite.decrypt(encrypted_password).decode()
    except Exception:
        return "Erro ao descriptografar"

def get_certificate_expiry_date(pfx_data: bytes, password: str) -> datetime:
    try:
        _, certificate, _ = pkcs12.load_key_and_certificates(pfx_data, password.encode() if password else None)
        return certificate.not_valid_after_utc
    except Exception as e:
        st.error(f"Não foi possível ler o certificado: {e}")
        return None

# =============================================
# MÓDULO DE BANCO DE DADOS (COM GRUPOS)
# =============================================
def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute('CREATE TABLE IF NOT EXISTS empresas (id INTEGER PRIMARY KEY AUTOINCREMENT, cnpj TEXT UNIQUE NOT NULL, razao_social TEXT NOT NULL, cep TEXT, criado_em TEXT DEFAULT CURRENT_TIMESTAMP)')
        c.execute('CREATE TABLE IF NOT EXISTS grupos (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT UNIQUE NOT NULL, certificado_path TEXT, certificado_senha_encrypted BLOB, certificado_vencimento DATE)')
        c.execute('CREATE TABLE IF NOT EXISTS empresa_grupo (empresa_id INTEGER, grupo_id INTEGER, FOREIGN KEY(empresa_id) REFERENCES empresas(id) ON DELETE CASCADE, FOREIGN KEY(grupo_id) REFERENCES grupos(id) ON DELETE CASCADE, PRIMARY KEY (empresa_id, grupo_id))')
        c.execute('CREATE TABLE IF NOT EXISTS agendamentos (id INTEGER PRIMARY KEY AUTOINCREMENT, nome_agendamento TEXT NOT NULL, emails_notificacao TEXT NOT NULL, frequencia TEXT NOT NULL, dia_do_mes INTEGER NOT NULL, dias_antecedencia INTEGER DEFAULT 2, ativo INTEGER DEFAULT 1, criado_em TEXT DEFAULT CURRENT_TIMESTAMP, consultas_config TEXT)')
        c.execute('CREATE TABLE IF NOT EXISTS agendamento_grupo (agendamento_id INTEGER, grupo_id INTEGER, FOREIGN KEY(agendamento_id) REFERENCES agendamentos(id) ON DELETE CASCADE, FOREIGN KEY(grupo_id) REFERENCES grupos(id) ON DELETE CASCADE, PRIMARY KEY (agendamento_id, grupo_id))')
        # MODIFICADO: Adicionado config_json à tabela de tarefas
        c.execute('CREATE TABLE IF NOT EXISTS tarefas_consulta (id INTEGER PRIMARY KEY AUTOINCREMENT, agendamento_id INTEGER, empresa_id INTEGER, tipo_consulta TEXT NOT NULL, status TEXT DEFAULT \'pendente\', tentativas INTEGER DEFAULT 0, data_agendada TEXT NOT NULL, ultima_tentativa TEXT, resultado_path TEXT, detalhes_erro TEXT, ultima_situacao TEXT, execucao_avulsa_id TEXT, config_json TEXT, FOREIGN KEY(empresa_id) REFERENCES empresas(id) ON DELETE CASCADE, FOREIGN KEY(agendamento_id) REFERENCES agendamentos(id) ON DELETE CASCADE)')
        c.execute('CREATE TABLE IF NOT EXISTS cadastros_pendentes (id INTEGER PRIMARY KEY AUTOINCREMENT, cnpj TEXT UNIQUE NOT NULL, cep TEXT, status TEXT DEFAULT \'pendente\', detalhes_erro TEXT, tentativas INTEGER DEFAULT 0, ultima_tentativa DATETIME)')
        c.execute('CREATE TABLE IF NOT EXISTS circuit_breakers (tipo_consulta TEXT PRIMARY KEY, consecutive_failures INTEGER DEFAULT 0, open_until DATETIME)')
        c.execute('CREATE TABLE IF NOT EXISTS documentos_empresa (id INTEGER PRIMARY KEY AUTOINCREMENT, empresa_id INTEGER, tipo_documento TEXT NOT NULL, descricao TEXT, data_vencimento DATE, arquivo_path TEXT NOT NULL, criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(empresa_id) REFERENCES empresas(id) ON DELETE CASCADE)')
        c.execute('CREATE TABLE IF NOT EXISTS empresa_config (empresa_id INTEGER PRIMARY KEY, ecac_frequencia TEXT DEFAULT \'nunca\', FOREIGN KEY(empresa_id) REFERENCES empresas(id) ON DELETE CASCADE)')
        c.execute('CREATE TABLE IF NOT EXISTS ecac_mensagens (id INTEGER PRIMARY KEY AUTOINCREMENT, empresa_id INTEGER, id_mensagem_api TEXT UNIQUE, remetente TEXT, assunto TEXT, envio_data DATE, leitura_data DATE, conteudo_html TEXT, lida_api BOOLEAN DEFAULT 0, marcada_como_lida_usuario BOOLEAN DEFAULT 0, FOREIGN KEY(empresa_id) REFERENCES empresas(id) ON DELETE CASCADE)')
        conn.commit()

def add_empresa(cnpj, razao_social, cep):
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("INSERT INTO empresas (cnpj, razao_social, cep) VALUES (?, ?, ?)", (cnpj, razao_social, cep))
        empresa_id = c.lastrowid
        c.execute("INSERT OR IGNORE INTO empresa_config (empresa_id, ecac_frequencia) VALUES (?, 'nunca')", (empresa_id,))
        conn.commit()
        return empresa_id

def associar_empresa_a_grupos(empresa_id, grupo_ids):
    if not empresa_id or not grupo_ids: return
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        registros = [(empresa_id, grupo_id) for grupo_id in grupo_ids]
        c.executemany("INSERT OR IGNORE INTO empresa_grupo (empresa_id, grupo_id) VALUES (?, ?)", registros)
        conn.commit()

def update_empresa_grupos(grupo_id, final_member_ids):
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("DELETE FROM empresa_grupo WHERE grupo_id = ?", (grupo_id,))
        if final_member_ids:
            c.executemany("INSERT OR IGNORE INTO empresa_grupo (empresa_id, grupo_id) VALUES (?, ?)", [(emp_id, grupo_id) for emp_id in final_member_ids])
        conn.commit()

def associar_empresas_em_massa_por_cnpj(grupo_id, cnpjs_texto):
    cnpjs_limpos = [re.sub(r'[^\d]', '', cnpj) for cnpj in cnpjs_texto.splitlines() if cnpj.strip()]
    cnpjs_validos = [cnpj for cnpj in cnpjs_limpos if len(cnpj) == 14]
    associados, nao_encontrados = [], []
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        for cnpj in cnpjs_validos:
            c.execute("SELECT id FROM empresas WHERE cnpj LIKE ?", (f'%{cnpj}%',))
            empresa_row = c.fetchone()
            if empresa_row:
                empresa_id = empresa_row[0]
                try:
                    c.execute("INSERT OR IGNORE INTO empresa_grupo (empresa_id, grupo_id) VALUES (?, ?)", (empresa_id, grupo_id))
                    associados.append(cnpj)
                except sqlite3.IntegrityError: pass
            else:
                nao_encontrados.append(cnpj)
        conn.commit()
    return associados, nao_encontrados

def get_empresas_do_grupo(grupo_id):
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("SELECT empresa_id FROM empresa_grupo WHERE grupo_id=?", (grupo_id,))
        return {row[0] for row in c.fetchall()}

def update_grupo_certificado(grupo_id, cert_path, encrypted_pass, expiry_date_str):
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("SELECT certificado_path FROM grupos WHERE id = ?", (grupo_id,))
        old_path_row = c.fetchone()
        old_path = old_path_row[0] if old_path_row else None
        c.execute("UPDATE grupos SET certificado_path=?, certificado_senha_encrypted=?, certificado_vencimento=? WHERE id=?", (cert_path, encrypted_pass, expiry_date_str, grupo_id))
        conn.commit()
        if old_path and old_path != cert_path and os.path.exists(old_path):
            try: os.remove(old_path)
            except OSError as e: print(f"ERRO: Não foi possível remover o certificado antigo '{old_path}': {e}")

def get_empresas():
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        query = "SELECT e.*, ec.ecac_frequencia FROM empresas e LEFT JOIN empresa_config ec ON e.id = ec.empresa_id ORDER BY e.razao_social"
        rows = conn.execute(query).fetchall()
        return [dict(row) for row in rows]

def delete_empresa(empresa_id):
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("DELETE FROM empresas WHERE id=?", (empresa_id,))

def get_grupos():
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute("SELECT g.id, g.nome, g.certificado_vencimento, g.certificado_path, COUNT(eg.empresa_id) as total_empresas FROM grupos g LEFT JOIN empresa_grupo eg ON g.id = eg.grupo_id GROUP BY g.id, g.nome ORDER BY g.nome").fetchall()

def add_grupo(nome):
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("INSERT INTO grupos (nome) VALUES (?)", (nome,))

def delete_grupo(grupo_id):
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("SELECT certificado_path FROM grupos WHERE id=?", (grupo_id,))
        result = c.fetchone()
        if result and result[0] and os.path.exists(result[0]):
            try: os.remove(result[0])
            except OSError: pass
        c.execute("DELETE FROM grupos WHERE id=?", (grupo_id,))
        conn.commit()

def get_agendamentos():
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute("SELECT * FROM agendamentos ORDER BY nome_agendamento").fetchall()

def get_grupos_do_agendamento(agendamento_id):
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("SELECT grupo_id FROM agendamento_grupo WHERE agendamento_id=?", (agendamento_id,))
        return {row[0] for row in c.fetchall()}

def toggle_agendamento_ativo(agendamento_id, status):
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("UPDATE agendamentos SET ativo = ? WHERE id = ?", (status, agendamento_id))

def delete_agendamento(agendamento_id):
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("DELETE FROM agendamentos WHERE id=?", (agendamento_id,))
        conn.execute("DELETE FROM agendamento_grupo WHERE agendamento_id=?", (agendamento_id,))

def update_agendamento(agendamento_id, nome, emails, dia, config, grupo_ids):
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("UPDATE agendamentos SET nome_agendamento=?, emails_notificacao=?, dia_do_mes=?, consultas_config=? WHERE id=?", (nome, emails, dia, json.dumps(config), agendamento_id))
        c.execute("DELETE FROM agendamento_grupo WHERE agendamento_id=?", (agendamento_id,))
        if grupo_ids:
            c.executemany("INSERT INTO agendamento_grupo (agendamento_id, grupo_id) VALUES (?, ?)", [(agendamento_id, g_id) for g_id in grupo_ids])
        conn.commit()

def limpar_historico_tarefas():
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("DELETE FROM tarefas_consulta")
    st.success("Histórico de tarefas de consulta foi limpo com sucesso!")
    time.sleep(2)

def get_dossie_data(empresa_id):
    dossie = {'info': None, 'resultados': {}}
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        dossie['info'] = conn.execute("SELECT * FROM empresas WHERE id = ?", (empresa_id,)).fetchone()
        if not dossie['info']: return None
        for tipo, data in TIPOS_CONSULTA.items():
            if tipo == 'caixa_postal_ecac': continue
            tarefa = conn.execute("SELECT * FROM tarefas_consulta WHERE empresa_id = ? AND tipo_consulta = ? AND status IN ('sucesso', 'concluido') ORDER BY id DESC LIMIT 1", (empresa_id, tipo)).fetchone()
            if tarefa and tarefa['resultado_path'] and os.path.exists(tarefa['resultado_path']):
                try:
                    with open(tarefa['resultado_path'], 'r', encoding='utf-8') as f:
                        dossie['resultados'][tipo] = json.load(f)
                except Exception:
                    dossie['resultados'][tipo] = {"Erro": "Falha ao ler o arquivo de resultado."}
            else:
                dossie['resultados'][tipo] = None
    return dossie

def add_documento(empresa_id, tipo_documento, descricao, data_vencimento, arquivo_path):
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute(
            "INSERT INTO documentos_empresa (empresa_id, tipo_documento, descricao, data_vencimento, arquivo_path) VALUES (?, ?, ?, ?, ?)",
            (empresa_id, tipo_documento, descricao, data_vencimento, arquivo_path)
        )

def get_documentos_da_empresa(empresa_id):
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute("SELECT * FROM documentos_empresa WHERE empresa_id = ? ORDER BY data_vencimento DESC", (empresa_id,)).fetchall()

def delete_documento(documento_id):
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("SELECT arquivo_path FROM documentos_empresa WHERE id=?", (documento_id,))
        result = c.fetchone()
        if result and result[0] and os.path.exists(result[0]):
            try:
                os.remove(result[0])
            except OSError as e:
                print(f"ERRO: Não foi possível remover o arquivo de documento '{result[0]}': {e}")
        c.execute("DELETE FROM documentos_empresa WHERE id=?", (documento_id,))

def get_documentos_vencendo():
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        hoje = datetime.now().date()
        data_limite = hoje + timedelta(days=60)
        return conn.execute("""
            SELECT d.tipo_documento, d.data_vencimento, e.razao_social
            FROM documentos_empresa d
            JOIN empresas e ON d.empresa_id = e.id
            WHERE d.data_vencimento BETWEEN ? AND ?
            ORDER BY d.data_vencimento ASC
        """, (hoje.strftime('%Y-%m-%d'), data_limite.strftime('%Y-%m-%d'))).fetchall()

def get_empresa_config(empresa_id):
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        config = conn.execute("SELECT ecac_frequencia FROM empresa_config WHERE empresa_id = ?", (empresa_id,)).fetchone()
        if config:
            return config
        return {'ecac_frequencia': 'nunca'}

def update_empresa_config(empresa_id, frequencia):
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("INSERT OR REPLACE INTO empresa_config (empresa_id, ecac_frequencia) VALUES (?, ?)", (empresa_id, frequencia))


def resetar_frequencias_para_nunca():
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("UPDATE empresa_config SET ecac_frequencia = 'nunca'")
    st.success("Tudo pronto! Todas as frequências foram redefinidas para 'nunca'.")
    time.sleep(2)


def get_caixa_postal_nao_lidas(empresa_id=None):
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        query = """
            SELECT m.*, e.razao_social
            FROM ecac_mensagens m
            JOIN empresas e ON m.empresa_id = e.id
            WHERE m.marcada_como_lida_usuario = 0
        """
        params = []
        if empresa_id:
            query += " AND m.empresa_id = ?"
            params.append(empresa_id)
        
        query += " ORDER BY m.envio_data DESC, m.id DESC"
        return conn.execute(query, params).fetchall()
        
def get_caixa_postal_todas(empresa_id):
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute("SELECT * FROM ecac_mensagens WHERE empresa_id = ? ORDER BY envio_data DESC, id DESC", (empresa_id,)).fetchall()

def marcar_mensagem_como_lida(mensagem_id):
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("UPDATE ecac_mensagens SET marcada_como_lida_usuario = 1 WHERE id = ?", (mensagem_id,))

# =============================================
# FUNÇÕES AUXILIARES E DE CONSULTA
# =============================================
def limpar_e_formatar_cnpj(cnpj):
    if pd.isna(cnpj) or str(cnpj).strip().lower() in ['', 'nan', 'nat', 'none']: return None
    if isinstance(cnpj, float): cnpj = '{:.0f}'.format(cnpj)
    else: cnpj = str(cnpj).strip()
    cnpj_limpo = re.sub(r"[^\d]", "", cnpj)
    if len(cnpj_limpo) != 14: return None
    return f"{cnpj_limpo[:2]}.{cnpj_limpo[2:5]}.{cnpj_limpo[5:8]}/{cnpj_limpo[8:12]}-{cnpj_limpo[12:]}"

def consultar_api_infosimples(endpoint_url, payload):
    if not INFOSIMPLES_TOKEN: raise ValueError("Token da InfoSimples não configurado")
    payload['token'] = INFOSIMPLES_TOKEN
    payload.setdefault('timeout', 400)
    try:
        response = requests.post(endpoint_url, data=payload, timeout=payload['timeout'] + 10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        raise ConnectionError(f"Erro de rede ao contatar API: {e}")
    except json.JSONDecodeError:
        raise ValueError(f"Resposta inválida (não é JSON) da API: {response.text[:200]}")

def consultar_cnpja(cnpj):
    if not CNPJA_TOKEN: return None, "Token do CNPJà não configurado."
    headers = {"Authorization": CNPJA_TOKEN}
    try:
        cnpj_limpo = re.sub(r'[^\d]', '', str(cnpj))
        response = requests.get(f"https://api.cnpja.com/office/{cnpj_limpo}", headers=headers, timeout=20)
        if response.status_code == 200:
            data = response.json()
            razao_social = data.get("company", {}).get("name")
            return (razao_social, None) if razao_social else (None, "API não retornou a razão social.")
        elif response.status_code == 429:
             return None, "quota"
        else:
            return None, f"Erro na API CNPJà: Status {response.status_code}"
    except requests.exceptions.RequestException as e:
        return None, f"Erro de conexão com a API CNPJà: {e}"

# =============================================
# LÓGICA DO WORKER (PROCESSAMENTO DE TAREFAS)
# =============================================

# NOVO: Função para análise detalhada de pendências em MG
def _consultar_pendencias_detalhadas_mg(cnpj_empresa):
    """
    Consulta os endpoints de CADIN e Parcelamentos da SEFAZ-MG para detalhar pendências.
    """
    pendencias_encontradas = []

    # 1. Consulta ao CADIN-MG
    try:
        payload_cadin = {"cnpj": cnpj_empresa}
        api_cadin = consultar_api_infosimples("https://api.infosimples.com/api/v2/consultas/sefaz/mg/cadin", payload_cadin)
        if api_cadin.get('code') == 200 and api_cadin.get('data'):
            if api_cadin['data'][0].get('consta_pendencia'):
                msg = api_cadin['data'][0].get('mensagem', 'Inscrição no CADIN-MG confirmada.')
                pendencias_encontradas.append(f"CADIN-MG: {msg}")
    except Exception as e:
        pendencias_encontradas.append(f"CADIN-MG: Falha ao consultar ({e})")

    # 2. Consulta de Parcelamentos
    try:
        payload_parc = {"cnpj": cnpj_empresa}
        api_parc = consultar_api_infosimples("https://api.infosimples.com/api/v2/consultas/sefaz/mg/parcelamento", payload_parc)
        if api_parc.get('code') == 200 and api_parc.get('data'):
            parcelamentos = api_parc['data'][0].get('detalhes_parcelas', [])
            parcelamentos_irregulares = []
            for p in parcelamentos:
                sit = p.get('situacao_parcelamento', '').upper()
                if sit in ["INADIMPLENTE", "RESCINDIDO", "CANCELADO", "DESISTENTE"]:
                    parcelamentos_irregulares.append(f"Nº {p.get('numero_parcelamento')} ({p.get('tipo_tributo', 'N/A')}) - Situação: {p.get('situacao_parcelamento')}")
            if parcelamentos_irregulares:
                pendencias_encontradas.append(f"Parcelamentos Irregulares: {'; '.join(parcelamentos_irregulares)}")

    except Exception as e:
        pendencias_encontradas.append(f"Parcelamentos: Falha ao consultar ({e})")

    # 3. Formata a string final
    if not pendencias_encontradas:
        return "Análise Detalhada: Nenhuma pendência encontrada no CADIN ou em Parcelamentos. A irregularidade pode ser de outra natureza. Verificação manual recomendada."
    else:
        return "Análise Detalhada: " + " | ".join(pendencias_encontradas)


def formatar_pendencias(pendencias):
    if not pendencias: return "-"
    textos = ['; '.join([f"{k.replace('_', ' ').capitalize()}: {v}" for k, v in p.items() if v]) if isinstance(p, dict) else str(p) for p in pendencias]
    return "; ".join(textos)

def formatar_pendencias_detalhado(titulo, pendencias):
    if not pendencias: return ""
    textos_finais = [f"**{titulo}:**"]
    for p in pendencias:
        if not isinstance(p, dict):
            textos_finais.append(f"  - {str(p)}")
            continue
        detalhes = '; '.join([f"{k.replace('_', ' ').capitalize()}: {v}" for k, v in p.items()])
        textos_finais.append(f"  - {detalhes}")
    return "\n".join(textos_finais)

def consultar_situacao_fiscal(empresa):
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        grupos_da_empresa = conn.execute("SELECT grupo_id FROM empresa_grupo WHERE empresa_id = ?", (empresa['empresa_id'],)).fetchall()
        grupo_ids = [g['grupo_id'] for g in grupos_da_empresa]
        if not grupo_ids: return "Procuração não encontrada", None, None
        placeholders = ','.join('?' for _ in grupo_ids)
        grupos_com_cert = conn.execute(f"SELECT * FROM grupos WHERE id IN ({placeholders}) AND certificado_path IS NOT NULL", grupo_ids).fetchall()

    if not grupos_com_cert: return "Procuração não encontrada", None, None
    procuracao_grupo = grupos_com_cert[0]
    
    try:
        with open(procuracao_grupo['certificado_path'], "rb") as f: cert_data = f.read()
    except FileNotFoundError:
        return f"Arquivo do certificado não encontrado para o grupo '{procuracao_grupo['nome']}'", None, None
        
    senha_decrypted = decrypt_password(procuracao_grupo['certificado_senha_encrypted'])
    if "Erro" in senha_decrypted: return "Erro ao descriptografar a senha da procuração", None, None

    payload = {
        "pkcs12_cert": aes256.encrypt(base64.b64encode(cert_data).decode(), INFOSIMPLES_CRYPTO_KEY),
        "pkcs12_pass": aes256.encrypt(senha_decrypted, INFOSIMPLES_CRYPTO_KEY),
        "perfil_procurador_cnpj": re.sub(r'[^\d]', '', empresa['cnpj']),
    }
    
    response = consultar_api_infosimples('https://api.infosimples.com/api/v2/consultas/ecac/situacao-fiscal', payload)
    
    if response.get('code') == 200 and response.get('data'):
        pendencias_rf = response['data'][0].get('pendencias_receita_federal', [])
        pendencias_pgfn = response['data'][0].get('pendencias_procuradoria_geral', [])
        
        texto_rf = formatar_pendencias_detalhado("Pendências na Receita Federal (RFB)", pendencias_rf)
        texto_pgfn = formatar_pendencias_detalhado("Pendências na Procuradoria-Geral (PGFN)", pendencias_pgfn)
        
        pendencias_texto_final = "\n\n".join(filter(None, [texto_rf, texto_pgfn])).strip()
        if not pendencias_texto_final: pendencias_texto_final = "Nenhuma pendência encontrada, porém a certidão é positiva. Verificar manualmente no e-CAC."
        link = response['site_receipts'][0] if response.get('site_receipts') else None
        return pendencias_texto_final, link, response
    else:
        return "; ".join(response.get('errors', ['Erro desconhecido'])), None, response


# --- FUNÇÕES DE TAREFA REESCRITAS PARA USAR O MOLDE ---

# MODIFICADO: Função da CND Estadual agora verifica a configuração para análise detalhada
def executar_tarefa_cnd_estadual(tarefa, agendamento):
    empresa = tarefa # O objeto 'tarefa' já contém todos os dados da empresa
    resultado_dict = criar_molde_resultado("cnd_estadual")
    resultado_dict['CNPJ'] = limpar_e_formatar_cnpj(empresa['cnpj'])

    nome, _ = consultar_cnpja(resultado_dict['CNPJ'])
    resultado_dict['Nome'] = nome or empresa['razao_social']

    # Validação do CEP
    cep_da_empresa = empresa['cep']
    if not cep_da_empresa or not str(cep_da_empresa).strip():
        situacao_simples = "IRREGULAR"
        resultado_dict['Situação'] = "FALHA (DADOS)"
        resultado_dict['Interpretação'] = "❌ Falha: O CEP da empresa não está cadastrado no sistema."
        resultado_dict['PENDÊNCIAS'] = "Ação necessária: Atualize o cadastro da empresa com o CEP correto."
        return resultado_dict, situacao_simples

    payload = {"cnpj": empresa['cnpj'], "cep": str(cep_da_empresa).strip()}

    try:
        resultado_api = consultar_api_infosimples(
            "https://api.infosimples.com/api/v2/consultas/sefaz/mg/certidao-debitos", payload)

        if resultado_api.get("code") == 620 and not (resultado_api.get("site_receipts") or [None])[0]:
            time.sleep(10)
            resultado_api = consultar_api_infosimples(
                "https://api.infosimples.com/api/v2/consultas/sefaz/mg/certidao-debitos", payload)

        dados = (resultado_api.get("data") or [{}])[0]
        link_certidao = (resultado_api.get("site_receipts") or [None])[0]

        certidao_negativa_flag = dados.get("certidao_negativa", False)
        conseguiu_emitir_flag = dados.get("conseguiu_emitir_certidao_negativa", False)

        if certidao_negativa_flag is True or conseguiu_emitir_flag is True:
            situacao_simples = "REGULAR"
            resultado_dict['Situação'] = "REGULAR"
            resultado_dict['Interpretação'] = "✅ Regular - Certidão Negativa Emitida"
            resultado_dict['Validade'] = dados.get('validade_data', '-')
            resultado_dict['Link Certidão'] = link_certidao
        else:
            situacao_simples = "IRREGULAR"
            resultado_dict['Situação'] = "IRREGULAR"
            pendencias = dados.get('debitos', [])
            api_errors = "; ".join(resultado_api.get('errors', []))
            situacao_api = dados.get('situacao', 'Não foi possível emitir a certidão.')

            if pendencias:
                resultado_dict['Interpretação'] = "❌ Irregular (com pendências detalhadas)"
                resultado_dict['PENDÊNCIAS'] = formatar_pendencias(pendencias)
            else:
                mensagem_final = f"❌ Irregular - {situacao_api}"
                if api_errors:
                    mensagem_final += f" | Detalhe API: {api_errors}"
                resultado_dict['Interpretação'] = mensagem_final
                resultado_dict['PENDÊNCIAS'] = "Nenhuma pendência detalhada retornada pela consulta principal."

            # ===== NOVA LÓGICA DE ANÁLISE DETALHADA =====
            config = json.loads(tarefa.get('config_json') or '{}')
            if config.get('cnd_estadual_detalhada', False):
                print(f"INFO: CND Estadual irregular para {empresa['cnpj']}. Iniciando análise detalhada.")
                pendencias_detalhadas_str = _consultar_pendencias_detalhadas_mg(empresa['cnpj'])
                
                pendencias_atuais = resultado_dict.get('PENDÊNCIAS', '')
                if pendencias_atuais and "Nenhuma pendência detalhada" not in pendencias_atuais:
                     resultado_dict['PENDÊNCIAS'] = f"{pendencias_detalhadas_str}\n\n[Pendência Original: {pendencias_atuais}]"
                else:
                     resultado_dict['PENDÊNCIAS'] = pendencias_detalhadas_str
            # ===== FIM DA NOVA LÓGICA =====

            if link_certidao:
                resultado_dict['Link Certidão'] = link_certidao

    except Exception as e:
        print(f"ERRO CRÍTICO na consulta estadual para {empresa['cnpj']}: {e}")
        traceback.print_exc()
        situacao_simples = "IRREGULAR"
        resultado_dict['Situação'] = "FALHA"
        resultado_dict['Interpretação'] = f"❌ Falha na execução da consulta: {str(e)}"

    return resultado_dict, situacao_simples

def executar_tarefa_cnd_federal(tarefa, agendamento):
    empresa = tarefa
    resultado_dict = criar_molde_resultado("cnd_federal")
    resultado_dict['CNPJ'] = limpar_e_formatar_cnpj(empresa['cnpj'])
    nome, _ = consultar_cnpja(resultado_dict['CNPJ'])
    resultado_dict['Nome'] = nome or empresa['razao_social']

    if re.sub(r'[^\d]', '', empresa['cnpj'])[8:12] != '0001':
        resultado_dict['Situação'] = "CONSULTAR MATRIZ"
        resultado_dict['Tipo'] = "N/A (Filial)"
        resultado_dict['Interpretação'] = "⚠️ Deve consultar matriz"
        return resultado_dict, 'REGULAR'

    try:
        resultado_api = consultar_api_infosimples("https://api.infosimples.com/api/v2/consultas/receita-federal/pgfn/2via", {"cnpj": empresa['cnpj']})
        if resultado_api.get("code") not in [200, 612, 620]:
            raise ValueError("Consulta inicial falhou, tentando nova.")
    except Exception:
        resultado_api = consultar_api_infosimples("https://api.infosimples.com/api/v2/consultas/receita-federal/pgfn/nova", {"cnpj": empresa['cnpj']})
    
    dados = (resultado_api.get("data") or [{}])[0]
    tipo_certidao = dados.get("tipo") or ""
    
    resultado_dict['Tipo'] = tipo_certidao
    resultado_dict['Validade'] = dados.get("validade", "-")
    resultado_dict['Link Certidão'] = (resultado_api.get("site_receipts") or ["-"])[0]

    if "Negativa" in tipo_certidao:
        situacao_simples, resultado_dict['Situação'], resultado_dict['Interpretação'] = "REGULAR", "REGULAR", "✅ Negativa"
    elif "Positiva com efeitos de negativa" in tipo_certidao:
        situacao_simples, resultado_dict['Situação'], resultado_dict['Interpretação'] = "REGULAR", "REGULAR", "⚠️ Positiva c/ Efeito de Negativa"
    else:
        situacao_simples, resultado_dict['Situação'], resultado_dict['Interpretação'] = "IRREGULAR", "IRREGULAR", "❌ Positiva"
        pendencias_texto, link_situacao, _ = consultar_situacao_fiscal(empresa)
        resultado_dict["PENDÊNCIAS"] = pendencias_texto
        if link_situacao: resultado_dict["Link Certidão"] = link_situacao
            
    return resultado_dict, situacao_simples

def executar_tarefa_cnd_trabalhista(tarefa, agendamento):
    empresa = tarefa
    resultado_dict = criar_molde_resultado("cnd_trabalhista")
    resultado_dict['CNPJ'] = limpar_e_formatar_cnpj(empresa['cnpj'])
    nome, _ = consultar_cnpja(resultado_dict['CNPJ'])
    resultado_dict['Nome'] = nome or empresa['razao_social']

    resultado_api = consultar_api_infosimples("https://api.infosimples.com/api/v2/consultas/tribunal/tst/cndt", {"cnpj": empresa['cnpj']})
    dados = (resultado_api.get("data") or [{}])[0]
    conseguiu_emitir = dados.get("conseguiu_emitir_certidao_negativa", False)

    resultado_dict['Validade'] = dados.get("validade_data", "-")
    resultado_dict['Link Certidão'] = (resultado_api.get("site_receipts") or ["-"])[0]

    if conseguiu_emitir:
        situacao_simples = "REGULAR"
        resultado_dict['Situação'] = "REGULAR"
        if "positiva com efeito de negativa" in (dados.get("situacao") or "").lower():
             resultado_dict['Interpretação'] = "⚠️ Regular (Positiva com Efeito de Negativa)"
        else:
             resultado_dict['Interpretação'] = "✅ Regular (Certidão Negativa)"
    else:
        situacao_simples = "IRREGULAR"
        resultado_dict['Situação'] = "IRREGULAR"
        resultado_dict['Interpretação'] = "❌ Irregular (Consta no BNDT)"
        processos = dados.get("processos_encontrados", [])
        if processos:
            resultado_dict['PENDÊNCIAS / PROCESSOS'] = "\n".join([f"- {proc}" for proc in processos])
    
    return resultado_dict, situacao_simples

def executar_tarefa_cnd_fgts(tarefa, agendamento):
    empresa = tarefa
    resultado_dict = criar_molde_resultado("cnd_fgts")
    resultado_dict['CNPJ'] = limpar_e_formatar_cnpj(empresa['cnpj'])
    nome, _ = consultar_cnpja(resultado_dict['CNPJ'])
    resultado_dict['Nome'] = nome or empresa['razao_social']

    resultado_api = consultar_api_infosimples("https://api.infosimples.com/api/v2/consultas/caixa/regularidade", {"cnpj": empresa['cnpj']})
    dados = (resultado_api.get("data") or [{}])[0]
    
    if resultado_api.get("code") == 200 and (dados.get('situacao') or '').upper() == 'REGULAR':
        situacao_simples = "REGULAR"
        resultado_dict['Situação'] = "REGULAR"
        resultado_dict['Interpretação'] = "✅ Regular"
    else:
        situacao_simples = "IRREGULAR"
        resultado_dict['Situação'] = "IRREGULAR"
        resultado_dict['Interpretação'] = "❌ Irregular"

    resultado_dict['Validade Início'] = dados.get("validade_inicio_data", "-")
    resultado_dict['Validade Fim'] = dados.get("validade_fim_data", "-")
    resultado_dict['Link CRF'] = (resultado_api.get("site_receipts") or ["-"])[0]
    
    return resultado_dict, situacao_simples

def executar_tarefa_simples_nacional(tarefa, agendamento):
    empresa = tarefa
    resultado_dict = criar_molde_resultado("simples_nacional")
    resultado_dict['CNPJ'] = limpar_e_formatar_cnpj(empresa['cnpj'])
    nome, _ = consultar_cnpja(resultado_dict['CNPJ'])
    resultado_dict['Nome'] = nome or empresa['razao_social']

    resultado_api = consultar_api_infosimples("https://api.infosimples.com/api/v2/consultas/receita-federal/simples", {"cnpj": empresa['cnpj']})
    dados = (resultado_api.get("data") or [{}])[0]
    
    situacao_api = dados.get('simples_nacional_situacao', 'Não Informado')
    eventos_futuros = dados.get('simples_nacional_eventos_futuros', [])
    
    resultado_dict['Situação Atual'] = situacao_api
    resultado_dict['Data da Consulta'] = dados.get("consulta_datahora", "-")
    resultado_dict['Link Consulta'] = (resultado_api.get("site_receipts") or ["-"])[0]
    
    if "Optante pelo Simples Nacional" in situacao_api and not eventos_futuros:
        situacao_simples = "REGULAR"
        resultado_dict['Interpretação'] = "✅ Optante e Regular"
    elif eventos_futuros:
        situacao_simples = "IRREGULAR"
        primeiro_evento = eventos_futuros[0].get('detalhamento', 'Data não especificada')
        match = re.search(r'(\d{2}/\d{2}/\d{4})', primeiro_evento)
        data_exclusao = match.group(1) if match else ''
        resultado_dict['Interpretação'] = f"⚠️ TERMO DE EXCLUSÃO AGENDADO PARA {data_exclusao}!"
    else:
        situacao_simples = "REGULAR" 
        resultado_dict['Interpretação'] = f"ℹ️ {situacao_api}"

    historico_sn = dados.get('simples_nacional_periodos_anteriores', [])
    historico_simei = dados.get('simei_periodos_anteriores', [])
    historico_textos = [f"Simples Nacional: {ev.get('detalhamento', 'N/A')}" for ev in historico_sn] + [f"SIMEI: {ev.get('detalhamento', 'N/A')}" for ev in historico_simei]
    resultado_dict['Histórico de Desenquadramentos'] = "; ".join(historico_textos) if historico_textos else "-"
    
    return resultado_dict, situacao_simples


def executar_tarefa_caixa_postal_ecac(tarefa, agendamento):
    empresa = tarefa
    print(f"[{datetime.now()}] INFO: Iniciando verificação da Caixa Postal para {empresa['cnpj']}")
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        grupos_da_empresa = conn.execute("SELECT grupo_id FROM empresa_grupo WHERE empresa_id = ?", (empresa['empresa_id'],)).fetchall()
        grupo_ids = [g['grupo_id'] for g in grupos_da_empresa]
        if not grupo_ids:
            raise ValueError(f"Empresa ID {empresa['empresa_id']} não pertence a nenhum grupo.")
        
        placeholders = ','.join('?' for _ in grupo_ids)
        grupos_com_cert = conn.execute(f"SELECT * FROM grupos WHERE id IN ({placeholders}) AND certificado_path IS NOT NULL", grupo_ids).fetchall()

    if not grupos_com_cert:
        raise ValueError("Nenhum grupo com certificado encontrado para a empresa.")
    
    procuracao_grupo = grupos_com_cert[0]
    
    try:
        with open(procuracao_grupo['certificado_path'], "rb") as f:
            cert_data = f.read()
    except FileNotFoundError:
        raise ValueError(f"Arquivo do certificado não encontrado: {procuracao_grupo['certificado_path']}")
        
    senha_decrypted = decrypt_password(procuracao_grupo['certificado_senha_encrypted'])
    if not senha_decrypted or "Erro" in senha_decrypted:
        raise ValueError("Erro ao descriptografar a senha da procuração.")

    if not INFOSIMPLES_CRYPTO_KEY:
        raise ValueError("Chave de criptografia da InfoSimples não configurada.")
        
    payload = {
        "pkcs12_cert": aes256.encrypt(base64.b64encode(cert_data).decode(), INFOSIMPLES_CRYPTO_KEY),
        "pkcs12_pass": aes256.encrypt(senha_decrypted, INFOSIMPLES_CRYPTO_KEY),
        "perfil_procurador_cnpj": re.sub(r'[^\d]', '', empresa['cnpj']),
        "ignora_lidas": "1"
    }
    
    response = consultar_api_infosimples('https://api.infosimples.com/api/v2/consultas/ecac/caixa-postal', payload)
    
    novas_mensagens_count = 0
    if response.get('code') == 200 and response.get('data'):
        mensagens = response['data'][0].get('mensagens', [])
        novas_mensagens_count = len(mensagens)
        
        if novas_mensagens_count > 0:
            with sqlite3.connect(DB_FILE) as conn:
                c = conn.cursor()
                for msg in mensagens:
                    try:
                        envio_dt = datetime.strptime(msg.get('envio_data'), '%d/%m/%Y').strftime('%Y-%m-%d')
                    except (ValueError, TypeError):
                        envio_dt = None
                    
                    try:
                        leitura_dt = datetime.strptime(msg.get('leitura_data'), '%d/%m/%Y').strftime('%Y-%m-%d')
                    except (ValueError, TypeError):
                        leitura_dt = None

                    c.execute("""
                        INSERT OR IGNORE INTO ecac_mensagens (
                            empresa_id, id_mensagem_api, remetente, assunto, envio_data, leitura_data, 
                            conteudo_html, lida_api
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        empresa['empresa_id'],
                        msg.get('id_mensagem'),
                        msg.get('remetente'),
                        msg.get('assunto'),
                        envio_dt,
                        leitura_dt,
                        msg.get('conteudo_html'),
                        msg.get('lida', 'false').lower() == 'true'
                    ))
                conn.commit()
    
    resultado_dict = {"novas_mensagens_encontradas": novas_mensagens_count}
    situacao_simples = 'IRREGULAR' if novas_mensagens_count > 0 else 'REGULAR'
    return resultado_dict, situacao_simples


# =============================================
# MÓDULOS DE AGENDAMENTO (SCHEDULER JOBS)
# =============================================
def master_scheduler_job():
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute("SELECT id, dia_do_mes, dias_antecedencia, consultas_config FROM agendamentos WHERE ativo = 1")
        agendamentos = c.fetchall()
        hoje = datetime.now()
        for agend_id, dia_do_mes, antecendencia, consultas_config_json in agendamentos:
            try:
                data_alvo = hoje.replace(day=dia_do_mes)
            except ValueError:
                proximo_mes = hoje.replace(day=28) + timedelta(days=4)
                data_alvo = proximo_mes - timedelta(days=proximo_mes.day)
            data_inicio_processamento = data_alvo - timedelta(days=antecendencia)
            if hoje.date() >= data_inicio_processamento.date():
                c.execute("SELECT grupo_id FROM agendamento_grupo WHERE agendamento_id = ?", (agend_id,))
                grupo_ids = [row[0] for row in c.fetchall()]
                if not grupo_ids: continue
                placeholders = ','.join('?' for _ in grupo_ids)
                c.execute(f"SELECT DISTINCT empresa_id FROM empresa_grupo WHERE grupo_id IN ({placeholders})", grupo_ids)
                empresas_ids = [row[0] for row in c.fetchall()]
                consultas_config = json.loads(consultas_config_json or '{}')
                for emp_id in empresas_ids:
                    for tipo_consulta, ativada in consultas_config.items():
                        if ativada and tipo_consulta != 'caixa_postal_ecac' and tipo_consulta != 'cnd_estadual_detalhada':
                            c.execute("SELECT id FROM tarefas_consulta WHERE empresa_id=? AND tipo_consulta=? AND strftime('%Y-%m', data_agendada) = ?", (emp_id, tipo_consulta, hoje.strftime('%Y-%m')))
                            if not c.fetchone():
                                # MODIFICADO: Passa a configuração completa do agendamento para a tarefa
                                c.execute("INSERT INTO tarefas_consulta (agendamento_id, empresa_id, tipo_consulta, data_agendada, config_json) VALUES (?, ?, ?, ?, ?)", 
                                          (agend_id, emp_id, tipo_consulta, data_alvo.strftime('%Y-%m-%d'), consultas_config_json))
        conn.commit()

def ecac_scheduler_job():
    print(f"[{datetime.now()}] INFO: Rodando agendador da Caixa Postal e-CAC...")
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        empresas = conn.execute("SELECT empresa_id, ecac_frequencia FROM empresa_config").fetchall()
        
        for emp_config in empresas:
            empresa_id = emp_config['empresa_id']
            frequencia = emp_config['ecac_frequencia']
            
            if frequencia == 'nunca':
                continue

            pertence_a_grupo = conn.execute("SELECT 1 FROM empresa_grupo WHERE empresa_id = ?", (empresa_id,)).fetchone()
            if not pertence_a_grupo:
                continue

            last_run_str = conn.execute("""
                SELECT MAX(ultima_tentativa) FROM tarefas_consulta 
                WHERE empresa_id = ? AND tipo_consulta = 'caixa_postal_ecac' AND status IN ('sucesso', 'concluido')
            """, (empresa_id,)).fetchone()[0]

            run_needed = False
            if not last_run_str:
                run_needed = True
            else:
                last_run_dt = datetime.strptime(last_run_str, '%Y-%m-%d %H:%M:%S')
                now = datetime.now()
                delta = now - last_run_dt
                
                if frequencia == 'diaria' and delta.days >= 1: run_needed = True
                elif frequencia == 'a_cada_2_dias' and delta.days >= 2: run_needed = True
                elif frequencia == 'semanal' and delta.days >= 7: run_needed = True
                elif frequencia == 'quinzenal' and delta.days >= 15: run_needed = True
                elif frequencia == 'mensal' and delta.days >= 30: run_needed = True
            
            if run_needed:
                pendente = conn.execute("""
                    SELECT id FROM tarefas_consulta
                    WHERE empresa_id = ? AND tipo_consulta = 'caixa_postal_ecac' AND status = 'pendente'
                """, (empresa_id,)).fetchone()
                
                if not pendente:
                    print(f"[{datetime.now()}] INFO: Enfileirando tarefa de Caixa Postal para empresa ID {empresa_id}")
                    conn.execute("""
                        INSERT INTO tarefas_consulta (empresa_id, tipo_consulta, data_agendada) 
                        VALUES (?, 'caixa_postal_ecac', ?)
                    """, (empresa_id, datetime.now().strftime('%Y-%m-%d')))
                    conn.commit()

def consulta_worker_job():
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        # MODIFICADO: Seleciona t.* para incluir a nova coluna config_json
        tarefa = conn.execute("""
            SELECT t.*, e.cnpj, e.razao_social, e.cep, e.id as empresa_id
            FROM tarefas_consulta t 
            JOIN empresas e ON t.empresa_id = e.id
            WHERE t.status = 'pendente' OR (t.status = 'erro' AND datetime('now', '-5 minutes') > datetime(t.ultima_tentativa))
            ORDER BY t.id ASC
            LIMIT 1
        """).fetchone()

    if not tarefa: return
    
    tarefa_id = tarefa['id']
    tipo_consulta = tarefa['tipo_consulta']

    with sqlite3.connect(DB_FILE) as conn:
        breaker = conn.execute("SELECT open_until FROM circuit_breakers WHERE tipo_consulta = ? AND open_until > datetime('now', 'localtime')", (tipo_consulta,)).fetchone()
        if breaker:
            print(f"[{datetime.now()}] INFO: Disjuntor para '{tipo_consulta}' está aberto. Pulando tarefa.")
            return

    try:
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute("UPDATE tarefas_consulta SET status='processando', ultima_tentativa=datetime('now', 'localtime') WHERE id=?", (tarefa_id,))
        
        # DICIONÁRIO DE FUNÇÕES ATUALIZADO
        funcoes_de_tarefa = { 
            "cnd_estadual": executar_tarefa_cnd_estadual, 
            "cnd_federal": executar_tarefa_cnd_federal,
            "cnd_trabalhista": executar_tarefa_cnd_trabalhista,
            "cnd_fgts": executar_tarefa_cnd_fgts,
            "simples_nacional": executar_tarefa_simples_nacional,
            "caixa_postal_ecac": executar_tarefa_caixa_postal_ecac
        }
        
        # MODIFICADO: A função de tarefa agora recebe o objeto 'tarefa' completo
        resultado_dict, situacao_simples = funcoes_de_tarefa[tipo_consulta](tarefa, None)
        resultado_path = RESULTADOS_DIR / f"tarefa_{tarefa_id}.json"
        
        with open(resultado_path, 'w', encoding='utf-8') as f:
            json.dump(resultado_dict, f, ensure_ascii=False, indent=2)
            
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute("UPDATE tarefas_consulta SET status='sucesso', resultado_path=?, ultima_situacao=? WHERE id=?", (str(resultado_path), situacao_simples, tarefa_id))
            conn.execute("INSERT OR IGNORE INTO circuit_breakers (tipo_consulta) VALUES (?)", (tipo_consulta,))
            conn.execute("UPDATE circuit_breakers SET consecutive_failures = 0, open_until = NULL WHERE tipo_consulta = ?", (tipo_consulta,))

    except Exception as e:
        print(f"[{datetime.now()}] ERRO na Tarefa {tarefa_id} ({tipo_consulta}): {e}")
        traceback.print_exc()
        with sqlite3.connect(DB_FILE) as conn:
            c = conn.cursor()
            c.execute("SELECT tentativas FROM tarefas_consulta WHERE id=?", (tarefa_id,))
            tentativas = c.fetchone()[0]
            status_final = "erro" if tentativas + 1 < MAX_TENTATIVAS else "falha_permanente"
            c.execute("UPDATE tarefas_consulta SET status=?, tentativas=tentativas+1, detalhes_erro=? WHERE id=?", (status_final, str(e), tarefa_id))
            
            c.execute("INSERT OR IGNORE INTO circuit_breakers (tipo_consulta) VALUES (?)", (tipo_consulta,))
            c.execute("UPDATE circuit_breakers SET consecutive_failures = consecutive_failures + 1 WHERE tipo_consulta = ?", (tipo_consulta,))
            failures = c.execute("SELECT consecutive_failures FROM circuit_breakers WHERE tipo_consulta = ?", (tipo_consulta,)).fetchone()[0]
            
            if failures >= FAILURE_THRESHOLD:
                pause_until = datetime.now() + timedelta(minutes=PAUSE_DURATION_MINUTES)
                c.execute("UPDATE circuit_breakers SET open_until = ? WHERE tipo_consulta = ?", (pause_until.strftime('%Y-%m-%d %H:%M:%S'), tipo_consulta))
                print(f"DISJUNTOR ARMADO: {failures} falhas consecutivas para '{tipo_consulta}'. Pausando por {PAUSE_DURATION_MINUTES} minutos.")
            conn.commit()


def email_reporter_job():
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        lotes_prontos = conn.execute("SELECT agendamento_id, tipo_consulta FROM tarefas_consulta WHERE status != 'concluido' AND tipo_consulta != 'caixa_postal_ecac' AND agendamento_id IS NOT NULL GROUP BY agendamento_id, tipo_consulta").fetchall()

    for lote in lotes_prontos:
        agend_id, tipo_consulta = lote['agendamento_id'], lote['tipo_consulta']
        
        with sqlite3.connect(DB_FILE) as conn:
            total_tarefas = conn.execute("SELECT COUNT(id) FROM tarefas_consulta WHERE agendamento_id=? AND tipo_consulta=?", (agend_id, tipo_consulta)).fetchone()[0]
            finalizadas_count = conn.execute("SELECT COUNT(id) FROM tarefas_consulta WHERE agendamento_id=? AND tipo_consulta=? AND status IN ('sucesso', 'falha_permanente')", (agend_id, tipo_consulta)).fetchone()[0]

        if total_tarefas > 0 and finalizadas_count == total_tarefas:
            print(f"INFO: Lote {agend_id}/{tipo_consulta} está completo. Gerando relatório...")
            with sqlite3.connect(DB_FILE) as conn:
                conn.row_factory = sqlite3.Row
                agend_info = conn.execute("SELECT nome_agendamento, emails_notificacao FROM agendamentos WHERE id=?", (agend_id,)).fetchone()
                tarefas_do_lote = conn.execute("SELECT id, resultado_path, detalhes_erro FROM tarefas_consulta WHERE agendamento_id=? AND tipo_consulta=? AND status IN ('sucesso', 'falha_permanente')", (agend_id, tipo_consulta)).fetchall()
            
            if not agend_info: continue
            
            molde = criar_molde_resultado(tipo_consulta)
            if not molde:
                print(f"AVISO: Molde de colunas não encontrado para '{tipo_consulta}'.")
                continue

            resultados = []
            for tarefa in tarefas_do_lote:
                linha_relatorio = molde.copy()
                if tarefa['resultado_path'] and os.path.exists(tarefa['resultado_path']):
                    try:
                        with open(tarefa['resultado_path'], 'r', encoding='utf-8') as f:
                            dados_resultado = json.load(f)
                        for key, value in dados_resultado.items():
                            if key in linha_relatorio:
                                linha_relatorio[key] = value if value is not None and value != '' else '-'
                    except Exception as e:
                        print(f"Erro ao ler JSON da tarefa {tarefa['id']}: {e}")
                        linha_relatorio['Situação'] = 'FALHA'
                        linha_relatorio['Interpretação'] = 'Erro ao processar resultado'
                else:
                    with sqlite3.connect(DB_FILE) as conn:
                        conn.row_factory = sqlite3.Row
                        empresa_info = conn.execute("SELECT cnpj, razao_social FROM empresas WHERE id = (SELECT empresa_id FROM tarefas_consulta WHERE id = ?)", (tarefa['id'],)).fetchone()
                    linha_relatorio['CNPJ'] = limpar_e_formatar_cnpj(empresa_info['cnpj'])
                    linha_relatorio['Nome'] = empresa_info['razao_social']
                    linha_relatorio['Situação'] = 'FALHA'
                    linha_relatorio['Interpretação'] = f"❌ Falha Permanente: {tarefa['detalhes_erro']}"
                resultados.append(linha_relatorio)

            if not resultados: continue

            df_resultados = pd.DataFrame(resultados, columns=molde.keys())
            
            output = BytesIO()
            with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                sheet_name = TIPOS_CONSULTA[tipo_consulta]['sheet_name']
                df_resultados.to_excel(writer, index=False, sheet_name=sheet_name)
                workbook, worksheet = writer.book, writer.sheets[sheet_name]
                
                formato_verde = workbook.add_format({'bg_color': '#C6EFCE', 'font_color': '#006100'})
                formato_vermelho = workbook.add_format({'bg_color': '#FFC7CE', 'font_color': '#9C0006'})
                formato_laranja = workbook.add_format({'bg_color': '#FFEB9C', 'font_color': '#9C6500'})
                header_format = workbook.add_format({'bold': True, 'text_wrap': True, 'valign': 'top', 'fg_color': '#D7E4F2', 'border': 1})

                for col_num, value in enumerate(df_resultados.columns.values):
                    worksheet.write(0, col_num, value, header_format)

                for row_num, row_data in df_resultados.iterrows():
                    formato_linha = None
                    status_val = str(row_data.get('Situação', '')) + str(row_data.get('Situação Atual', '')) + str(row_data.get('Interpretação', ''))
                    status_val = status_val.lower()

                    if 'irregular' in status_val or 'positiva' in status_val or 'falha' in status_val or 'deve consultar matriz' in status_val:
                        formato_linha = formato_vermelho
                    elif 'positiva com efeitos de negativa' in status_val:
                        formato_linha = formato_laranja
                    elif 'regular' in status_val or 'negativa' in status_val:
                        formato_linha = formato_verde

                    if formato_linha:
                        worksheet.set_row(row_num + 1, None, formato_linha)

                for i, col in enumerate(df_resultados.columns):
                    column_len = max(len(str(col)), df_resultados[col].astype(str).map(len).max())
                    worksheet.set_column(i, i, column_len + 3)

            output.seek(0)
            
            desc_name = TIPOS_CONSULTA[tipo_consulta]['desc']
            assunto = f"Relatório de Consulta: {agend_info['nome_agendamento']} - {desc_name}"
            corpo = f"Olá,\n\nSegue em anexo o relatório da consulta '{desc_name}' referente ao agendamento '{agend_info['nome_agendamento']}'.\n\nProcessado em: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
            nome_arquivo = f"Relatorio_{tipo_consulta}_{datetime.now().strftime('%Y-%m-%d')}.xlsx"
            
            try:
                msg = MIMEMultipart()
                msg['From'] = EMAIL_USER
                msg['To'] = agend_info['emails_notificacao']
                msg['Subject'] = assunto
                msg.attach(MIMEText(corpo))
                part = MIMEApplication(output.read(), Name=nome_arquivo)
                part['Content-Disposition'] = f'attachment; filename="{nome_arquivo}"'
                msg.attach(part)
                with smtplib.SMTP(EMAIL_HOST, EMAIL_PORT) as server:
                    server.starttls()
                    server.login(EMAIL_USER, EMAIL_PASS)
                    server.send_message(msg)
                
                ids_para_marcar = [t['id'] for t in tarefas_do_lote]
                with sqlite3.connect(DB_FILE) as conn:
                    if ids_para_marcar:
                        placeholders = ','.join(['?'] * len(ids_para_marcar))
                        conn.execute(f"UPDATE tarefas_consulta SET status='concluido' WHERE agendamento_id=? AND tipo_consulta=? AND id IN ({placeholders})", [agend_id, tipo_consulta] + ids_para_marcar)
                print(f"INFO: Relatório do lote {agend_id}/{tipo_consulta} enviado e tarefas marcadas como concluídas.")
            except Exception as e:
                print(f"Falha no envio do e-mail do grupo {agend_id}/{tipo_consulta}: {e}")
                traceback.print_exc()

def registration_worker_job():
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        tarefa = conn.execute("""
            SELECT * FROM cadastros_pendentes 
            WHERE status = 'pendente' OR (status = 'erro' AND datetime('now', '-2 minutes') > ultima_tentativa)
            ORDER BY ultima_tentativa ASC
            LIMIT 1
        """).fetchone()

    if not tarefa:
        return
    
    id_tarefa, cnpj, cep, tentativas = tarefa['id'], tarefa['cnpj'], tarefa['cep'], tarefa['tentativas']
    
    try:
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute("UPDATE cadastros_pendentes SET status='processando', ultima_tentativa=datetime('now', 'localtime') WHERE id=?", (id_tarefa,))
        
        razao_social, erro_api = consultar_cnpja(cnpj)
        
        if erro_api == "quota":
            print(f"INFO: Cota da API CNPJà atingida. Pausando por 60 segundos.")
            with sqlite3.connect(DB_FILE) as conn:
                conn.execute("UPDATE cadastros_pendentes SET status='pendente' WHERE id=?", (id_tarefa,))
            time.sleep(60)
            return

        if erro_api:
            raise Exception(erro_api)
            
        add_empresa(cnpj, razao_social, cep)
        
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute("DELETE FROM cadastros_pendentes WHERE id=?", (id_tarefa,))
        print(f"INFO: Empresa {cnpj} cadastrada com sucesso.")
        time.sleep(20)
    except sqlite3.IntegrityError:
        print(f"INFO: CNPJ {cnpj} já existe na base principal. Removendo da fila.")
        with sqlite3.connect(DB_FILE) as conn:
            conn.execute("DELETE FROM cadastros_pendentes WHERE id=?", (id_tarefa,))
    
    except Exception as e:
        print(f"ERRO ao processar cadastro do CNPJ {cnpj}: {e}")
        with sqlite3.connect(DB_FILE) as conn:
            if tentativas + 1 >= MAX_TENTATIVAS:
                status_final = 'falha_permanente'
                print(f"ALERTA: CNPJ {cnpj} falhou 3 vezes e não será mais tentado.")
            else:
                status_final = 'erro'
            
            conn.execute("UPDATE cadastros_pendentes SET status=?, tentativas=tentativas+1, detalhes_erro=? WHERE id=?", 
                         (status_final, str(e), id_tarefa))

def circuit_breaker_reset_job():
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute("UPDATE circuit_breakers SET consecutive_failures = 0, open_until = NULL WHERE open_until IS NOT NULL AND open_until <= datetime('now', 'localtime')")
        conn.commit()
    print(f"[{datetime.now()}] Verificação de reset dos disjuntores executada.")


def get_circuit_breakers_status():
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute("SELECT * FROM circuit_breakers").fetchall()

def reset_circuit_breaker(tipo_consulta: str):
    with sqlite3.connect(DB_FILE) as conn:
        conn.execute(
            "UPDATE circuit_breakers SET consecutive_failures = 0, open_until = NULL WHERE tipo_consulta = ?",
            (tipo_consulta,)
        )
    print(f"INFO: Disjuntor para '{tipo_consulta}' foi resetado manualmente.")

# =============================================
# INTERFACE DO STREAMLIT (UI) - PÁGINAS
# =============================================
def pagina_dashboard():
    st.markdown("<h1><i class='fa-solid fa-chart-pie'></i> Dashboard Gerencial</h1>", unsafe_allow_html=True)
    st.subheader("Indicadores-Chave")
    
    # DASHBOARD ATUALIZADO COM CND TRABALHISTA
    col1, col2, col3, col4, col5, col6, col7 = st.columns(7)
    with sqlite3.connect(DB_FILE) as conn:
        total_empresas = conn.execute("SELECT COUNT(id) FROM empresas").fetchone()[0]
        col1.metric("Total de Empresas", total_empresas)
        hoje = datetime.now().date()
        data_limite = hoje + timedelta(days=60)
        cert_vencendo_count = conn.execute("SELECT COUNT(id) FROM grupos WHERE certificado_vencimento BETWEEN ? AND ?", (hoje.strftime('%Y-%m-%d'), data_limite.strftime('%Y-%m-%d'))).fetchone()[0]
        col2.metric("Certificados Vencendo (60d)", cert_vencendo_count)
        
        pendencias_federais = conn.execute("""SELECT COUNT(DISTINCT empresa_id) FROM tarefas_consulta WHERE id IN (SELECT MAX(id) FROM tarefas_consulta WHERE tipo_consulta = 'cnd_federal' AND (status = 'sucesso' OR status = 'concluido') GROUP BY empresa_id) AND ultima_situacao = 'IRREGULAR'""").fetchone()[0]
        col3.metric("Pendências CND Federal", pendencias_federais)
        pendencias_estadual = conn.execute("""SELECT COUNT(DISTINCT empresa_id) FROM tarefas_consulta WHERE id IN (SELECT MAX(id) FROM tarefas_consulta WHERE tipo_consulta = 'cnd_estadual' AND (status = 'sucesso' OR status = 'concluido') GROUP BY empresa_id) AND ultima_situacao = 'IRREGULAR'""").fetchone()[0]
        col4.metric("Pendências CND Estadual", pendencias_estadual)
        pendencias_trabalhista = conn.execute("""SELECT COUNT(DISTINCT empresa_id) FROM tarefas_consulta WHERE id IN (SELECT MAX(id) FROM tarefas_consulta WHERE tipo_consulta = 'cnd_trabalhista' AND (status = 'sucesso' OR status = 'concluido') GROUP BY empresa_id) AND ultima_situacao = 'IRREGULAR'""").fetchone()[0]
        col5.metric("Pendências CND Trab.", pendencias_trabalhista)
        pendencias_fgts = conn.execute("""SELECT COUNT(DISTINCT empresa_id) FROM tarefas_consulta WHERE id IN (SELECT MAX(id) FROM tarefas_consulta WHERE tipo_consulta = 'cnd_fgts' AND (status = 'sucesso' OR status = 'concluido') GROUP BY empresa_id) AND ultima_situacao = 'IRREGULAR'""").fetchone()[0]
        col6.metric("Pendências FGTS", pendencias_fgts)
        # pendencias_simples = conn.execute("""SELECT COUNT(DISTINCT empresa_id) FROM tarefas_consulta WHERE id IN (SELECT MAX(id) FROM tarefas_consulta WHERE tipo_consulta = 'simples_nacional' AND (status = 'sucesso' OR status = 'concluido') GROUP BY empresa_id) AND ultima_situacao = 'IRREGULAR'""").fetchone()[0]
        # col6.metric("Pend. Simples Nacional", pendencias_simples)
        nao_lidas_count = conn.execute("SELECT COUNT(id) FROM ecac_mensagens WHERE marcada_como_lida_usuario = 0").fetchone()[0]
        col7.metric("Mensagens e-CAC 📬", nao_lidas_count, delta=f"{nao_lidas_count} novas" if nao_lidas_count > 0 else "Nenhuma", delta_color="inverse" if nao_lidas_count > 0 else "off")


    st.markdown("---")
    st.subheader("Análise Interativa da Carteira")

    gcol1, gcol2 = st.columns(2)
    gcol3, gcol4 = st.columns(2)
    
    map_col_to_query = {
        'gcol1': 'cnd_federal', 'gcol2': 'cnd_estadual',
        'gcol3': 'cnd_trabalhista', 'gcol4': 'cnd_fgts'
    }

    with sqlite3.connect(DB_FILE) as conn:
        for gcol_name, tipo_consulta in map_col_to_query.items():
            gcol = locals()[gcol_name]
            df = pd.read_sql_query(f"""
                SELECT ultima_situacao, COUNT(DISTINCT empresa_id) as total
                FROM tarefas_consulta WHERE id IN (
                    SELECT MAX(id) FROM tarefas_consulta
                    WHERE tipo_consulta = '{tipo_consulta}' AND (status = 'sucesso' OR status = 'concluido')
                    GROUP BY empresa_id
                ) GROUP BY ultima_situacao
            """, conn)
            
            with gcol:
                if not df.empty:
                    df_sorted = df.sort_values(by='ultima_situacao', ascending=False)
                    fig = go.Figure(data=[go.Pie(
                        labels=df_sorted['ultima_situacao'],
                        values=df_sorted['total'],
                        hole=.4,
                        marker_colors=['#dc3545', '#28a745']
                    )])
                    fig.update_layout(
                        title_text=f"Status {TIPOS_CONSULTA[tipo_consulta]['desc']}",
                        legend_title_text='Status'
                    )
                    st.plotly_chart(fig, use_container_width=True)
                    
                    if 'IRREGULAR' in df['ultima_situacao'].values:
                        if st.button(f"Analisar Pendências ({TIPOS_CONSULTA[tipo_consulta]['sheet_name']})", key=f"btn_{tipo_consulta}"):
                            st.session_state.filter_criteria = {
                                'tipo_consulta': tipo_consulta,
                                'ultima_situacao': 'IRREGULAR'
                            }
                            st.session_state.pagina_selecionada = '📡 Status das Consultas'
                            st.rerun()
                else:
                    st.info(f"Sem dados para o gráfico de {TIPOS_CONSULTA[tipo_consulta]['desc']}.")

    st.markdown("---")
    st.subheader("Pontos de Atenção")
    with st.expander("🚨 Certificados de Grupo Vencendo nos Próximos 60 Dias", expanded=True):
        with sqlite3.connect(DB_FILE) as conn:
            df_vencimentos = pd.read_sql_query("SELECT nome as 'Grupo', certificado_vencimento as 'Data de Vencimento' FROM grupos WHERE certificado_vencimento BETWEEN date('now') AND date('now', '+60 days') ORDER BY certificado_vencimento ASC", conn)
            if not df_vencimentos.empty:
                st.dataframe(df_vencimentos, use_container_width=True, hide_index=True)
            else:
                st.success("Nenhum certificado de grupo vencendo no período.")
    
    with st.expander("📄 Documentos e Licenças Vencendo nos Próximos 60 Dias", expanded=True):
        documentos = get_documentos_vencendo()
        if documentos:
            df_docs = pd.DataFrame(documentos, columns=['Tipo de Documento', 'Data de Vencimento', 'Empresa'])
            st.dataframe(df_docs, use_container_width=True, hide_index=True)
        else:
            st.success("Nenhum documento ou licença vencendo no período.")
    
    with st.expander(f"📬 Últimas Mensagens Não Lidas no e-CAC ({nao_lidas_count})", expanded=nao_lidas_count > 0):
        mensagens_nao_lidas = get_caixa_postal_nao_lidas()
        if mensagens_nao_lidas:
            for msg in mensagens_nao_lidas[:5]:
                data_envio_fmt = datetime.strptime(msg['envio_data'], '%Y-%m-%d').strftime('%d/%m/%Y')
                st.warning(f"**{msg['razao_social']}**: {msg['assunto']} (Recebido em: {data_envio_fmt})")
            if len(mensagens_nao_lidas) > 5:
                st.info(f"... e mais {len(mensagens_nao_lidas) - 5} mensagens.")
            if st.button("Ver todas as mensagens", key="btn_ver_msgs"):
                st.session_state.pagina_selecionada = '📬 Caixa Postal e-CAC'
                st.rerun()
        else:
            st.success("Nenhuma mensagem nova na Caixa Postal de suas empresas.")


def get_empresas():
    with sqlite3.connect(DB_FILE) as conn:
        conn.row_factory = sqlite3.Row
        query = "SELECT e.*, ec.ecac_frequencia FROM empresas e LEFT JOIN empresa_config ec ON e.id = ec.empresa_id ORDER BY e.razao_social"
        rows = conn.execute(query).fetchall()
        return [dict(row) for row in rows]
    
def pagina_empresas():
    st.markdown("<h1><i class='fa-solid fa-building'></i> Cadastro e Gestão de Empresas</h1>", unsafe_allow_html=True)

    # Inicializa o estado da sessão de forma segura
    if 'page_number' not in st.session_state:
        st.session_state.page_number = 0
    if 'search_input' not in st.session_state:
        st.session_state.search_input = ""

    with sqlite3.connect(DB_FILE) as conn:
        total_empresas = conn.execute("SELECT COUNT(id) FROM empresas").fetchone()[0]
    st.metric("Total de Empresas na Base", total_empresas)
    st.markdown("---")
    st.subheader("📋 Empresas Cadastradas")

    # --- LÓGICA DE DADOS ---
    todas_as_empresas = get_empresas()
    with sqlite3.connect(DB_FILE) as conn:
        df_status = pd.read_sql_query("SELECT empresa_id, tipo_consulta, ultima_situacao FROM (SELECT *, ROW_NUMBER() OVER(PARTITION BY empresa_id, tipo_consulta ORDER BY id DESC) as rn FROM tarefas_consulta WHERE status IN ('sucesso', 'concluido')) WHERE rn = 1", conn)
        status_map = df_status.set_index(['empresa_id', 'tipo_consulta'])['ultima_situacao'].to_dict()

    # --- WIDGETS DE CONTROLO ---
    col_controles1, col_controles2, col_controles3 = st.columns([0.5, 0.3, 0.2])
    with col_controles1:
        def on_search_change():
            st.session_state.page_number = 0
            # Não precisamos de rerun aqui, pois o próprio ato de digitar já aciona um.
        search_query = st.text_input("Filtrar por CNPJ ou Razão Social:", key="search_input", on_change=on_search_change, placeholder="Digite para buscar...")
    with col_controles2:
        sort_option = st.selectbox("Ordenar por:", ("Ordem Alfabética (A-Z)", "Ordem Alfabética (Z-A)"))
    with col_controles3:
        items_per_page = st.selectbox("Itens por página:", (24, 48, 96), index=0)

    # --- LÓGICA DE FILTRAGEM E PAGINAÇÃO ---
    empresas_processadas = todas_as_empresas
    if search_query:
        query_lower = search_query.lower()
        empresas_processadas = [emp for emp in empresas_processadas if query_lower in emp['razao_social'].lower() or query_lower in emp['cnpj']]

    if sort_option == "Ordem Alfabética (Z-A)":
        empresas_processadas.sort(key=lambda x: x['razao_social'], reverse=True)
    
    total_items = len(empresas_processadas)
    total_pages = math.ceil(total_items / items_per_page) if total_items > 0 else 1
    if st.session_state.page_number >= total_pages:
        st.session_state.page_number = 0
    
    page_num = st.session_state.page_number
    start_index = page_num * items_per_page
    end_index = min(start_index + items_per_page, total_items)
    empresas_na_pagina = empresas_processadas[start_index:end_index]
    
    st.caption(f"Exibindo {len(empresas_na_pagina)} de {total_items} empresas encontradas.")
    st.markdown("---")
    
    # --- BLOCO DE RENDERIZAÇÃO ---
    if not empresas_na_pagina:
        st.info("Nenhuma empresa encontrada com os critérios atuais.")
    else:
        cols = st.columns(4)
        for i, empresa in enumerate(empresas_na_pagina):
            with cols[i % 4]:
                pills_html = []
                for tipo, data in TIPOS_CONSULTA.items():
                    if tipo != 'caixa_postal_ecac':
                        status_val = status_map.get((empresa["id"], tipo))
                        pill_class = str(status_val).lower() if status_val else "unknown"
                        pills_html.append(f'<span class="status-pill pill-{pill_class}">{data["sheet_name"]}</span>')
                
                st.markdown(f"""
                <div class="card">
                    <div>
                        <p class="card-title">{empresa['razao_social']}</p>
                        <p class="card-cnpj">{empresa['cnpj']}</p>
                    </div>
                    <div class="status-pill-container">{''.join(pills_html)}</div>
                </div>
                """, unsafe_allow_html=True)
                
                with st.expander("Ações e Configurações"):
                    if st.button("Ver Dossiê", key=f"dossie_{empresa['id']}_{page_num}", type="primary", use_container_width=True):
                        st.session_state.dossie_empresa_id = empresa['id']
                        st.session_state.pagina_selecionada = '📄 Dossiê da Empresa'
                        st.rerun()
                    if st.button("Gerenciar Docs", key=f"docs_{empresa['id']}_{page_num}", use_container_width=True):
                        st.session_state.managing_docs_for_empresa_id = empresa['id']
                        st.session_state.pagina_selecionada = '🗂️ Documentos'
                        st.rerun()
                    if st.button("Excluir Empresa", icon="🗑️", key=f"del_empresa_{empresa['id']}_{page_num}", type="secondary", use_container_width=True):
                        delete_empresa(empresa['id'])
                        st.rerun()

    st.markdown("---")
    
    # Botões de navegação
    col_nav1, col_nav2, col_nav3 = st.columns([0.4, 0.2, 0.4])
    with col_nav1:
        st.button("⬅️ Anterior", on_click=pagina_anterior, use_container_width=True, disabled=(st.session_state.page_number == 0))
    with col_nav2:
        st.write(f"Página **{st.session_state.page_number + 1}** de **{total_pages}**")
    with col_nav3:
        st.button("Próxima ➡️", on_click=proxima_pagina, use_container_width=True, disabled=(st.session_state.page_number >= total_pages - 1))
    
    st.markdown("---")

    # Formulários para adicionar empresas
    with st.expander("➕ Adicionar Novas Empresas"):
        st.info("Use os formulários abaixo para adicionar empresas individualmente ou em grande quantidade via planilha.")
        st.subheader("Adicionar Nova Empresa Manualmente")
        grupos = get_grupos()
        grupos_map = {g['nome']: g['id'] for g in grupos}
        opcoes_grupos = list(grupos_map.keys())
        with st.form("new_empresa_form"):
            cnpj = st.text_input("CNPJ*")
            razao_social = st.text_input("Razão Social*")
            cep = st.text_input("CEP")
            grupos_selecionados_nomes = st.multiselect("Associar aos Grupos (Opcional)", options=opcoes_grupos)
            if st.form_submit_button("Adicionar Empresa", type="primary", use_container_width=True):
                if cnpj and razao_social:
                    try:
                        add_empresa(cnpj, razao_social, cep)
                        st.success(f"Empresa {razao_social} adicionada!")
                        time.sleep(1)
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error(f"Erro: O CNPJ {cnpj} já está cadastrado.")
                else:
                    st.warning("CNPJ e Razão Social são obrigatórios.")
        st.markdown("---")
        st.subheader("Cadastro em Massa via Planilha")
        # O resto da função continua igual
        st.info("Envie sua planilha e o sistema irá adicionar os CNPJs a uma fila de processamento em segundo plano.")
        with sqlite3.connect(DB_FILE) as conn:
            pendentes_count = conn.execute("SELECT COUNT(id) FROM cadastros_pendentes WHERE status = 'pendente'").fetchone()[0]
            if pendentes_count > 0:
                st.info(f"⏳ O robô de cadastro está trabalhando... **{pendentes_count}** empresas restantes na fila.")
        uploaded_file = st.file_uploader("Selecione a planilha para adicionar à fila", type=["xlsx", "csv"], key="mass_upload")
        if uploaded_file:
            if st.button("Adicionar Empresas da Planilha à Fila", type="secondary", use_container_width=True):
                try:
                    if uploaded_file.name.endswith('.csv'): df = pd.read_csv(uploaded_file, dtype=str)
                    else: df = pd.read_excel(uploaded_file, dtype=str)
                    df.columns = [str(col).strip().upper() for col in df.columns]
                    if 'CNPJ' not in df.columns:   
                        st.error("A planilha precisa ter uma coluna chamada 'CNPJ'.")
                    else:
                        df.dropna(subset=['CNPJ'], inplace=True)
                        df['CNPJ'] = df['CNPJ'].astype(str).str.strip()
                        df = df[df['CNPJ'] != '']
                        df['CNPJ_limpo'] = df['CNPJ'].apply(lambda x: re.sub(r'[^\d]', '', str(x)))
                        adicionados = 0
                        with sqlite3.connect(DB_FILE) as conn:
                            for i, row in df.iterrows():
                                cnpj_limpo = row['CNPJ_limpo']
                                cep = row.get('CEP', '')
                                if len(cnpj_limpo) == 14:
                                    try:
                                        conn.execute("INSERT OR IGNORE INTO cadastros_pendentes (cnpj, cep) VALUES (?, ?)", (cnpj_limpo, cep))
                                        adicionados += 1
                                    except sqlite3.IntegrityError: pass
                        st.success(f"{adicionados} empresas foram adicionadas à fila de cadastro.")
                        time.sleep(2)
                        st.rerun()
                except Exception as e:
                    st.error(f"Ocorreu um erro ao processar o arquivo: {e}")

def pagina_consultas_avulsas():
    st.markdown("<h1><i class='fa-solid fa-rocket'></i> Consultas Sob Demanda</h1>", unsafe_allow_html=True)
    st.info("Suba uma planilha com uma lista de CNPJs para realizar uma consulta imediata e pontual, sem usar os agendamentos.")

    if 'avulsa_job_id' not in st.session_state:
        st.session_state.avulsa_job_id = None
        st.session_state.avulsa_task_ids = []
        st.session_state.avulsa_results = None

    with st.form("form_consulta_avulsa"):
        st.subheader("1. Selecione as Consultas")
        consultas_selecionadas = {}
        # MODIFICADO: Layout das checkboxes para permitir opções condicionais
        consultas_agendaveis = {k: v for k, v in TIPOS_CONSULTA.items() if k != 'caixa_postal_ecac'}
        
        cols = st.columns(len(consultas_agendaveis))
        i = 0
        for key, data in consultas_agendaveis.items():
            consultas_selecionadas[key] = cols[i].checkbox(data['desc'], value=True, key=f"avulsa_{key}")
            i += 1
        
        # MODIFICADO: Adiciona checkbox condicional para análise detalhada
        if consultas_selecionadas.get('cnd_estadual'):
            consultas_selecionadas['cnd_estadual_detalhada'] = st.checkbox(
                "Fazer análise detalhada da CND Estadual (SEFAZ-MG) em caso de irregularidade? (Consulta adicional)",
                value=False,
                key="avulsa_cnd_estadual_detalhada",
                help="Se a CND Estadual for irregular, o sistema consultará o CADIN-MG e Parcelamentos para encontrar o motivo."
            )

        st.subheader("2. Faça o Upload da Planilha")
        uploaded_file = st.file_uploader(
            "A planilha deve ter uma coluna chamada 'CNPJ'.",
            type=["xlsx", "csv"]
        )

        submitted = st.form_submit_button("🚀 Iniciar Consultas", type="primary", use_container_width=True)

    if submitted and uploaded_file and any(consultas_selecionadas.values()):
        try:
            if uploaded_file.name.endswith('.csv'):
                df = pd.read_csv(uploaded_file, dtype=str)
            else:
                df = pd.read_excel(uploaded_file, sheet_name=0, dtype=str)
            
            df.columns = [str(col).strip().upper() for col in df.columns]

            if 'CNPJ' not in df.columns:
                st.error("Coluna 'CNPJ' não encontrada na primeira aba da planilha. Verifique o nome da coluna no seu arquivo.")
            else:
                cnpjs_para_consultar = df['CNPJ'].dropna().unique().tolist()
                
                job_id = f"avulsa_{int(time.time())}"
                st.session_state.avulsa_job_id = job_id
                st.session_state.avulsa_task_ids = []
                st.session_state.avulsa_results = None

                tasks_criadas = 0
                cnpjs_nao_encontrados = []
                with sqlite3.connect(DB_FILE) as conn:
                    c = conn.cursor()
                    # MODIFICADO: Prepara o JSON de configuração da tarefa
                    task_config_json = json.dumps({
                        'cnd_estadual_detalhada': consultas_selecionadas.get('cnd_estadual_detalhada', False)
                    })

                    for cnpj in cnpjs_para_consultar:
                        cnpj_numeros = re.sub(r'[^\d]', '', str(cnpj))
                        if not cnpj_numeros: continue

                        c.execute("SELECT id FROM empresas WHERE cnpj LIKE ?", (f'%{cnpj_numeros}%',))
                        empresa_row = c.fetchone()
                        
                        if empresa_row:
                            empresa_id = empresa_row[0]
                            for tipo_consulta, deve_consultar in consultas_selecionadas.items():
                                if deve_consultar and tipo_consulta != 'cnd_estadual_detalhada':
                                    # MODIFICADO: Insere a configuração na tarefa
                                    c.execute("""
                                        INSERT INTO tarefas_consulta (empresa_id, tipo_consulta, data_agendada, execucao_avulsa_id, config_json) 
                                        VALUES (?, ?, ?, ?, ?)
                                    """, (empresa_id, tipo_consulta, datetime.now().strftime('%Y-%m-%d'), job_id, task_config_json))
                                    st.session_state.avulsa_task_ids.append(c.lastrowid)
                                    tasks_criadas += 1
                        else:
                            cnpjs_nao_encontrados.append(cnpj)
                
                if cnpjs_nao_encontrados:
                         st.warning(f"Os seguintes CNPJs não foram encontrados no cadastro e serão ignorados: {', '.join(cnpjs_nao_encontrados)}")

                if tasks_criadas > 0:
                    st.success(f"{tasks_criadas} tarefas foram criadas e adicionadas à fila de processamento!")
                    st.info("O status será atualizado abaixo. Você pode sair desta página e voltar depois.")
                else:
                    st.error("Nenhuma tarefa foi criada. Verifique se os CNPJs da planilha estão cadastrados no sistema.")
                st.rerun()

        except Exception as e:
            st.error(f"Ocorreu um erro ao ler o arquivo: {e}")
            st.error("Verifique se o arquivo não está corrompido e se a primeira aba contém os dados.")

    if st.session_state.avulsa_job_id:
        st.markdown("---")
        st.subheader(f"Acompanhamento da Execução: {st.session_state.avulsa_job_id}")

        with sqlite3.connect(DB_FILE) as conn:
            query = f"SELECT id, (SELECT razao_social FROM empresas WHERE id = t.empresa_id) as Empresa, tipo_consulta, status, ultima_situacao, detalhes_erro FROM tarefas_consulta t WHERE id IN ({','.join(['?']*len(st.session_state.avulsa_task_ids))})"
            df_status = pd.read_sql_query(query, conn, params=st.session_state.avulsa_task_ids)

        st.dataframe(df_status, use_container_width=True)

        total_tasks = len(st.session_state.avulsa_task_ids)
        tasks_finalizadas = df_status[df_status['status'].isin(['sucesso', 'falha_permanente', 'concluido'])].shape[0]
        
        progresso = 0.0
        if total_tasks > 0:
            progresso = tasks_finalizadas / total_tasks
            st.progress(progresso, text=f"{tasks_finalizadas} de {total_tasks} tarefas concluídas.")

        if st.button("Atualizar Status"):
            st.rerun()

        if progresso == 1.0 and st.session_state.avulsa_results is None:
            st.balloons()
            st.success("Todas as consultas foram finalizadas!")
            
            output = BytesIO()
            with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                resultados_por_tipo = {}
                for _, row in df_status.iterrows():
                    if row['status'] == 'sucesso':
                        try:
                            with open(os.path.join(RESULTADOS_DIR, f"tarefa_{row['id']}.json"), 'r', encoding='utf-8') as f:
                                resultado_json = json.load(f)
                            if row['tipo_consulta'] not in resultados_por_tipo:
                                resultados_por_tipo[row['tipo_consulta']] = []
                            resultados_por_tipo[row['tipo_consulta']].append(resultado_json)
                        except Exception:
                            pass

                for tipo, resultados in resultados_por_tipo.items():
                    df_final = pd.DataFrame(resultados)
                    sheet_name = TIPOS_CONSULTA[tipo]['sheet_name']
                    df_final.to_excel(writer, sheet_name=sheet_name, index=False)
            
            st.session_state.avulsa_results = output.getvalue()

        if st.session_state.avulsa_results:
            st.download_button(
                label="📥 Baixar Relatório em Excel",
                data=st.session_state.avulsa_results,
                file_name=f"relatorio_{st.session_state.avulsa_job_id}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )

# PÁGINA DE GRUPOS ATUALIZADA
def pagina_grupos():
    st.markdown("<h1><i class='fa-solid fa-layer-group'></i> Gestão de Grupos e Procurações</h1>", unsafe_allow_html=True)
    st.markdown("Crie grupos, gerencie os certificados de procuração e adicione/remova empresas.")
    
    if 'editing_grupo_id' not in st.session_state:
        st.session_state.editing_grupo_id = None

    if st.session_state.editing_grupo_id is not None:
        grupo_id = st.session_state.editing_grupo_id
        with sqlite3.connect(DB_FILE) as conn:
            conn.row_factory = sqlite3.Row
            grupo_info = conn.execute("SELECT * FROM grupos WHERE id = ?", (grupo_id,)).fetchone()
        
        if not grupo_info:
            st.session_state.editing_grupo_id = None
            st.rerun()

        st.subheader(f"Gerenciando Grupo: {grupo_info['nome']}")
        
        with st.expander("🔑 Gerenciar Certificado e Senha da Procuração"):
            with st.form("cert_form_grupo"):
                if grupo_info['certificado_vencimento']:
                    venc_dt = datetime.strptime(grupo_info['certificado_vencimento'], '%Y-%m-%d').date()
                    hoje = datetime.now().date()
                    if venc_dt < hoje:
                        st.error(f"Certificado Vencido em: {venc_dt.strftime('%d/%m/%Y')}")
                    else:
                        st.success(f"Vencimento do certificado atual: {venc_dt.strftime('%d/%m/%Y')}")
                
                senha_certificado = st.text_input("Senha do Certificado da Procuração", type="password")
                certificado_file = st.file_uploader("Arquivo do Certificado (.pfx, .p12)")
                
                confirmado_substituicao = True
                if grupo_info['certificado_path']:
                    st.warning("⚠️ Este grupo já possui um certificado. Enviar um novo arquivo irá substituir o antigo.")
                    confirmado_substituicao = st.checkbox("Sim, confirmo que desejo substituir o certificado atual.", key=f"confirm_replace_{grupo_id}")
                
                if st.form_submit_button("Salvar Certificado e Senha", type="primary"):
                    if grupo_info['certificado_path'] and not confirmado_substituicao:
                        st.error("Você deve marcar a caixa para confirmar a substituição.")
                    elif certificado_file and senha_certificado:
                        if not cipher_suite: 
                            st.error("Chave de criptografia não configurada.")
                        else:
                            pfx_data = certificado_file.getvalue()
                            expiry_date = get_certificate_expiry_date(pfx_data, senha_certificado)
                            if expiry_date:
                                cert_path = CERTIFICADOS_DIR / f"grupo_{grupo_id}_{certificado_file.name}"
                                with open(cert_path, "wb") as f: f.write(pfx_data)
                                encrypted_pass = encrypt_password(senha_certificado)
                                update_grupo_certificado(grupo_id, str(cert_path), encrypted_pass, expiry_date.strftime('%Y-%m-%d'))
                                st.success(f"Certificado do grupo salvo! Vencimento: {expiry_date.strftime('%d/%m/%Y')}")
                                time.sleep(1); st.rerun()
                    else: 
                        st.warning("Forneça o arquivo do certificado e a senha.")
        
        st.markdown("---")
        
        # NOVA SEÇÃO DE ASSOCIAÇÃO EM MASSA
        with st.expander("🔗 Adicionar Empresas em Massa por CNPJ"):
            with st.form("massa_form_grupo"):
                cnpjs_texto = st.text_area("Cole a lista de CNPJs (um por linha)", height=200)
                if st.form_submit_button("Associar CNPJs ao Grupo", type="primary"):
                    if cnpjs_texto:
                        associados, nao_encontrados = associar_empresas_em_massa_por_cnpj(grupo_id, cnpjs_texto)
                        if associados:
                            st.success(f"{len(associados)} empresas foram associadas com sucesso!")
                        if nao_encontrados:
                            st.warning(f"Os seguintes CNPJs não foram encontrados no cadastro e não puderam ser associados: {', '.join(nao_encontrados)}")
                        time.sleep(2)
                        st.rerun()
                    else:
                        st.warning("Por favor, insira uma lista de CNPJs.")

        st.markdown("---")
        st.subheader("Gerenciar Empresas no Grupo (Individualmente)")
        
        with sqlite3.connect(DB_FILE) as conn:
            df_empresas = pd.read_sql("SELECT id, cnpj, razao_social FROM empresas ORDER BY razao_social", conn)
            ids_no_grupo = get_empresas_do_grupo(grupo_id)
        
        df_empresas['Pertence ao Grupo'] = df_empresas['id'].isin(ids_no_grupo)
        
        if f"select_all_{grupo_id}" not in st.session_state:
            st.session_state[f"select_all_{grupo_id}"] = False

        if st.button("Selecionar/Desmarcar Todas as Empresas", key=f"btn_select_all_{grupo_id}"):
            st.session_state[f"select_all_{grupo_id}"] = not st.session_state[f"select_all_{grupo_id}"]
        
        if st.session_state[f"select_all_{grupo_id}"]:
            df_empresas['Pertence ao Grupo'] = True

        edited_df = st.data_editor(
            df_empresas,
            column_config={"Pertence ao Grupo": st.column_config.CheckboxColumn(default=False)},
            use_container_width=True, height=400,
            hide_index=True,
            column_order=["Pertence ao Grupo", "razao_social", "cnpj"],
            key=f"editor_grupo_{grupo_id}"
        )

        col1, col2, _ = st.columns([0.3, 0.3, 0.4])

        if col1.button("Salvar Alterações de Empresas", type="primary"):
            ids_finais_no_grupo = edited_df[edited_df['Pertence ao Grupo']]['id'].tolist()
            update_empresa_grupos(grupo_id, ids_finais_no_grupo)
            st.session_state.pop(f"select_all_{grupo_id}", None)
            st.success("Associação de empresas ao grupo foi salva com sucesso!")
            time.sleep(1)
            st.rerun()

        if col2.button("Voltar para a Lista de Grupos"):
            st.session_state.editing_grupo_id = None
            st.rerun()
    else:
        with st.expander("➕ Criar Novo Grupo", expanded=True):
            with st.form("novo_grupo", clear_on_submit=True):
                nome_grupo = st.text_input("Nome do Novo Grupo (Ex: Procuração Exata Contabilidade)")
                if st.form_submit_button("Criar Grupo"):
                    if nome_grupo:
                        try:
                            add_grupo(nome_grupo); st.success(f"Grupo '{nome_grupo}' criado!"); st.rerun()
                        except sqlite3.IntegrityError: st.error(f"O grupo '{nome_grupo}' já existe.")
                    else: st.warning("O nome do grupo não pode ser vazio.")
        st.markdown("---")
        st.subheader("Grupos Existentes")
        grupos = get_grupos()
        if not grupos:
            st.info("Nenhum grupo criado ainda.")
        else:
            for grupo in grupos:
                with st.container(border=True):
                    col1, col2, col3, col4, col5, col6 = st.columns([0.3, 0.15, 0.2, 0.15, 0.15, 0.05])
                    col1.markdown(f"**{grupo['nome']}**")
                    col2.metric("Empresas", grupo['total_empresas'])
                    if grupo['certificado_vencimento']:
                        venc_date = datetime.strptime(grupo['certificado_vencimento'], '%Y-%m-%d').date()
                        hoje = datetime.now().date()
                        if venc_date < hoje: col3.error(f"Vencido: {venc_date.strftime('%d/%m/%Y')}")
                        elif venc_date < (hoje + timedelta(days=60)): col3.warning(f"Vence: {venc_date.strftime('%d/%m/%Y')}")
                        else: col3.success(f"Vence: {venc_date.strftime('%d/%m/%Y')}")
                    else: col3.caption("Sem certificado")
                    if col4.button("Gerenciar", key=f"manage_{grupo['id']}", help="Gerenciar empresas e certificado do grupo."):
                        st.session_state.editing_grupo_id = grupo['id']; st.rerun()
                    if col5.button("Limpar Empresas", key=f"clear_{grupo['id']}", help="Remove todas as empresas deste grupo."):
                        update_empresa_grupos(grupo['id'], [])
                        st.success(f"Todas as empresas foram removidas do grupo '{grupo['nome']}'.")
                        time.sleep(1)
                        st.rerun()
                    if col6.button("Excluir", icon="🗑️", key=f"del_g_{grupo['id']}", help="Excluir Grupo", type="secondary"):
                        if 'confirm_delete' not in st.session_state: st.session_state.confirm_delete = {}
                        st.session_state.confirm_delete[grupo['id']] = True
                        st.rerun()
                    
                    if st.session_state.get('confirm_delete', {}).get(grupo['id']):
                        st.warning(f"Tem certeza que quer excluir o grupo '{grupo['nome']}'? Esta ação não pode ser desfeita.")
                        del_col1, del_col2 = st.columns(2)
                        if del_col1.button("Sim, excluir", key=f"confirm_del_{grupo['id']}", type="primary"):
                            delete_grupo(grupo['id'])
                            st.session_state.editing_grupo_id = None 
                            st.session_state.confirm_delete.pop(grupo['id'], None)
                            st.rerun()
                        if del_col2.button("Não, cancelar", key=f"cancel_del_{grupo['id']}"):
                            st.session_state.confirm_delete.pop(grupo['id'], None)
                            st.rerun()

# PÁGINA DE AGENDAMENTOS ATUALIZADA
def pagina_agendamentos():
    st.markdown("<h1><i class='fa-solid fa-calendar-days'></i> Agendamentos</h1>", unsafe_allow_html=True)
    st.info("Crie, edite e gerencie os agendamentos das consultas (exceto Caixa Postal e-CAC).")

    if 'editing_agendamento_id' not in st.session_state:
        st.session_state.editing_agendamento_id = None

    agend_id_para_editar = st.session_state.editing_agendamento_id
    
    # Formulário de Edição
    if agend_id_para_editar:
        with sqlite3.connect(DB_FILE) as conn:
            conn.row_factory = sqlite3.Row
            agend_data = conn.execute("SELECT * FROM agendamentos WHERE id = ?", (agend_id_para_editar,)).fetchone()
            grupos_do_agendamento = get_grupos_do_agendamento(agend_id_para_editar)

        st.subheader(f"Editando Agendamento: {agend_data['nome_agendamento']}")
        
        grupos = get_grupos()
        grupos_map = {g['nome']: g['id'] for g in grupos}
        grupos_map_inverso = {g['id']: g['nome'] for g in grupos}
        opcoes_grupos = list(grupos_map.keys())

        config_salva = json.loads(agend_data['consultas_config'] or '{}')
        grupos_selecionados_default = [grupos_map_inverso[gid] for gid in grupos_do_agendamento if gid in grupos_map_inverso]
        
        with st.form("form_edit_agendamento"):
            nome_agendamento = st.text_input("Nome do Agendamento*", value=agend_data['nome_agendamento'])
            emails = st.text_input("E-mails para notificação*", value=agend_data['emails_notificacao'])
            
            st.markdown("**Quais consultas realizar para este agendamento?**")
            consultas_agendaveis = {k: v for k, v in TIPOS_CONSULTA.items() if k != 'caixa_postal_ecac'}
            cols_consultas = st.columns(len(consultas_agendaveis))
            consultas_config = {}
            for i, (key, data) in enumerate(consultas_agendaveis.items()):
                consultas_config[key] = cols_consultas[i].checkbox(data['desc'], value=config_salva.get(key, False), key=f"edit_agend_{key}")
            
            # MODIFICADO: Adiciona checkbox condicional para análise detalhada na edição
            if consultas_config.get('cnd_estadual'):
                consultas_config['cnd_estadual_detalhada'] = st.checkbox(
                    "Fazer análise detalhada da CND Estadual (SEFAZ-MG) em caso de irregularidade?",
                    value=config_salva.get('cnd_estadual_detalhada', False),
                    key="edit_agend_cnd_estadual_detalhada",
                    help="Se a CND Estadual for irregular, o sistema consultará o CADIN-MG e Parcelamentos para encontrar o motivo."
                )

            st.markdown("**Aplicar agendamento para quais grupos de empresas?**")
            selecoes_grupos = st.multiselect("Selecione os grupos*", options=opcoes_grupos, default=grupos_selecionados_default)
            
            dia_do_mes = st.number_input("Dia do mês para consulta*", min_value=1, max_value=28, value=agend_data['dia_do_mes'])
            
            col_save, col_cancel = st.columns(2)
            if col_save.form_submit_button("💾 Salvar Alterações", type="primary", use_container_width=True):
                grupo_ids_selecionados = [grupos_map[s] for s in selecoes_grupos]
                if nome_agendamento and emails and grupo_ids_selecionados:
                    update_agendamento(agend_id_para_editar, nome_agendamento, emails, dia_do_mes, consultas_config, grupo_ids_selecionados)
                    st.success("Agendamento atualizado com sucesso!")
                    st.session_state.editing_agendamento_id = None
                    time.sleep(1)
                    st.rerun()
                else:
                    st.error("Preencha todos os campos obrigatórios.")
            
            if col_cancel.form_submit_button("Cancelar Edição", use_container_width=True):
                st.session_state.editing_agendamento_id = None
                st.rerun()
        st.markdown("---")


    st.subheader("Agendamentos Ativos")
    agendamentos = get_agendamentos()
    if not agendamentos:
        st.info("Nenhum agendamento criado.")
    else:
        for agend in agendamentos:
            with st.container(border=True):
                col1, col2, col3, col4 = st.columns([0.5, 0.15, 0.15, 0.2])
                status = "🟢 Ativo" if agend['ativo'] else "🔴 Pausado"
                col1.markdown(f"**{agend['nome_agendamento']}** ({status})")
                col1.caption(f"Envia para: {agend['emails_notificacao']}")
                
                if col2.button("Editar", key=f"edit_{agend['id']}"):
                    st.session_state.editing_agendamento_id = agend['id']
                    st.rerun()
                
                if col3.button("Pausar" if agend['ativo'] else "Ativar", key=f"toggle_{agend['id']}"):
                    toggle_agendamento_ativo(agend['id'], 0 if agend['ativo'] else 1)
                    st.rerun()
                
                if col4.button("Excluir", icon="🗑️", key=f"delete_agend_{agend['id']}", type="secondary"):
                    delete_agendamento(agend['id'])
                    st.rerun()

    with st.expander("➕ Novo Agendamento"):
        grupos = get_grupos()
        if not grupos:
            st.warning("Nenhum grupo criado. Vá para a página 'Grupos' para criar um.")
        else:
            grupos_map = {g['nome']: g['id'] for g in grupos}
            opcoes_grupos = list(grupos_map.keys())
            with st.form("form_agendamento", clear_on_submit=True):
                nome_agendamento = st.text_input("Nome do Agendamento*", placeholder="Ex: Verificação Fiscal Clientes Mensais")
                emails = st.text_input("E-mails para notificação* (separados por vírgula)")
                
                st.markdown("**Quais consultas realizar para este agendamento?**")
                consultas_agendaveis = {k: v for k, v in TIPOS_CONSULTA.items() if k != 'caixa_postal_ecac'}
                cols_consultas = st.columns(len(consultas_agendaveis))
                consultas_config = {}
                for i, (key, data) in enumerate(consultas_agendaveis.items()):
                    consultas_config[key] = cols_consultas[i].checkbox(data['desc'], value=True, key=f"agend_{key}")
                
                # MODIFICADO: Adiciona checkbox condicional para análise detalhada no novo agendamento
                if consultas_config.get('cnd_estadual'):
                    consultas_config['cnd_estadual_detalhada'] = st.checkbox(
                        "Fazer análise detalhada da CND Estadual (SEFAZ-MG) em caso de irregularidade?",
                        value=False,
                        key="agend_cnd_estadual_detalhada",
                        help="Se a CND Estadual for irregular, o sistema consultará o CADIN-MG e Parcelamentos para encontrar o motivo."
                    )

                st.markdown("**Aplicar agendamento para quais grupos de empresas?**")
                selecoes_grupos = st.multiselect("Selecione os grupos de empresas*", options=opcoes_grupos)
                
                f_col1, f_col2 = st.columns(2)
                frequencia = f_col1.selectbox("Frequência*", ["Mensal"])
                dia_do_mes = f_col2.number_input("Dia do mês para consulta*", min_value=1, max_value=28, value=15)
                
                if st.form_submit_button("💾 Salvar Agendamento", type="primary", use_container_width=True):
                    grupo_ids_selecionados = [grupos_map[s] for s in selecoes_grupos]
                    if nome_agendamento and emails and grupo_ids_selecionados:
                        with sqlite3.connect(DB_FILE) as conn:
                            c = conn.cursor()
                            c.execute("INSERT INTO agendamentos (nome_agendamento, emails_notificacao, frequencia, dia_do_mes, consultas_config) VALUES (?, ?, ?, ?, ?)",
                                      (nome_agendamento, emails, frequencia, dia_do_mes, json.dumps(consultas_config)))
                            agendamento_id = c.lastrowid
                            for g_id in grupo_ids_selecionados:
                                c.execute("INSERT INTO agendamento_grupo (agendamento_id, grupo_id) VALUES (?, ?)", (agendamento_id, g_id))
                            conn.commit()
                        st.success("Agendamento criado com sucesso!")
                        st.rerun()
                    else:
                        st.error("Preencha todos os campos obrigatórios e selecione ao menos um grupo.")

def pagina_dossie_empresa():
    empresa_id = st.session_state.get('dossie_empresa_id')

    # Roteador de segurança para garantir que não cheguemos aqui sem um ID.
    if not empresa_id:
        st.session_state.pagina_selecionada = '🏢 Empresas'
        # Usamos st.stop() para interromper a execução de forma limpa antes de um rerun.
        st.stop()
        st.rerun()

    # --- NOVO LAYOUT ESTÁVEL ---
    # 1. O botão "Voltar" é o primeiro elemento e sempre existe, evitando duplicidade.
    if st.button("⬅️ Voltar para a Lista de Empresas"):
        st.session_state.pagina_selecionada = '🏢 Empresas'
        st.session_state.pop('dossie_empresa_id', None)
        st.rerun()
        return # Garante que nada mais seja executado após clicar em voltar

    # 2. Tenta carregar os dados da empresa
    dossie = get_dossie_data(empresa_id)

    # 3. Renderiza o conteúdo ou a mensagem de erro, mas nunca os dois juntos.
    if not dossie or not dossie.get('info'):
        st.error(f"Não foi possível carregar os dados para a empresa com ID {empresa_id}. Ela pode ter sido removida.")
    else:
        # Se os dados foram carregados com sucesso, renderiza o dossiê
        st.markdown(f"<h1><i class='fa-solid fa-folder-open'></i> Dossiê: {dossie['info']['razao_social']}</h1>", unsafe_allow_html=True)
        st.caption(f"**CNPJ:** {dossie['info']['cnpj']} | **CEP:** {dossie['info']['cep'] or 'Não informado'}")
        st.markdown("---")

        for tipo, resultado in dossie['resultados'].items():
            with st.expander(f"**{TIPOS_CONSULTA[tipo]['desc']}**", expanded=True):
                if resultado is None:
                    st.info("Nenhuma consulta realizada para este tipo.")
                    continue
                
                if "Erro" in resultado:
                    st.error(resultado["Erro"])
                    continue

                col1, col2 = st.columns(2)
                
                if tipo == "cnd_federal":
                    col1.metric("Situação", resultado.get('Situação', 'N/A'))
                    col2.metric("Validade", resultado.get('Validade', 'N/A'))
                    st.text_area("Tipo", value=resultado.get('Tipo', 'N/A'), disabled=True, key=f"dossie_{tipo}_tipo")
                    st.text_area("Interpretação", value=resultado.get('Interpretação', 'N/A'), disabled=True, key=f"dossie_{tipo}_interp")
                    st.text_area("Pendências (se houver)", value=resultado.get('PENDÊNCIAS', 'N/A'), disabled=True, height=200, key=f"dossie_{tipo}_pend")
                    if resultado.get('Link Certidão', '-') != '-':
                        st.link_button("Acessar Comprovante", resultado['Link Certidão'])

                elif tipo == "simples_nacional":
                    col1.metric("Situação Atual", resultado.get('Situação Atual', 'N/A'))
                    col2.metric("Data da Consulta", resultado.get('Data da Consulta', 'N/A'))
                    st.text_area("Interpretação", value=resultado.get('Interpretação', 'N/A'), disabled=True, key=f"dossie_{tipo}_interp")
                    st.text_area("Histórico", value=resultado.get('Histórico de Desenquadramentos', '-'), disabled=True, key=f"dossie_{tipo}_hist")
                    if resultado.get('Link Consulta', '-') != '-':
                        st.link_button("Acessar Comprovante", resultado['Link Consulta'])

                elif tipo == "cnd_fgts":
                    col1.metric("Situação", resultado.get('Situação', 'N/A'))
                    col2.metric("Validade", f"{resultado.get('Validade Início', 'N/A')} a {resultado.get('Validade Fim', 'N/A')}")
                    st.text_area("Interpretação", value=resultado.get('Interpretação', 'N/A'), disabled=True, key=f"dossie_{tipo}_interp")
                    if resultado.get('Link CRF', '-') != '-':
                        st.link_button("Acessar CRF", resultado['Link CRF'])
                
                elif tipo == "cnd_trabalhista":
                    col1.metric("Situação", resultado.get('Situação', 'N/A'))
                    col2.metric("Validade", resultado.get('Validade', 'N/A'))
                    st.text_area("Interpretação", value=resultado.get('Interpretação', 'N/A'), disabled=True, key=f"dossie_{tipo}_interp")
                    st.text_area("PENDÊNCIAS / PROCESSOS", value=resultado.get('PENDÊNCIAS / PROCESSOS', 'N/A'), disabled=True, key=f"dossie_{tipo}_detalhe")
                    if resultado.get('Link Certidão', '-') != '-':
                        st.link_button("Acessar Certidão", resultado['Link Certidão'])

                else: # Genérico para CND Estadual e outros futuros
                    col1.metric("Situação", resultado.get('Situação', 'N/A'))
                    col2.metric("Validade", resultado.get('Validade', 'N/A'))
                    st.text_area("Interpretação", value=resultado.get('Interpretação', 'N/A'), disabled=True, key=f"dossie_{tipo}_interp", height=100)
                    st.text_area("Pendências", value=resultado.get('PENDÊNCIAS', 'N/A'), disabled=True, key=f"dossie_{tipo}_pend", height=200)
                    if resultado.get('Link Certidão', '-') != '-':
                        st.link_button("Acessar Certidão", resultado['Link Certidão'])

def pagina_status_consultas():
    st.markdown("<h1><i class='fa-solid fa-satellite-dish'></i> Status das Consultas</h1>", unsafe_allow_html=True)

    st.markdown("---")
    with st.expander("⚡ Status dos Disjuntores (Circuit Breakers)"):
        breakers = get_circuit_breakers_status()
        if not breakers:
            st.info("Nenhum disjuntor monitorado no momento.")
        else:
            st.caption("Aqui você pode monitorar e resetar os disjuntores que pausam as consultas após falhas repetidas.")
            for cb in breakers:
                col1, col2, col3 = st.columns([2, 2, 1])
                
                nome_amigavel = TIPOS_CONSULTA.get(cb['tipo_consulta'], {}).get('desc', cb['tipo_consulta'])
                col1.markdown(f"**{nome_amigavel}**")
                
                is_open = cb['open_until'] and datetime.strptime(cb['open_until'], '%Y-%m-%d %H:%M:%S') > datetime.now()
                if is_open:
                    tempo_restante = datetime.strptime(cb['open_until'], '%Y-%m-%d %H:%M:%S') - datetime.now()
                    minutos, segundos = divmod(int(tempo_restante.total_seconds()), 60)
                    status_text = f"🔴 **ABERTO** (Pausado por mais {minutos}m {segundos}s)"
                    col2.error(status_text)
                    if col3.button("Resetar", key=f"reset_cb_{cb['tipo_consulta']}", type="primary"):
                        reset_circuit_breaker(cb['tipo_consulta'])
                        st.success(f"Disjuntor para '{nome_amigavel}' foi resetado!")
                        time.sleep(1)
                        st.rerun()
                else:
                    status_text = f"🟢 **FECHADO** (Falhas consecutivas: {cb['consecutive_failures']})"
                    col2.success(status_text)
    st.markdown("---")

    filtros = st.session_state.get('filter_criteria')
    if filtros:
        st.info(f"Mostrando empresas com pendências em **{TIPOS_CONSULTA[filtros['tipo_consulta']]['desc']}**.")
        if st.button("🧹 Limpar Filtro e Ver Todos"):
            del st.session_state.filter_criteria
            st.rerun()

    st.markdown("Acompanhe o progresso das tarefas de consulta geradas pelos agendamentos.")
    
    if st.button("Limpar Histórico de Tarefas", type="secondary", help="Apaga todas as tarefas da fila para permitir novos testes."):
        limpar_historico_tarefas()
        st.rerun()
        
    with sqlite3.connect(DB_FILE) as conn:
        base_query = """
            SELECT t.id as 'ID', e.razao_social as 'Empresa', t.tipo_consulta as 'Consulta', t.status as 'Status',
                   t.ultima_situacao as 'Resultado', t.data_agendada as 'Data Alvo', t.ultima_tentativa as 'Última Tentativa',
                   t.tentativas as 'Tentativas', t.detalhes_erro as 'Erro'
            FROM tarefas_consulta t JOIN empresas e ON t.empresa_id = e.id
        """
        params = []
        
        if filtros:
            where_clause = """
                WHERE t.id IN (
                    SELECT MAX(sub.id) FROM tarefas_consulta sub
                    WHERE sub.tipo_consulta = ? AND sub.ultima_situacao = ?
                    GROUP BY sub.empresa_id
                )
            """
            base_query += where_clause
            params = [filtros['tipo_consulta'], filtros['ultima_situacao']]
        
        base_query += " ORDER BY t.ultima_tentativa DESC, t.id DESC LIMIT 500"
        df = pd.read_sql_query(base_query, conn, params=params)

    if df.empty:
        st.info("Nenhuma tarefa de consulta foi encontrada com os critérios atuais.")
    else:
        st.dataframe(df, use_container_width=True, hide_index=True)
        if st.button("🔄 Atualizar Status"):
            st.rerun()

def pagina_documentos():
    st.markdown("<h1><i class='fa-solid fa-file-contract'></i> Gestão de Documentos e Licenças</h1>", unsafe_allow_html=True)

    empresa_id_gerenciada = st.session_state.get('managing_docs_for_empresa_id')

    if empresa_id_gerenciada:
        with sqlite3.connect(DB_FILE) as conn:
            conn.row_factory = sqlite3.Row
            empresa_info = conn.execute("SELECT razao_social FROM empresas WHERE id = ?", (empresa_id_gerenciada,)).fetchone()
        
        st.subheader(f"Gerenciando Documentos de: {empresa_info['razao_social']}")

        if st.button("⬅️ Voltar para a lista de empresas"):
            del st.session_state['managing_docs_for_empresa_id']
            st.rerun()

        st.markdown("---")
        
        with st.expander("➕ Adicionar Novo Documento"):
            with st.form("form_novo_documento", clear_on_submit=True):
                tipo_doc = st.text_input("Tipo de Documento*", placeholder="Ex: Alvará de Funcionamento")
                vencimento_doc = st.date_input("Data de Vencimento*", min_value=datetime.now().date())
                descricao_doc = st.text_area("Descrição (Opcional)")
                arquivo_doc = st.file_uploader("Anexar Arquivo (PDF)", type=['pdf'])
                
                if st.form_submit_button("Salvar Documento", type="primary"):
                    if tipo_doc and vencimento_doc and arquivo_doc:
                        file_path = DOCUMENTOS_DIR / f"emp_{empresa_id_gerenciada}_{arquivo_doc.name}"
                        with open(file_path, "wb") as f:
                            f.write(arquivo_doc.getbuffer())
                        
                        add_documento(empresa_id_gerenciada, tipo_doc, descricao_doc, vencimento_doc.strftime('%Y-%m-%d'), str(file_path))
                        st.success("Documento salvo com sucesso!")
                        time.sleep(1)
                        st.rerun()
                    else:
                        st.error("Preencha todos os campos obrigatórios (*) e anexe o arquivo.")

        st.markdown("---")
        st.subheader("Documentos Cadastrados")
        
        documentos = get_documentos_da_empresa(empresa_id_gerenciada)
        if not documentos:
            st.info("Nenhum documento cadastrado para esta empresa.")
        else:
            for doc in documentos:
                with st.container(border=True):
                    venc_dt = datetime.strptime(doc['data_vencimento'], '%Y-%m-%d').date()
                    hoje = datetime.now().date()
                    delta = (venc_dt - hoje).days
                    
                    cor_status = "green"
                    if delta < 0: cor_status = "red"
                    elif delta <= 60: cor_status = "orange"
                    
                    col1, col2, col3, col4 = st.columns([0.4, 0.3, 0.15, 0.15])
                    col1.markdown(f"**{doc['tipo_documento']}**")
                    col1.caption(doc['descricao'] or "Sem descrição")
                    
                    col2.markdown(f"Vencimento: <span style='color:{cor_status}; font-weight:bold;'>{venc_dt.strftime('%d/%m/%Y')}</span>", unsafe_allow_html=True)
                    
                    with open(doc['arquivo_path'], "rb") as pdf_file:
                        col3.download_button(
                            label="Baixar PDF",
                            data=pdf_file,
                            file_name=os.path.basename(doc['arquivo_path']),
                            mime='application/octet-stream',
                            key=f"down_{doc['id']}",
                            use_container_width=True
                        )
                    
                    col4.button("Excluir", key=f"del_doc_{doc['id']}", on_click=delete_documento, args=(doc['id'],), type="secondary", use_container_width=True)
    else:
        st.info("Selecione uma empresa na página '🏢 Empresas' e clique em 'Gerenciar Docs' para começar.")
        empresas = get_empresas()
        if not empresas:
            st.warning("Nenhuma empresa cadastrada. Adicione uma na página de Empresas.")
        else:
            for empresa in empresas:
                with st.container(border=True):
                    col1, col2 = st.columns([0.8, 0.2])
                    col1.markdown(f"**{empresa['razao_social']}**")
                    col1.caption(f"CNPJ: {empresa['cnpj']}")
                    if col2.button("Gerenciar Documentos", key=f"manage_docs_list_{empresa['id']}", use_container_width=True):
                        st.session_state.managing_docs_for_empresa_id = empresa['id']
                        st.rerun()

def pagina_caixa_postal():
    st.markdown("<h1><i class='fa-solid fa-inbox'></i> Caixa Postal e-CAC</h1>", unsafe_allow_html=True)
    st.info("Gerencie as mensagens da Caixa Postal do e-CAC de suas empresas.")

    empresas = get_empresas()
    if not empresas:
        st.warning("Nenhuma empresa cadastrada.")
        return
        
    empresa_map = {f"{e['razao_social']} ({e['cnpj']})": e['id'] for e in empresas}
    empresa_selecionada_nome = st.selectbox("Selecione uma empresa para ver as mensagens", options=empresa_map.keys())
    
    if not empresa_selecionada_nome:
        return
        
    empresa_selecionada_id = empresa_map[empresa_selecionada_nome]

    st.markdown("---")

    tab1, tab2 = st.tabs(["Mensagens Não Lidas", "Todas as Mensagens"])

    with tab1:
        mensagens_nao_lidas = get_caixa_postal_nao_lidas(empresa_selecionada_id)
        if not mensagens_nao_lidas:
            st.success("Nenhuma mensagem não lida encontrada para esta empresa.")
        else:
            st.subheader("Mensagens Não Lidas")
            for msg in mensagens_nao_lidas:
                data_envio = datetime.strptime(msg['envio_data'], '%Y-%m-%d').strftime('%d/%m/%Y')
                exp_title = f"🔴 {msg['assunto']} (Recebido em: {data_envio})"
                
                with st.expander(exp_title):
                    st.markdown(f"**De:** {msg['remetente']}")
                    st.markdown(f"**ID da Mensagem:** {msg['id_mensagem_api']}")
                    st.markdown("---")
                    st.markdown(msg['conteudo_html'], unsafe_allow_html=True)
                    st.markdown("---")
                    if st.button("Marcar como Lido", key=f"mark_read_{msg['id']}", type="primary"):
                        marcar_mensagem_como_lida(msg['id'])
                        st.rerun()
    
    with tab2:
        todas_mensagens = get_caixa_postal_todas(empresa_selecionada_id)
        if not todas_mensagens:
            st.info("Nenhuma mensagem encontrada para esta empresa.")
        else:
            st.subheader("Histórico Completo de Mensagens")
            for msg in todas_mensagens:
                data_envio = datetime.strptime(msg['envio_data'], '%Y-%m-%d').strftime('%d/%m/%Y')
                status_icon = "🔴" if not msg['marcada_como_lida_usuario'] else "✅"
                exp_title = f"{status_icon} {msg['assunto']} (Recebido em: {data_envio})"
                
                with st.expander(exp_title):
                    st.markdown(f"**De:** {msg['remetente']}")
                    st.markdown(f"**Status no Sistema:** {'Não Lida' if not msg['marcada_como_lida_usuario'] else 'Marcada como Lida'}")
                    st.markdown("---")
                    st.markdown(msg['conteudo_html'], unsafe_allow_html=True)

# =============================================
# ROTEAMENTO E EXECUÇÃO PRINCIPAL
# =============================================

def main():
    aplicar_estilo_customizado()
    st.sidebar.image("https://i.ibb.co/DgpZW6HW/LOGO-preto-vazado.png", width=150)
    st.sidebar.title("Navegação")
    
    paginas = {
        "📊 Dashboard": pagina_dashboard,
        "🏢 Empresas": pagina_empresas,
        "🗂️ Grupos": pagina_grupos,
        "🗂️ Documentos": pagina_documentos,
        "📬 Caixa Postal e-CAC": pagina_caixa_postal,
        "⏳ Agendamentos": pagina_agendamentos,
        "🚀 Consultas Sob Demanda": pagina_consultas_avulsas,
        "📡 Status das Consultas": pagina_status_consultas,
        "📄 Dossiê da Empresa": pagina_dossie_empresa 
    }
    
    if 'pagina_selecionada' not in st.session_state:
        st.session_state.pagina_selecionada = "📊 Dashboard"

    def navigate_to(page):
        st.session_state.pagina_selecionada = page
        st.session_state.pop('filter_criteria', None)
        if page != '📄 Dossiê da Empresa':
            st.session_state.pop('dossie_empresa_id', None)
        if page != '🗂️ Documentos':
            st.session_state.pop('managing_docs_for_empresa_id', None)
        if page != '⏳ Agendamentos':
            st.session_state.pop('editing_agendamento_id', None)
        if page != '🗂️ Grupos':
            st.session_state.pop('editing_grupo_id', None)

    paginas_visiveis = ["📊 Dashboard", "🏢 Empresas", "🗂️ Grupos", "🗂️ Documentos", "📬 Caixa Postal e-CAC", "⏳ Agendamentos", "🚀 Consultas Sob Demanda", "📡 Status das Consultas"]
    for pagina_nome in paginas_visiveis:
        st.sidebar.button(pagina_nome, use_container_width=True, key=f"nav_{pagina_nome}", on_click=navigate_to, args=(pagina_nome,))

    st.sidebar.markdown("---")
    st.sidebar.info("O sistema processa as consultas em segundo plano de forma lenta e controlada.")
    st.sidebar.markdown("**Versão:** 11.0.0") # Versão atualizada
    
    # --- ROTEAMENTO CENTRALIZADO E SEGURO ---
    pagina_atual = st.session_state.pagina_selecionada

    # Validação para páginas que dependem de um ID
    if pagina_atual == '📄 Dossiê da Empresa' and not st.session_state.get('dossie_empresa_id'):
        # Se tentou acessar o dossiê sem um ID, volta para a lista de empresas
        st.session_state.pagina_selecionada = '🏢 Empresas'
        st.rerun()
    elif pagina_atual == '🗂️ Documentos' and not st.session_state.get('managing_docs_for_empresa_id'):
        # Lógica similar para a página de documentos, se necessário no futuro
        pass
    
    # Executa a página selecionada
    page_func = paginas.get(st.session_state.pagina_selecionada)
    if page_func:
        page_func()
    else:
        # Fallback para o dashboard se a página não existir
        st.session_state.pagina_selecionada = "📊 Dashboard"
        st.rerun()


if __name__ == "__main__":
    init_db()
    
    if 'scheduler' not in st.session_state:
        scheduler = BackgroundScheduler(daemon=True, timezone='America/Sao_Paulo')
        scheduler.add_job(master_scheduler_job, 'interval', minutes=1, id='master_scheduler')
        scheduler.add_job(ecac_scheduler_job, 'interval', minutes=60, id='ecac_scheduler')
        scheduler.add_job(consulta_worker_job, 'interval', seconds=45, id='consulta_worker')
        scheduler.add_job(email_reporter_job, 'interval', minutes=5, id='email_reporter')
        scheduler.add_job(registration_worker_job, 'interval', seconds=10, id='registration_worker')
        scheduler.add_job(circuit_breaker_reset_job, 'interval', minutes=10, id='circuit_breaker_reset_job')
        scheduler.start()
        st.session_state['scheduler'] = scheduler
        print("Scheduler iniciado com todos os jobs.")
    
    main()
