"""
services/diario_bordo.py
=======================
Camada de dados do **Diário de Bordo** — leitura e escrita na planilha do
Google Sheets que guarda o controle de frequência (faltas, atestados,
suspensões, licenças e demais afastamentos da operação).

Versão: 1.1.0
Autor: TOTALE Tecnologia

Motivo deste módulo
-------------------
O Diário de Bordo é o registro de campo da frequência: cada lançamento
(técnico, base, tipo de ocorrência, período, situação e observações) é gravado
em uma planilha corporativa compartilhada, de onde a página também relê o
histórico. Centralizar aqui a conversa com o Google Sheets evita que a página
reimplemente a autenticação gspread e mantém as regras de sanitização ( Formula
Injection ) num só lugar — exatamente como ``services/gestao_ativos`` já faz com
a base de ativos.

Regras:
* nenhuma dependência de Streamlit no corpo — ``st`` só é tocado sob demanda para
  ler os segredos ( ``st.secrets['gcp_service_account']`` );
* leitura e escrita **nunca** levantam exceção para a UI: em falha devolvem um
  ``DataFrame`` vazio (ou ``False``) acompanhados de uma mensagem amigável;
* toda célula é sanitizada antes de ir para a planilha (neutraliza ``=``/``+``/
  ``-``/``@`` no início, que viram fórmulas no Sheets);
* o schema canônico das colunas vive em :data:`COLUNAS_DIARIO`.
"""

from __future__ import annotations

import logging
import secrets
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from config.settings import obter_sheet_id_diario

logger = logging.getLogger(__name__)

FUSO_OPERACAO = ZoneInfo("America/Sao_Paulo")


def agora_operacao() -> datetime:
    """Instante atual no fuso da operação, independente do servidor."""
    return datetime.now(FUSO_OPERACAO)


VERSAO_DIARIO_DADOS = "1.1.0"

#: Aba de destino na planilha do Diário de Bordo.
SHEET_ABA_DIARIO = "diario_de_bordo"

#: Schema canônico dos registros (ordem das colunas na planilha).
COLUNAS_DIARIO: tuple[str, ...] = (
    "ID",
    "Data/Hora",
    "Técnico",
    "Base",
    "Tipo",
    "Data Início",
    "Data Fim",
    "Situação",
    "Responsável",
    "Observações",
    "Atualizado em",
)

#: Valores de domínio usados nos formulários da página.
TIPOS_PADRAO: tuple[str, ...] = (
    "Falta",
    "Falta Justificada",
    "Atestado",
    "Suspensão",
    "Licença",
    "Férias",
    "Folga",
    "Outros",
)
SITUACOES_PADRAO: tuple[str, ...] = ("Aberto", "Em análise", "Resolvido")

#: Bases sugeridas quando não há histórico para deduzir.
BASES_COMUNS: tuple[str, ...] = (
    "CAPITAL",
    "GRANDE SP",
    "INTERIOR",
    "LITORAL",
    "SUL",
)

_CLIENTE_GSPREAD: Any = None


# ====================================================
# 🔐 BLOCO 1: AUTENTICAÇÃO (gspread, sob demanda)
# ====================================================
def _ler_credenciais() -> dict[str, Any]:
    """Credenciais da service account a partir de ``st.secrets`` (sem hardcode)."""
    try:
        import streamlit as st

        segredos = getattr(st, "secrets", None)
        if segredos and "gcp_service_account" in segredos:
            return dict(segredos["gcp_service_account"])
    except Exception:  # pragma: no cover - fora do runtime do Streamlit
        logger.debug("st.secrets indisponível para o Diário de Bordo.", exc_info=True)
    return {}


def _obter_cliente_gspread() -> Any:
    """Cliente gspread autenticado (singleton de processo)."""
    global _CLIENTE_GSPREAD
    if _CLIENTE_GSPREAD is not None:
        return _CLIENTE_GSPREAD
    try:
        import gspread
        from google.oauth2.service_account import Credentials
    except Exception as exc:  # pragma: no cover - depende do ambiente
        raise RuntimeError("Bibliotecas gspread/google-auth indisponíveis no ambiente.") from exc

    info = _ler_credenciais()
    if not info:
        raise RuntimeError(
            "Credenciais do Google não configuradas (adicione [gcp_service_account] em st.secrets)."
        )
    # Corrige newlines escapados de secrets.toml.
    if "private_key" in info:
        info = dict(info)
        info["private_key"] = str(info["private_key"]).replace("\\n", "\n")

    escopos = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(info, scopes=escopos)
    _CLIENTE_GSPREAD = gspread.authorize(creds)
    return _CLIENTE_GSPREAD


def _obter_aba() -> Any:
    """Devolve a aba do Diário, criando-a (com cabeçalho) se não existir."""
    sheet_id = obter_sheet_id_diario()
    if not sheet_id:
        raise RuntimeError("Planilha do Diário de Bordo não configurada (defina SHEET_ID_DIARIO).")
    from gspread.exceptions import WorksheetNotFound

    cliente = _obter_cliente_gspread()
    planilha = cliente.open_by_key(sheet_id)
    try:
        return planilha.worksheet(SHEET_ABA_DIARIO)
    except WorksheetNotFound:
        ws = planilha.add_worksheet(title=SHEET_ABA_DIARIO, rows=1000, cols=len(COLUNAS_DIARIO))
        ws.append_row(list(COLUNAS_DIARIO), value_input_option="RAW")
        return ws


# ====================================================
# 🧹 BLOCO 2: SANITIZAÇÃO (Formula Injection)
# ====================================================
_PREFIXOS_PERIGOSOS = ("=", "+", "-", "@", "\t", "\r")


def _sanitizar_celula(valor: Any) -> str:
    """Sanitiza célula e neutraliza injeção de fórmula no Sheets."""
    if valor is None:
        return ""
    if isinstance(valor, float) and pd.isna(valor):
        return ""
    texto = str(valor).strip()
    if texto and texto[0] in _PREFIXOS_PERIGOSOS:
        texto = "'" + texto
    return texto


def _limpar_celula(valor: Any) -> str:
    """Normaliza célula lida da planilha (NaN/tokens vazios viram '' string)."""
    if valor is None:
        return ""
    if isinstance(valor, float) and pd.isna(valor):
        return ""
    texto = str(valor).strip()
    return "" if texto.lower() in {"nan", "none", "null", "nat"} else texto


def gerar_id() -> str:
    """Identificador estável e único para um lançamento (prefixo DB + timestamp + seq)."""
    return f"DB{agora_operacao():%Y%m%d%H%M%S}{secrets.randbelow(1000):03d}"


# ====================================================
# 📖 BLOCO 3: LEITURA
# ====================================================
def ler_registros() -> tuple[pd.DataFrame, str | None]:
    """Lê todos os registros do Diário.

    Devolve ``(DataFrame, erro)``: ``erro`` é ``None`` em sucesso ou uma
    mensagem amigável quando a planilha não está acessível. O DataFrame sempre
    traz as colunas canônicas de :data:`COLUNAS_DIARIO`.
    """
    vazio = pd.DataFrame(columns=list(COLUNAS_DIARIO))
    try:
        ws = _obter_aba()
        valores = ws.get_all_values()
        if not valores or len(valores) <= 1:
            return vazio, None

        cabecalho = valores[0]
        n = len(cabecalho)
        linhas = [(linha + [""] * n)[:n] for linha in valores[1:]]
        df = pd.DataFrame(linhas, columns=cabecalho)
        # Garante as colunas canônicas (e a ordem) mesmo que a aba mude.
        df = df.reindex(columns=list(COLUNAS_DIARIO), fill_value="")
        for coluna in df.columns:
            df[coluna] = df[coluna].map(_limpar_celula)
        df = df[df["ID"].astype(str).str.strip() != ""].reset_index(drop=True)
        return df, None
    except Exception as exc:
        logger.warning("Falha ao ler o Diário de Bordo: %s", exc)
        return vazio, (
            "Não foi possível carregar o Diário de Bordo. Verifique a conexão com o "
            "Google Sheets e se a planilha está compartilhada com a conta de serviço."
        )


def normalizar_ocorrencias(bruto: pd.DataFrame | None) -> pd.DataFrame:
    """Preserva o schema do Diário, que não exige Login nem usa Status da grade."""
    from services.absenteismo import calcular_dias
    from services.datas import converter_serie_datas

    df = (bruto.copy() if isinstance(bruto, pd.DataFrame) else pd.DataFrame())
    df = df.reindex(columns=list(COLUNAS_DIARIO), fill_value="")
    for coluna in COLUNAS_DIARIO:
        df[coluna] = df[coluna].map(_limpar_celula)
    df = df.loc[df["ID"].ne("")].reset_index(drop=True)
    df["_inicio"] = converter_serie_datas(df["Data Início"])
    df["_fim"] = converter_serie_datas(df["Data Fim"]).fillna(df["_inicio"])
    dias = [calcular_dias(ini, fim) for ini, fim in zip(df["_inicio"], df["_fim"])]
    df["Dias Corridos"] = [dia[0] for dia in dias]
    df["Dias Úteis"] = [dia[1] for dia in dias]
    return df


def bases_sugeridas(df: pd.DataFrame) -> list[str]:
    """Bases para o ``selectbox``: as já usadas no histórico + as comuns."""
    conhecidas: list[str] = []
    if df is not None and "Base" in df.columns:
        conhecidas = [b for b in df["Base"].astype(str).str.strip().tolist() if b]
    return sorted({*conhecidas, *BASES_COMUNS})


def tecnicos_sugeridos(df: pd.DataFrame) -> list[str]:
    """Técnicos para o ``selectbox``: os já usados no histórico (mais recentes primeiro)."""
    if df is None or "Técnico" not in df.columns:
        return []
    return [t for t in df["Técnico"].astype(str).str.strip().tolist() if t]


# ====================================================
# 📝 BLOCO 4: ESCRITA
# ====================================================
def registrar_ocorrencia(
    *,
    data_hora: str,
    tecnico: str,
    base: str,
    tipo: str,
    data_inicio: str,
    data_fim: str,
    situacao: str,
    responsavel: str,
    observacoes: str,
) -> tuple[bool, str | None]:
    """Grava um novo lançamento (falta/atestado/suspensão/...) no Diário.

    Devolve ``(sucesso, erro)``.
    """
    if not isinstance(tecnico, str) or not tecnico.strip():
        return False, "Informe o técnico."
    if tipo not in TIPOS_PADRAO:
        return False, "Tipo de ocorrência inválido."
    if situacao not in SITUACOES_PADRAO:
        return False, "Situação inválida."
    try:
        inicio = datetime.strptime(data_inicio, "%d/%m/%Y").date()
        fim = datetime.strptime(data_fim, "%d/%m/%Y").date()
    except (TypeError, ValueError):
        return False, "Informe datas válidas no formato DD/MM/AAAA."
    if fim < inicio:
        return False, "A data de fim não pode ser anterior à data de início."
    try:
        ws = _obter_aba()
        valores = ws.get_all_values()
        cabecalho = valores[0] if valores else list(COLUNAS_DIARIO)
        # Não escrever em uma estrutura desconhecida ou ambígua.
        if len(cabecalho) != len(set(cabecalho)) or not set(COLUNAS_DIARIO).issubset(cabecalho):
            return False, "Estrutura da planilha incompatível com o Diário de Bordo."
        if not valores:
            ws.append_row(cabecalho, value_input_option="RAW")
        agora = agora_operacao()
        linha = [
            gerar_id(),
            _sanitizar_celula(data_hora) or agora.strftime("%d/%m/%Y %H:%M"),
            _sanitizar_celula(tecnico),
            _sanitizar_celula(base),
            _sanitizar_celula(tipo),
            _sanitizar_celula(data_inicio),
            _sanitizar_celula(data_fim),
            _sanitizar_celula(situacao),
            _sanitizar_celula(responsavel),
            _sanitizar_celula(observacoes),
            agora.strftime("%d/%m/%Y %H:%M"),
        ]
        campos = dict(zip(COLUNAS_DIARIO, linha))
        ws.append_row([campos.get(coluna, "") for coluna in cabecalho], value_input_option="RAW")
        return True, None
    except Exception as exc:
        logger.warning("Falha ao registrar ocorrência: %s", exc)
        return False, f"Não foi possível registrar a ocorrência: {exc}"


def atualizar_situacao(id_registro: str, nova_situacao: str) -> tuple[bool, str | None]:
    """Atualiza a situação (e o carimbo) de um lançamento pelo ID.

    Devolve ``(sucesso, erro)``. Busca a linha pelo ``ID`` e grava a nova
    situação — usado pelo painel para marcar "Resolvido" sem reabrir a planilha.
    """
    if nova_situacao not in SITUACOES_PADRAO:
        return False, "Situação inválida."
    if not str(id_registro).strip():
        return False, "Informe o ID do registro."
    try:
        ws = _obter_aba()
        valores = ws.get_all_values()
        if not valores:
            return False, "Planilha vazia."
        cabecalho = valores[0]
        if "ID" not in cabecalho or "Situação" not in cabecalho:
            return False, "Estrutura da planilha incompatível com o Diário de Bordo."
        col_id = cabecalho.index("ID")
        col_sit = cabecalho.index("Situação")
        col_at = cabecalho.index("Atualizado em") if "Atualizado em" in cabecalho else None

        alvo = str(id_registro).strip()
        for i, linha in enumerate(valores[1:], start=2):
            if len(linha) > col_id and str(linha[col_id]).strip() == alvo:
                ws.update_cell(i, col_sit + 1, _sanitizar_celula(nova_situacao))
                if col_at is not None:
                    ws.update_cell(i, col_at + 1, agora_operacao().strftime("%d/%m/%Y %H:%M"))
                return True, None
        return False, f"Registro '{id_registro}' não encontrado."
    except Exception as exc:
        logger.warning("Falha ao atualizar situação: %s", exc)
        return False, f"Não foi possível atualizar a situação: {exc}"


__all__ = [
    "BASES_COMUNS",
    "COLUNAS_DIARIO",
    "SHEET_ABA_DIARIO",
    "SITUACOES_PADRAO",
    "TIPOS_PADRAO",
    "VERSAO_DIARIO_DADOS",
    "agora_operacao",
    "atualizar_situacao",
    "bases_sugeridas",
    "gerar_id",
    "ler_registros",
    "normalizar_ocorrencias",
    "registrar_ocorrencia",
    "tecnicos_sugeridos",
]
