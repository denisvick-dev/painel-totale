"""
diario_bordo.py
===============
Diário de Bordo — log operacional de ocorrências do dia (v1.0.0)

O Diário de Bordo é o registro de campo da operação: técnicos e supervisores
lançam ocorrências (texto, base, responsável, categoria, prioridade e situação)
diretamente em uma planilha do Google Sheets, e o painel relê o histórico para
filtragem, acompanhamento e exportação.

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
from datetime import datetime
from typing import Any

import pandas as pd
import streamlit as st

from components.componentes import Cores, render_table_html
from components.dashboards import abrir_dashboard, fechar_dashboard, secao_exportacao
from components.kpi_cards import render_metric
from components.layout_pagina import render_chips, secao
from config.settings import URL_DIARIO_EDIT, obter_sheet_id_diario
from services import diario_bordo as svc
from services.diario_bordo import (
    CATEGORIAS_PADRAO,
    PRIORIDADES_PADRAO,
    SITUACOES_PADRAO,
)

logger = logging.getLogger(__name__)

VERSAO = "1.0.0"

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
    """Interpreta ``dd/mm/yyyy HH:MM`` (ou variações) em ``datetime``; ``None`` se inválido."""
    texto = str(valor).strip()
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, fmt)
        except ValueError:
            continue
    return None


def _ordenar_por_data(df: pd.DataFrame) -> pd.DataFrame:
    """Ordena o histórico por data/hora decrescente (mais recente primeiro)."""
    if df is None or df.empty or "Data/Hora" not in df.columns:
        return df
    chave = df["Data/Hora"].map(_parsear_data)
    return (
        df.assign(_ordem=chave)
        .sort_values("_ordem", ascending=False, na_position="last")
        .drop(columns="_ordem")
        .reset_index(drop=True)
    )


def _aplicar_filtros(
    df: pd.DataFrame,
    *,
    bases: list[str],
    categorias: list[str],
    situacoes: list[str],
    responsaveis: list[str],
    inicio,
    fim,
    termo: str,
) -> pd.DataFrame:
    """Aplica os filtros da seção Histórico sobre o DataFrame de registros."""
    if df is None or df.empty:
        return df

    if bases:
        df = df[df["Base"].astype(str).str.upper().isin([b.upper() for b in bases])]
    if categorias:
        df = df[df["Categoria"].astype(str).str.upper().isin([c.upper() for c in categorias])]
    if situacoes:
        df = df[df["Situação"].astype(str).str.upper().isin([s.upper() for s in situacoes])]
    if responsaveis:
        df = df[df["Responsável"].astype(str).str.upper().isin([r.upper() for r in responsaveis])]

    if inicio is not None or fim is not None:
        datas = df["Data/Hora"].map(_parsear_data)
        if inicio is not None:
            df = df[datas >= datetime.combine(inicio, datetime.min.time())]
        if fim is not None:
            df = df[datas <= datetime.combine(fim, datetime.max.time())]

    if termo:
        padrao = str(termo).strip().lower()
        mascara = (
            df["Ocorrência"].astype(str).str.lower().str.contains(padrao, na=False)
            | df["Responsável"].astype(str).str.lower().str.contains(padrao, na=False)
            | df["Base"].astype(str).str.lower().str.contains(padrao, na=False)
        )
        df = df[mascara]
    return df.reset_index(drop=True)


def _regras_cor() -> dict[str, list[tuple[Any, str]]]:
    """Regras de cor para a tabela: prioridade e situação em destaque."""
    return {
        "Prioridade": [
            (lambda v, _=None: str(v).strip().upper() == "CRÍTICA", Cores.ALERTA),
            (lambda v, _=None: str(v).strip().upper() == "ALTA", Cores.ATENCAO),
        ],
        "Situação": [
            (lambda v, _=None: str(v).strip().upper() == "ABERTO", Cores.ALERTA),
            (lambda v, _=None: str(v).strip().upper() == "RESOLVIDO", Cores.SUCESSO),
        ],
    }


# ====================================================
# 🪟 BLOCO 2: CORPO DA PÁGINA
# ====================================================
def _secao_registro(df: pd.DataFrame) -> None:
    """Formulário de lançamento de uma nova ocorrência no Diário."""
    with secao(
        "Registrar Ocorrência",
        icone="edit_note",
        subtitulo="Registre uma ocorrência da operação no log de campo.",
    ):
        opcoes_base = svc.bases_sugeridas(df) + [_OPCAO_OUTRA_BASE]
        with st.form("form_diario_bordo", clear_on_submit=True):
            c1, c2, c3 = st.columns(3, gap="medium")
            data_hora = c1.datetime_input("Data e hora *", value=datetime.now(), key="db_data")
            base_sel = c2.selectbox("Base *", opcoes_base, key="db_base")
            base_txt = ""
            if base_sel == _OPCAO_OUTRA_BASE:
                base_txt = c2.text_input("Informe a base *", key="db_base_txt")
            responsavel = c3.text_input("Responsável *", key="db_resp")

            c4, c5, c6 = st.columns(3, gap="medium")
            categoria = c4.selectbox("Categoria", list(CATEGORIAS_PADRAO), key="db_cat")
            prioridade = c5.selectbox("Prioridade", list(PRIORIDADES_PADRAO), index=1, key="db_pri")
            situacao = c6.selectbox("Situação", list(SITUACOES_PADRAO), index=0, key="db_sit")

            ocorrencia = st.text_area(
                "Ocorrência *",
                height=120,
                key="db_oco",
                placeholder="Descreva o que aconteceu, o contexto e a ação tomada...",
            )
            enviar = st.form_submit_button(
                "📝 Registrar ocorrência", type="primary", use_container_width=False
            )

        if enviar:
            base_final = (
                base_txt.strip() if base_sel == _OPCAO_OUTRA_BASE else (base_sel or "").strip()
            )
            responsavel_final = (responsavel or "").strip()
            ocorrencia_final = (ocorrencia or "").strip()
            faltando = [
                nome
                for nome, valor in (
                    ("Base", base_final),
                    ("Responsável", responsavel_final),
                    ("Ocorrência", ocorrencia_final),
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
            sucesso, erro = svc.registrar_ocorrencia(
                data_hora=data_str,
                base=base_final,
                responsavel=responsavel_final,
                categoria=categoria,
                prioridade=prioridade,
                situacao=situacao,
                ocorrencia=ocorrencia_final,
            )
            if sucesso:
                st.success("✅ Ocorrência registrada no Diário de Bordo.")
                st.rerun()
            else:
                st.error(f"❌ {erro or 'Falha ao registrar a ocorrência.'}")


def _secao_resumo(df: pd.DataFrame) -> None:
    """Indicadores do recorte carregado (contagem por situação/prioridade)."""
    with secao(
        "Resumo", icone="insights", subtitulo="Panorama das ocorrências registradas no Diário."
    ):
        if df is None or df.empty:
            st.caption("Nenhuma ocorrência registrada ainda.")
            return
        total = len(df)
        abertos = int((df["Situação"].astype(str).str.upper() == "ABERTO").sum())
        andamento = int((df["Situação"].astype(str).str.upper() == "EM ANDAMENTO").sum())
        resolvidos = int((df["Situação"].astype(str).str.upper() == "RESOLVIDO").sum())
        nao_resolvidos = total - resolvidos
        criticos_abertos = int(
            (
                (df["Prioridade"].astype(str).str.upper() == "CRÍTICA")
                & (df["Situação"].astype(str).str.upper() != "RESOLVIDO")
            ).sum()
        )

        k1, k2, k3, k4, k5 = st.columns(5, gap="medium")
        render_metric(k1, "Total", total, "ocorrências no log", icone="📓", tema="azul")
        render_metric(k2, "Abertas", abertos, "sem resolução", icone="🔴", tema="vermelho")
        render_metric(k3, "Em andamento", andamento, "sendo tratadas", icone="🟠", tema="laranja")
        render_metric(
            k4,
            "Resolvidas",
            resolvidos,
            f"{resolvidos / total * 100:.0f}% do total",
            icone="🟢",
            tema="verde",
        )
        render_metric(
            k5, "Críticas em aberto", criticos_abertos, "prioridade alta", icone="⚠️", tema="roxo"
        )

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
        subtitulo="Filtre e acompanhe o log de ocorrências da operação.",
    ):
        if df is None or df.empty:
            st.caption("O histórico está vazio — registre a primeira ocorrência acima.")
            return pd.DataFrame(columns=list(svc.COLUNAS_DIARIO))

        bases_unicas = sorted(df["Base"].dropna().astype(str).unique().tolist())
        cats_unicas = sorted(df["Categoria"].dropna().astype(str).unique().tolist())
        sits_unicas = sorted(df["Situação"].dropna().astype(str).unique().tolist())
        resp_unicos = sorted(df["Responsável"].dropna().astype(str).unique().tolist())

        f1, f2, f3, f4 = st.columns(4, gap="small")
        bases = f1.multiselect("Base", bases_unicas, key="hist_base")
        cats = f2.multiselect("Categoria", cats_unicas, key="hist_cat")
        sits = f3.multiselect("Situação", sits_unicas, key="hist_sit")
        resps = f4.multiselect("Responsável", resp_unicos, key="hist_resp")

        d1, d2, d3 = st.columns(3, gap="small")
        inicio = d1.date_input("De", value=None, key="hist_ini")
        fim = d2.date_input("Até", value=None, key="hist_fim")
        termo = d3.text_input(
            "Buscar (texto)", placeholder="Ocorrência, base, responsável...", key="hist_termo"
        )

        filtrado = _aplicar_filtros(
            df,
            bases=bases,
            categorias=cats,
            situacoes=sits,
            responsaveis=resps,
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
                ("Base", ", ".join(bases) if bases else "todas"),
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
            alinhamentos={"Ocorrência": "left"},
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
            f"{linha['ID']} · {linha.get('Base', '')} · {linha.get('Categoria', '')}"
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
        subtitulo="Registro e acompanhamento das ocorrências operacionais do dia.",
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

    secao_exportacao(filtrado, nome_arquivo="diario_de_bordo", chave="diario_bordo")

    fechar_dashboard(versao=VERSAO)


# O Streamlit executa a página importando o módulo; o corpo roda ao importar.
main()
