"""
diario_bordo.py
===============
Diário de Bordo — controle de frequência (faltas, atestados, suspensões…) (v1.1.0)

O Diário de Bordo é o registro de campo da frequência da operação: supervisores e
RH lançam afastamentos (técnico, base, tipo de ocorrência, período, situação e
observações) diretamente em uma planilha do Google Sheets, e o painel relê o
histórico para filtragem, acompanhamento e exportação.

Estrutura (padrão de dashboard v3.7.0):
1. Registrar Ocorrência — formulário que grava na planilha;
2. Resumo — indicadores do recorte carregado;
3. Histórico — filtros, tabela corporativa e exportação;
4. Atualizar Situação — marcar "Resolvido" (ou outra situação) por registro.

A conversa com o Google Sheets vive em ``services/diario_bordo`` (camada
compartilhada), que degrada de forma amigável quando a planilha/credenciais não
estão configuradas — a tela continua utilizável para diagnóstico.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

import pandas as pd
import streamlit as st

from components.componentes import Cores, render_table_html
from components.dashboards import abrir_dashboard, fechar_dashboard, secao_exportacao
from components.kpi_cards import render_metric
from components.layout_pagina import render_chips, secao
from config.settings import URL_DIARIO_EDIT, obter_sheet_id_diario
from services import diario_bordo as svc
from services.diario_bordo import SITUACOES_PADRAO, TIPOS_PADRAO

logger = logging.getLogger(__name__)

VERSAO = "1.1.0"

#: Seções ancoradas do sumário (títulos usados em ``secao()``).
SECOES_PAGINA: tuple[str, ...] = (
    "Registrar Ocorrência",
    "Resumo",
    "Histórico",
    "Atualizar Situação",
)

_OPCAO_OUTRA_BASE = "➕ Outra base (informar)"


# ====================================================
# 🧰 BLOCO 1: HELPERS DE DATAS E FILTROS (puros)
# ====================================================
def _parsear_data(valor: Any) -> datetime | None:
    """Interpreta ``dd/mm/yyyy`` (ou ``dd/mm/yyyy HH:MM``) em ``datetime``; ``None`` se inválido."""
    texto = str(valor).strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S"):
        try:
            return datetime.strptime(texto, fmt)
        except ValueError:
            continue
    return None


def _ordenar_por_data(df: pd.DataFrame) -> pd.DataFrame:
    """Ordena pelo início do afastamento (ou lançamento) de forma decrescente."""
    if df is None or df.empty:
        return df
    coluna = "Data Início" if "Data Início" in df.columns else "Data/Hora"
    if coluna not in df.columns:
        return df
    chave = df[coluna].map(_parsear_data)
    return (
        df.assign(_ordem=chave)
        .sort_values("_ordem", ascending=False, na_position="last")
        .drop(columns="_ordem")
        .reset_index(drop=True)
    )


def _aplicar_filtros(
    df: pd.DataFrame,
    *,
    tecnicos: list[str],
    bases: list[str],
    tipos: list[str],
    situacoes: list[str],
    inicio,
    fim,
    termo: str,
) -> pd.DataFrame:
    """Aplica os filtros da seção Histórico sobre o DataFrame de registros."""
    if df is None or df.empty:
        return df

    if tecnicos:
        df = df[df["Técnico"].astype(str).str.upper().isin([t.upper() for t in tecnicos])]
    if bases:
        df = df[df["Base"].astype(str).str.upper().isin([b.upper() for b in bases])]
    if tipos:
        df = df[df["Tipo"].astype(str).str.upper().isin([t.upper() for t in tipos])]
    if situacoes:
        df = df[df["Situação"].astype(str).str.upper().isin([s.upper() for s in situacoes])]

    if inicio is not None or fim is not None:
        datas = (
            df["Data Início"].map(_parsear_data)
            if "Data Início" in df.columns
            else pd.Series([None] * len(df))
        )
        if inicio is not None:
            df = df[datas >= datetime.combine(inicio, datetime.min.time())]
        if fim is not None:
            df = df[datas <= datetime.combine(fim, datetime.max.time())]

    if termo:
        padrao = str(termo).strip().lower()
        mascara = (
            df["Observações"].astype(str).str.lower().str.contains(padrao, na=False)
            | df["Técnico"].astype(str).str.lower().str.contains(padrao, na=False)
            | df["Base"].astype(str).str.lower().str.contains(padrao, na=False)
        )
        df = df[mascara]
    return df.reset_index(drop=True)


def _regras_cor() -> dict[str, list[tuple[Any, str]]]:
    """Regras de cor para a tabela: tipo de ocorrência e situação em destaque."""
    return {
        "Tipo": [
            (lambda v, _=None: str(v).strip().upper() == "FALTA", Cores.ALERTA),
            (lambda v, _=None: str(v).strip().upper() == "SUSPENSÃO", Cores.ATENCAO),
        ],
        "Situação": [
            (lambda v, _=None: str(v).strip().upper() == "ABERTO", Cores.ALERTA),
            (lambda v, _=None: str(v).strip().upper() == "EM ANÁLISE", Cores.ATENCAO),
            (lambda v, _=None: str(v).strip().upper() == "RESOLVIDO", Cores.SUCESSO),
        ],
    }


# ====================================================
# 🪟 BLOCO 2: CORPO DA PÁGINA
# ====================================================
def _secao_registro(df: pd.DataFrame) -> None:
    """Formulário de lançamento de um afastamento (falta/atestado/suspensão/...) no Diário."""
    with secao(
        "Registrar Ocorrência",
        icone="edit_note",
        subtitulo="Registre faltas, atestados, suspensões e demais afastamentos.",
    ):
        opcoes_base = svc.bases_sugeridas(df) + [_OPCAO_OUTRA_BASE]
        with st.form("form_diario_bordo", clear_on_submit=True):
            c1, c2, c3 = st.columns(3, gap="medium")
            data_hora = c1.datetime_input(
                "Data/Hora do lançamento *", value=datetime.now(), key="db_data"
            )
            tecnico = c2.text_input("Técnico *", key="db_tec")
            base_sel = c3.selectbox("Base *", opcoes_base, key="db_base")
            base_txt = ""
            if base_sel == _OPCAO_OUTRA_BASE:
                base_txt = c3.text_input("Informe a base *", key="db_base_txt")

            c4, c5, c6 = st.columns(3, gap="medium")
            tipo = c4.selectbox("Tipo de ocorrência *", list(TIPOS_PADRAO), key="db_tipo")
            data_inicio = c5.date_input("Data de início *", value=date.today(), key="db_ini")
            data_fim = c6.date_input("Data de fim", value=None, key="db_fim")

            c7, c8 = st.columns(2, gap="medium")
            situacao = c7.selectbox("Situação", list(SITUACOES_PADRAO), index=0, key="db_sit")
            responsavel = c8.text_input("Responsável pelo registro *", key="db_resp")

            observacoes = st.text_area(
                "Observações",
                height=110,
                key="db_obs",
                placeholder="Motivo, CID, número do atestado, deferimento, etc.",
            )
            enviar = st.form_submit_button(
                "📝 Registrar ocorrência", type="primary", use_container_width=False
            )

        if enviar:
            base_final = (
                base_txt.strip() if base_sel == _OPCAO_OUTRA_BASE else (base_sel or "").strip()
            )
            tecnico_final = (tecnico or "").strip()
            responsavel_final = (responsavel or "").strip()
            faltando = [
                nome
                for nome, valor in (
                    ("Técnico", tecnico_final),
                    ("Base", base_final),
                    ("Tipo", tipo),
                    ("Data de início", data_inicio),
                    ("Responsável", responsavel_final),
                )
                if not valor
            ]
            if faltando:
                st.error(f"⛔ Campos obrigatórios: {', '.join(faltando)}.")
                return
            data_str = (
                data_hora.strftime("%d/%m/%Y %H:%M")
                if isinstance(data_hora, datetime)
                else str(data_hora)
            )
            ini_str = (
                data_inicio.strftime("%d/%m/%Y")
                if isinstance(data_inicio, date)
                else str(data_inicio)
            )
            fim_str = data_fim.strftime("%d/%m/%Y") if isinstance(data_fim, date) else ""
            sucesso, erro = svc.registrar_ocorrencia(
                data_hora=data_str,
                tecnico=tecnico_final,
                base=base_final,
                tipo=tipo,
                data_inicio=ini_str,
                data_fim=fim_str,
                situacao=situacao,
                responsavel=responsavel_final,
                observacoes=(observacoes or "").strip(),
            )
            if sucesso:
                st.success("✅ Ocorrência registrada no Diário de Bordo.")
                st.rerun()
            else:
                st.error(f"❌ {erro or 'Falha ao registrar a ocorrência.'}")


def _secao_resumo(df: pd.DataFrame) -> None:
    """Indicadores do recorte carregado (contagem por situação/tipo)."""
    with secao(
        "Resumo", icone="insights", subtitulo="Panorama dos afastamentos registrados no Diário."
    ):
        if df is None or df.empty:
            st.caption("Nenhuma ocorrência registrada ainda.")
            return
        total = len(df)
        abertos = int((df["Situação"].astype(str).str.upper() == "ABERTO").sum())
        andamento = int((df["Situação"].astype(str).str.upper() == "EM ANÁLISE").sum())
        resolvidos = int((df["Situação"].astype(str).str.upper() == "RESOLVIDO").sum())
        faltas = int((df["Tipo"].astype(str).str.upper() == "FALTA").sum())
        nao_resolvidos = total - resolvidos

        k1, k2, k3, k4, k5 = st.columns(5, gap="medium")
        render_metric(k1, "Total", total, "ocorrências no log", icone="📓", tema="azul")
        render_metric(k2, "Abertas", abertos, "sem resolução", icone="🔴", tema="vermelho")
        render_metric(k3, "Em análise", andamento, "sendo tratadas", icone="🟠", tema="laranja")
        render_metric(
            k4,
            "Resolvidas",
            resolvidos,
            f"{resolvidos / total * 100:.0f}% do total",
            icone="🟢",
            tema="verde",
        )
        render_metric(k5, "Faltas", faltas, "tipo Falta", icone="⚠️", tema="roxo")

        resolvido_pct = (resolvidos / total * 100) if total else 0.0
        st.progress(
            min(resolvido_pct / 100.0, 1.0),
            text=f"{resolvido_pct:.0f}% das ocorrências resolvidas ({nao_resolvidos} pendentes)",
        )


def _secao_historico(df: pd.DataFrame) -> pd.DataFrame:
    """Filtros e tabela do histórico; devolve o recorte filtrado para exportação."""
    with secao(
        "Histórico",
        icone="history",
        subtitulo="Filtre e acompanhe o log de afastamentos da operação.",
    ):
        if df is None or df.empty:
            st.caption("O histórico está vazio — registre a primeira ocorrência acima.")
            return pd.DataFrame(columns=list(svc.COLUNAS_DIARIO))

        tec_unicos = sorted(df["Técnico"].dropna().astype(str).unique().tolist())
        bases_unicas = sorted(df["Base"].dropna().astype(str).unique().tolist())
        tipos_unicos = sorted(df["Tipo"].dropna().astype(str).unique().tolist())
        sits_unicas = sorted(df["Situação"].dropna().astype(str).unique().tolist())

        f1, f2, f3, f4 = st.columns(4, gap="small")
        tecs = f1.multiselect("Técnico", tec_unicos, key="hist_tec")
        bases = f2.multiselect("Base", bases_unicas, key="hist_base")
        tipos = f3.multiselect("Tipo", tipos_unicos, key="hist_tipo")
        sits = f4.multiselect("Situação", sits_unicas, key="hist_sit")

        d1, d2, d3 = st.columns(3, gap="small")
        inicio = d1.date_input("Início de", value=None, key="hist_ini")
        fim = d2.date_input("Início até", value=None, key="hist_fim")
        termo = d3.text_input(
            "Buscar (texto)", placeholder="Observações, técnico, base...", key="hist_termo"
        )

        filtrado = _aplicar_filtros(
            df,
            tecnicos=tecs,
            bases=bases,
            tipos=tipos,
            situacoes=sits,
            inicio=inicio,
            fim=fim,
            termo=termo,
        )
        filtrado = _ordenar_por_data(filtrado)

        if filtrado.empty:
            st.caption("Nenhuma ocorrência encontrada para os filtros aplicados.")
            return pd.DataFrame(columns=list(svc.COLUNAS_DIARIO))

        render_chips(
            [
                ("Registros", len(filtrado)),
                ("Tipo", ", ".join(tipos) if tipos else "todos"),
                ("Situação", ", ".join(sits) if sits else "todas"),
            ]
        )

        colunas_exibir = [c for c in svc.COLUNAS_DIARIO if c != "Atualizado em"]
        render_table_html(
            filtrado,
            colunas=colunas_exibir,
            color_rules=_regras_cor(),
            max_rows=300,
            height=460,
            alinhamentos={"Observações": "left"},
        )
        return filtrado


def _secao_atualizar(df: pd.DataFrame) -> None:
    """Permite alterar a situação de um registro existente (ex.: marcar Resolvido)."""
    with secao(
        "Atualizar Situação",
        icone="task_alt",
        subtitulo="Marque o andamento de uma ocorrência pelo número do registro.",
    ):
        if df is None or df.empty:
            st.caption("Não há registros para atualizar.")
            return

        opcoes = [
            f"{linha['ID']} · {linha.get('Técnico', '')} · {linha.get('Tipo', '')}"
            for _, linha in df.iterrows()
        ]
        with st.expander("Alterar situação de um registro", expanded=False):
            c1, c2, c3 = st.columns([3, 2, 1], gap="small")
            escolha = c1.selectbox("Registro", opcoes, key="upd_id")
            nova = c2.selectbox("Nova situação", list(SITUACOES_PADRAO), key="upd_sit")
            confirmar = c3.button(
                "Atualizar", type="primary", key="upd_btn", use_container_width=True
            )

            if confirmar and escolha:
                id_alvo = escolha.split(" · ")[0]
                sucesso, erro = svc.atualizar_situacao(id_alvo, nova)
                if sucesso:
                    st.success(f"✅ Registro {id_alvo} atualizado para '{nova}'.")
                    st.rerun()
                else:
                    st.error(f"❌ {erro or 'Falha ao atualizar.'}")


# ====================================================
# 🚀 BLOCO 3: MONTAGEM (esqueleto padronizado)
# ====================================================
def main() -> None:
    df, erro_leitura = svc.ler_registros()
    if erro_leitura:
        st.warning(
            "⚠️ "
            + erro_leitura
            + "  O formulário continua disponível, mas o histórico não será carregado até a "
            "conexão ser restabelecida."
        )

    abrir_dashboard(
        "Diário de Bordo",
        subtitulo="Controle de frequência: faltas, atestados, suspensões e afastamentos.",
        icone="📓",
        secoes=SECOES_PAGINA,
        registros=len(df) if df is not None else 0,
        chips={"Origem": "Google Sheets", "Atualização": "Tempo real"},
    )

    if obter_sheet_id_diario():
        try:
            st.link_button(
                "📊 Abrir planilha no Google Sheets", URL_DIARIO_EDIT, use_container_width=False
            )
        except Exception:  # pragma: no cover - depende do runtime do Streamlit
            logger.debug("st.link_button indisponível.", exc_info=True)

    _secao_registro(df)
    _secao_resumo(df)
    filtrado = _secao_historico(df)
    _secao_atualizar(df)

    secao_exportacao(filtrado, nome_arquivo="diario_de_bordo", chave="diario_de_bordo")

    fechar_dashboard(versao=VERSAO)


# O Streamlit executa a página importando o módulo; o corpo roda ao importar.
main()
