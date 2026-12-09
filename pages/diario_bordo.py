"""
pages/diario_bordo.py
=====================
Diário de Bordo — controle de frequência e chamada diária da operação.

Versão: 3.8.1
Autor: TOTALE Tecnologia

A página reúne, em um só lugar, as duas perguntas da frequência: **quem está
escalado/ausente** e **quem compareceu em cada dia**.

* **Painel executivo** — lê a planilha externa ``lista_de_presenca`` (a mesma
  origem da chamada) e resume ATIVO, FALTA, ATESTADO, outras situações e
  pendências por mês, monitor e base. É somente leitura.
* **Preencher presença do dia** — grava **somente as células alteradas** da
  planilha externa (``services.presenca_planilha``), conferindo a célula remota
  antes de escrever, sem tocar em cadastros, fórmulas ou formatação.
* **Ocorrências** — registra faltas, atestados, suspensões, licenças e
  afastamentos na aba ``diario_de_bordo`` (``services.diario_bordo``) e permite
  marcar um lançamento como resolvido.

Regras que a tela não pode quebrar:

* **vazio nunca é presença**: célula em branco é “Não preenchido” e aparece
  como pendência, nunca como ATIVO presumido;
* a equipe da chamada vem das linhas da planilha externa — técnicos que só
  existem na ``lista_ativos`` ou na grade ``absenteismo`` não entram nela;
* a chamada grava direto na planilha externa; não existe importação para outra
  aba nem duplicação de linhas;
* falha de rede não derruba a página: leitura e escrita devolvem mensagem
  amigável e o recorte atual continua visível.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from datetime import date
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.componentes import aplicar_estilo, render_empty_state, render_insight
from components.dashboards import abrir_dashboard, fechar_dashboard, secao_exportacao
from components.forca_trabalho import render_forca_trabalho
from components.graficos import (
    aplicar_tema,
    grafico_donut,
    grafico_ranking,
    render_grafico,
)
from components.kpi_cards import render_kpi_row
from components.layout_pagina import secao
from components.sidebar import render_page_sidebar_theme_selector
from services.absenteismo import (
    CHAVE_SESSAO_REGISTROS,
    COLUNAS_REGISTROS,
    STATUS_CANCELADO,
)
from services.diario_bordo import (
    SITUACOES_PADRAO,
    TIPOS_PADRAO,
    agora_operacao,
    atualizar_situacao,
    bases_sugeridas,
    ler_registros,
    normalizar_ocorrencias,
    registrar_ocorrencia,
    tecnicos_sugeridos,
)
from services.forca_trabalho import calcular_forca_trabalho
from services.lista_presenca import (
    OPCOES_STATUS_DIA,
    agrupar_colunas_dias_por_mes,
    agrupar_marcacoes_presenca,
    carregar_planilha_lista_presenca,
    gerar_excel_executivo_presenca,
    identificar_colunas_dias_planilha,
    resumir_marcacoes_presenca,
)
from services.presenca_operacoes import (
    assinatura,
    consultar_fechamentos,
    fechar_chamada,
)
from services.presenca_planilha import (
    COLUNAS_IDENTIDADE,
    coluna_dia,
    datas_da_planilha,
    filtrar_equipe,
    montar_tabela,
    opcoes_status,
    salvar,
    status_cellula,
)
from services.texto import formatar_inteiro, formatar_percentual, normalizar_chave

logger = logging.getLogger(__name__)

PAGINA = "Diário de Bordo"
ABAS_PRINCIPAIS = ("Painel executivo", "Preencher presença do dia", "Ocorrências")
ABA_EXECUTIVO, ABA_PRESENCA, ABA_OCORRENCIAS = ABAS_PRINCIPAIS

#: Seletor da aba principal — preservado entre reruns (e nos testes da página).
CHAVE_ABA_PRINCIPAL = "diario_bordo_aba_principal"
#: Ocorrências do Diário de Bordo na sessão. Chave própria: a lista da chamada
#: antiga reusava ``CHAVE_SESSAO_REGISTROS`` para a grade ``absenteismo`` e as
#: duas bases não compartilham o mesmo schema.
CHAVE_OCORRENCIAS = "diario_bordo_ocorrencias"
CHAVE_DIALOGO_OCORRENCIA = "diario_bordo_dialogo_ocorrencia"
CHAVE_SUCESSO_OCORRENCIA = "diario_bordo_sucesso_ocorrencia"
#: Data da última tentativa de leitura da grade ``absenteismo``. Ausência da
#: grade não é erro: a chamada diária usa a planilha externa.
CHAVE_GRADE_TENTADA = "diario_bordo_grade_tentada"
#: Planilha externa carregada na sessão (evita reler o Drive a cada rerun).
CHAVE_PLANILHA = "diario_bordo_planilha_presenca"
#: Filtros do painel executivo.
CHAVE_EXEC_MONITOR = "presenca_ext_monitor"
CHAVE_EXEC_BASE = "presenca_ext_base"
CHAVE_EXEC_MES = "presenca_ext_mes"
#: Situações operacionais: não são presença nem falta/atestado.
SITUACOES_OPERACIONAIS = ("DUPLADO", "BAIXA DE KIT")
STATUS_PRESENCA = "ATIVO"
STATUS_FALTA = "FALTA"
STATUS_ATESTADO = "ATESTADO"
#: Rótulos do resumo por dimensão (agrupar_marcacoes_presenca).
COLUNAS_RESUMO = (
    "Monitor",
    "Base",
    "Técnicos",
    "ATIVO",
    "FALTA",
    "ATESTADO",
    "FALTA + ATESTADO",
    "Não preenchido",
    "Outros",
    "% Presença",
)


def _chave_data(dia: date) -> str:
    """Chave determinística do seletor de data da chamada (mês/ano)."""
    return f"presenca_data_{dia:%Y_%m}"


def _chave_editar_ocorrencia(dia: date) -> str:
    """Chave do botão de ocorrência de uma data específica."""
    return f"diario_bordo_editar_ocorrencia_{dia:%Y_%m_%d}"


def _rerun() -> None:
    """Recarrega a página quando o runtime oferece ``st.rerun``."""
    rerun = getattr(st, "rerun", None) or getattr(st, "experimental_rerun", None)
    if callable(rerun):
        rerun()


_CHAVES_FORMULARIO_OCORRENCIA_DIA = (
    "diario_bordo_ocorrencia_dia_tipo",
    "diario_bordo_ocorrencia_dia_situacao",
    "diario_bordo_ocorrencia_dia_base",
)


def _limpar_dialogo_ocorrencia() -> None:
    st.session_state.pop(CHAVE_DIALOGO_OCORRENCIA, None)


@st.dialog(
    "Registrar ocorrência do dia",
    width="small",
    on_dismiss=_limpar_dialogo_ocorrencia,
)
def _dialogo_ocorrencia_dia(tecnico: str, base_inicial: str, dia: date) -> None:
    """Formulário de ocorrência pré-preenchido para uma pessoa e data da grade."""
    st.write(f"**{tecnico}** · {dia:%d/%m/%Y}")

    registros = st.session_state.get(CHAVE_OCORRENCIAS, _ocorrencias_vazias())
    bases = bases_sugeridas(registros)
    if base_inicial and base_inicial not in bases:
        bases.insert(0, base_inicial)
    base_padrao = base_inicial if base_inicial in bases else bases[0]

    with st.form("diario_bordo_ocorrencia_dia_form"):
        tipo = st.selectbox(
            "Tipo de ocorrência",
            TIPOS_PADRAO,
            key=_CHAVES_FORMULARIO_OCORRENCIA_DIA[0],
        )
        situacao = st.selectbox(
            "Situação",
            SITUACOES_PADRAO,
            key=_CHAVES_FORMULARIO_OCORRENCIA_DIA[1],
        )
        base = st.selectbox(
            "Base",
            bases,
            index=bases.index(base_padrao),
            key=_CHAVES_FORMULARIO_OCORRENCIA_DIA[2],
        )
        cancelar, enviar = st.columns(2)
        with cancelar:
            cancelado = st.form_submit_button(
                "Cancelar",
                key="diario_bordo_ocorrencia_dia_cancelar",
                width="stretch",
            )
        with enviar:
            enviado = st.form_submit_button(
                "Registrar ocorrência",
                type="primary",
                key="diario_bordo_ocorrencia_dia_salvar",
                width="stretch",
            )

    if cancelado:
        _limpar_dialogo_ocorrencia()
        _rerun()
        return
    if not enviado:
        return

    sucesso, erro = registrar_ocorrencia(
        data_hora=agora_operacao().strftime("%d/%m/%Y %H:%M"),
        tecnico=tecnico,
        base=base,
        tipo=tipo,
        data_inicio=dia.strftime("%d/%m/%Y"),
        data_fim=dia.strftime("%d/%m/%Y"),
        situacao=situacao,
        responsavel="",
        observacoes="",
    )
    if not sucesso:
        st.error(erro or "A planilha não confirmou o lançamento.")
        return

    _invalidar_ocorrencias(
        f"Ocorrência de {tecnico} registrada em {dia:%d/%m/%Y}."
    )
    _limpar_dialogo_ocorrencia()
    _rerun()


def _processar_botoes_ocorrencia(
    equipe: pd.DataFrame, dias_visiveis: list[date]
) -> None:
    """Abre o formulário para a linha e o dia acionados na grade."""
    for dia in dias_visiveis:
        clique = st.session_state.get(_chave_editar_ocorrencia(dia))
        if clique is None:
            continue

        linha = clique.row
        if not isinstance(linha, int) or linha < 0 or linha >= len(equipe):
            st.error("Não foi possível identificar o técnico selecionado na grade.")
            return

        pessoa = equipe.iloc[linha]
        tecnico = str(pessoa.get("Técnico", "")).strip()
        if not tecnico:
            st.error("O técnico selecionado não tem nome cadastrado.")
            return
        for chave in _CHAVES_FORMULARIO_OCORRENCIA_DIA:
            st.session_state.pop(chave, None)
        st.session_state[CHAVE_DIALOGO_OCORRENCIA] = {
            "tecnico": tecnico,
            "base": str(pessoa.get("Base", "")).strip(),
            "dia": dia.isoformat(),
        }
        break

    alvo = st.session_state.get(CHAVE_DIALOGO_OCORRENCIA)
    if isinstance(alvo, dict):
        _dialogo_ocorrencia_dia(
            str(alvo["tecnico"]),
            str(alvo["base"]),
            date.fromisoformat(str(alvo["dia"])),
        )


# ====================================================
# 📖 BLOCO 1: LEITURA DAS FONTES
# ====================================================
def carregar_planilha(forcar: bool = False) -> pd.DataFrame:
    """Planilha externa ``lista_de_presenca`` da sessão (com recarga explícita)."""
    if forcar or CHAVE_PLANILHA not in st.session_state:
        try:
            dados = carregar_planilha_lista_presenca()
        except Exception as exc:  # pragma: no cover - depende do Drive em runtime
            logger.warning("Falha ao carregar a lista de presença: %s", exc)
            st.session_state["diario_bordo_erro_presenca"] = (
                "Não foi possível carregar a planilha lista_de_presenca. Confira a conexão "
                "com o Google Sheets e a permissão da conta de serviço."
            )
            dados = pd.DataFrame()
        else:
            st.session_state.pop("diario_bordo_erro_presenca", None)
        st.session_state[CHAVE_PLANILHA] = dados
    return st.session_state.get(CHAVE_PLANILHA, pd.DataFrame()).copy()


def _ocorrencias_vazias() -> pd.DataFrame:
    """Registros do Diário sem linhas, com as colunas oficiais e as auxiliares."""
    vazio = normalizar_ocorrencias(None)
    for coluna in COLUNAS_REGISTROS:
        if coluna not in vazio.columns:
            vazio[coluna] = ""
    return vazio


def _invalidar_ocorrencias(mensagem: str) -> None:
    """Invalida apenas o histórico do Diário e preserva o feedback no rerun."""
    st.session_state.pop(CHAVE_OCORRENCIAS, None)
    st.session_state.pop("diario_bordo_erro_registros", None)
    st.session_state[CHAVE_SUCESSO_OCORRENCIA] = mensagem


def carregar_ocorrencias(forcar: bool = False) -> tuple[pd.DataFrame, str | None]:
    """Recarrega sob demanda e mantém o último histórico válido em falhas."""
    if forcar or CHAVE_OCORRENCIAS not in st.session_state:
        dados, erro = ler_registros()
        if not erro:
            st.session_state[CHAVE_OCORRENCIAS] = normalizar_ocorrencias(dados)
            st.session_state["diario_bordo_atualizado_em"] = agora_operacao()
        st.session_state["diario_bordo_erro_registros"] = erro
    registros = st.session_state.get(CHAVE_OCORRENCIAS)
    if not isinstance(registros, pd.DataFrame):
        registros = _ocorrencias_vazias()
    else:
        registros = registros.copy()
    for coluna in (*COLUNAS_REGISTROS, "_inicio", "_fim"):
        if coluna not in registros.columns:
            valor = pd.NaT if coluna.startswith("_") else ""
            registros[coluna] = pd.Series(valor, index=registros.index)
    return registros, st.session_state.get("diario_bordo_erro_registros")


def carregar_forca_trabalho() -> pd.DataFrame:
    """Grade mensal da sessão (``services.presenca_grade``) para a força de trabalho.

    A chamada diária usa a planilha externa; as ausências registradas continuam
    na grade ``absenteismo``. Sem sessão de grade (ou sem acesso ao Drive), a
    visão de força de trabalho apenas não aparece — a página segue utilizável.
    """
    snapshot = st.session_state.get(CHAVE_SESSAO_REGISTROS)
    if isinstance(snapshot, pd.DataFrame):
        return snapshot
    # Uma tentativa por sessão: sem grade não insistimos na leitura remota a
    # cada rerun (a chamada diária não depende da grade).
    if not st.session_state.get(CHAVE_GRADE_TENTADA):
        st.session_state[CHAVE_GRADE_TENTADA] = True
        try:
            from services.presenca_grade import carregar_grade_sessao

            return carregar_grade_sessao()
        except Exception as exc:  # pragma: no cover - depende do Drive em runtime
            logger.info("Grade absenteismo indisponível para a força de trabalho: %s", exc)
    return pd.DataFrame()


# ====================================================
# 🧮 BLOCO 2: MATEMÁTICA DO PAINEL EXECUTIVO (PURA)
# ====================================================
def resumo_dia(dados: pd.DataFrame, dia: date) -> dict[str, float]:
    """Contagens do dia na planilha: vazio conta como pendência, nunca presença."""
    total = int(len(dados)) if isinstance(dados, pd.DataFrame) else 0
    vazio: dict[str, float] = {
        "tecnicos": total,
        "ativo": 0,
        "falta": 0,
        "atestado": 0,
        "outros": 0,
        "pendentes": total,
        "preenchidos": 0,
        "pct_presenca": float("nan"),
        "pct_preenchimento": 0.0,
    }
    rotulo = coluna_dia(dia)
    if total == 0 or rotulo not in getattr(dados, "columns", ()):
        return vazio
    valores = dados[rotulo].map(status_cellula)
    preenchidos = valores.ne("")
    ativo = int(valores.eq(STATUS_PRESENCA).sum())
    falta = int(valores.isin([STATUS_FALTA]).sum())
    atestado = int(valores.isin([STATUS_ATESTADO]).sum())
    total_preenchido = int(preenchidos.sum())
    return {
        "tecnicos": total,
        "ativo": ativo,
        "falta": falta,
        "atestado": atestado,
        "outros": int(total_preenchido - ativo - falta - atestado),
        "pendentes": int(total - total_preenchido),
        "preenchidos": total_preenchido,
        "pct_presenca": (ativo / total_preenchido * 100) if total_preenchido else float("nan"),
        "pct_preenchimento": (total_preenchido / total * 100) if total else 0.0,
    }


def serie_do_mes(dados: pd.DataFrame, colunas: list[str]) -> pd.DataFrame:
    """Série por dia do mês com ATIVO/FALTA/ATESTADO/Outros/Pendentes."""
    colunas_saida = ["Dia", STATUS_PRESENCA, STATUS_FALTA, STATUS_ATESTADO, "Outros", "Pendentes"]
    if not isinstance(dados, pd.DataFrame) or dados.empty or not colunas:
        return pd.DataFrame(columns=colunas_saida)
    linhas = []
    for coluna in colunas:
        correspondencia = re.match(r"^\s*(\d{1,2})", str(coluna))
        valores = (
            dados[coluna].map(status_cellula)
            if coluna in dados.columns
            else pd.Series("", index=dados.index, dtype="object")
        )
        preenchidos = valores.ne("")
        conhecidos = valores.isin((STATUS_PRESENCA, STATUS_FALTA, STATUS_ATESTADO))
        linhas.append(
            {
                "Dia": int(correspondencia.group(1)) if correspondencia else len(linhas) + 1,
                STATUS_PRESENCA: int(valores.eq(STATUS_PRESENCA).sum()),
                STATUS_FALTA: int(valores.eq(STATUS_FALTA).sum()),
                STATUS_ATESTADO: int(valores.eq(STATUS_ATESTADO).sum()),
                "Outros": int((preenchidos & ~conhecidos).sum()),
                "Pendentes": int((~preenchidos).sum()),
            }
        )
    return pd.DataFrame(linhas, columns=colunas_saida)


def ranking_tecnicos(dados: pd.DataFrame, colunas: list[str], limite: int = 10) -> pd.DataFrame:
    """Técnicos com mais faltas e atestados no mês (dias somados por situação)."""
    colunas_saida = ["Técnico", "Monitor", "Falta", "Atestado", "Total"]
    if not isinstance(dados, pd.DataFrame) or dados.empty:
        return pd.DataFrame(columns=colunas_saida)
    colunas_validas = [coluna for coluna in colunas if coluna in dados.columns]
    if not colunas_validas:
        return pd.DataFrame(columns=colunas_saida)
    situacoes = pd.DataFrame(
        {coluna: dados[coluna].map(status_cellula) for coluna in colunas_validas}
    )
    tabela = pd.DataFrame(
        {
            "Técnico": dados.get("Técnico", pd.Series("", index=dados.index)).fillna("").astype(str),
            "Monitor": dados.get("Monitor", pd.Series("", index=dados.index)).fillna("").astype(str),
            "Falta": situacoes.isin({STATUS_FALTA}).sum(axis=1).astype(int),
            "Atestado": situacoes.isin({STATUS_ATESTADO}).sum(axis=1).astype(int),
        }
    )
    tabela["Total"] = tabela["Falta"] + tabela["Atestado"]
    tabela = tabela.loc[tabela["Total"] > 0]
    if tabela.empty:
        return pd.DataFrame(columns=colunas_saida)
    agrupado = (
        tabela.groupby(["Técnico", "Monitor"], as_index=False)[["Falta", "Atestado", "Total"]]
        .sum()
        .sort_values(["Total", "Falta", "Técnico"], ascending=[False, False, True])
    )
    return agrupado.head(limite).reset_index(drop=True)


def _distribuicao_status(resumo: Mapping[str, float]) -> pd.DataFrame:
    """Composição do recorte para o donut (ordem de leitura do painel)."""
    linhas = [
        (STATUS_PRESENCA, resumo["ativo"]),
        (STATUS_FALTA, resumo["falta"]),
        (STATUS_ATESTADO, resumo["atestado"]),
        ("Não preenchido", resumo["pendentes"]),
    ]
    if resumo["outros"]:
        linhas.append(("Outros", resumo["outros"]))
    return pd.DataFrame(linhas, columns=["Status", "Marcações"])


def _figura_donut(resumo: Mapping[str, float]) -> go.Figure:
    """Donut da proporção das marcações no recorte."""
    dados = _distribuicao_status(resumo)
    figura = grafico_donut(
        dados,
        "Status",
        "Marcações",
        titulo="Proporção das marcações no recorte",
        altura=370,
        top=None,
    )
    return aplicar_tema(figura, hover_unificado=False, legenda=False)


def _figura_ranking(
    resumo: pd.DataFrame, dimensao: str, coluna: str, titulo: str, *, ascendente: bool = False
) -> go.Figure:
    """Ranking horizontal de uma métrica por dimensão (Monitor/Base)."""
    figura = grafico_ranking(
        resumo,
        dimensao,
        coluna,
        titulo=titulo,
        altura=max(280, 38 * min(10, len(resumo)) + 100),
        top=10,
        ascendente=ascendente,
        rotulos={"x": coluna, "y": ""},
    )
    return aplicar_tema(
        figura, hover_unificado=False, legenda=False, rotulos={"x": coluna, "y": ""}
    )


def _figura_presenca(resumo: pd.DataFrame, dimensao: str) -> go.Figure:
    """Ranking das menores taxas de presença (prioriza supervisão)."""
    dados = resumo.loc[resumo["Dias preenchidos"].gt(0)] if "Dias preenchidos" in resumo else resumo
    figura = grafico_ranking(
        dados,
        dimensao,
        "% Presença",
        titulo=f"Menor % de Presença por {dimensao.lower()} · Top 10",
        altura=max(280, 38 * min(10, len(dados)) + 100),
        top=10,
        ascendente=True,
        rotulos={"x": "% Presença", "y": ""},
    )
    figura.update_xaxes(
        range=[0, 115], tickvals=list(range(0, 101, 20)), ticksuffix="%", rangemode="tozero"
    )
    figura.update_yaxes(autorange="reversed")
    return aplicar_tema(figura, hover_unificado=False, legenda=False, rotulos={"x": "% Presença", "y": ""})


def _ranking_alerta(
    recorte: pd.DataFrame, colunas_mes: list[str], dimensoes: list[str]
) -> pd.DataFrame:
    """Top 10 técnicos por FALTA + ATESTADO, com identidade e percentual."""
    if not dimensoes or recorte.empty:
        return pd.DataFrame()
    tabela = agrupar_marcacoes_presenca(recorte, colunas_mes, dimensoes)
    if tabela.empty or "FALTA + ATESTADO" not in tabela.columns:
        return pd.DataFrame()
    ordenacao = [
        coluna
        for coluna in ("FALTA + ATESTADO", "FALTA", "ATESTADO", "Técnico")
        if coluna in tabela.columns
    ]
    tabela = (
        tabela.loc[tabela["FALTA + ATESTADO"].gt(0)]
        .sort_values(ordenacao, ascending=[False] * (len(ordenacao) - 1) + [True])
        .head(10)
        .reset_index(drop=True)
    )
    if tabela.empty:
        return tabela
    tabela.insert(0, "Posição", range(1, len(tabela) + 1))
    colunas = [
        coluna
        for coluna in (
            "Posição",
            "Técnico",
            "Login",
            "Monitor",
            "Base",
            "FALTA",
            "ATESTADO",
            "FALTA + ATESTADO",
            "% Presença",
        )
        if coluna in tabela.columns
    ]
    return tabela.loc[:, colunas]


# ====================================================
# 🎛️ BLOCO 3: FILTROS
# ====================================================
def _opcoes(dados: pd.DataFrame, coluna: str) -> list[str]:
    """Valores não vazios de uma coluna de cadastro, em ordem alfabética."""
    if not isinstance(dados, pd.DataFrame) or dados.empty or coluna not in dados.columns:
        return []
    valores = dados[coluna].fillna("").astype(str).str.strip()
    return sorted({valor for valor in valores if valor}, key=str.casefold)


def _filtro_sessao(chave: str, padrao: str) -> str:
    """Garante o valor inicial do filtro na sessão (sem sobrescrever a escolha)."""
    atual = st.session_state.get(chave)
    if not isinstance(atual, str) or not atual:
        st.session_state[chave] = padrao
    return str(st.session_state[chave])


def _limpar_filtros_executivos() -> None:
    for chave in (CHAVE_EXEC_MONITOR, CHAVE_EXEC_BASE, CHAVE_EXEC_MES):
        st.session_state.pop(chave, None)


def _mes_padrao(grupos: dict[str, list[str]], hoje: date) -> str:
    """Mês que contém o dia de hoje; senão, o primeiro mês da planilha."""
    for mes, colunas in grupos.items():
        if coluna_dia(hoje) in colunas:
            return mes
    return next(iter(grupos), "")


# ====================================================
# 📊 BLOCO 4: PAINEL EXECUTIVO (SOMENTE LEITURA)
# ====================================================
def _kpis_executivos(resumo: dict[str, float], monitor: str, base: str) -> None:
    """Indicadores do mês no painel executivo.

    ``st.metric`` é o componente nativo usado nesta tela para os sete números
    do mês: eles são lidos em sequência (técnicos → presença → faltas →
    pendências) e o cartão nativo mantém a leitura compacta em uma linha só.
    """
    escopo = f"{monitor if monitor != 'Todos' else 'Todos os monitores'} · "
    escopo += base if base != "Todas" else "todas as bases"
    st.caption(f"Recorte do painel executivo: {escopo}.")
    colunas = st.columns(7)
    valores = (
        ("Técnicos", formatar_inteiro(resumo["tecnicos"])),
        ("% Presença", formatar_percentual(resumo["pct_presenca"])),
        ("FALTA + ATESTADO", formatar_inteiro(resumo["faltas_atestados"])),
        ("ATIVO", formatar_inteiro(resumo["ativo"])),
        ("FALTA", formatar_inteiro(resumo["falta"])),
        ("ATESTADO", formatar_inteiro(resumo["atestado"])),
        ("Não preenchido", formatar_inteiro(resumo["pendentes"])),
    )
    for coluna, (rotulo, valor) in zip(colunas, valores):
        coluna.metric(rotulo, valor)


def _filtros_executivos(
    dados: pd.DataFrame,
    meses: list[str],
    mes_inicial: str,
) -> tuple[str, str, str]:
    """Filtros do painel executivo (monitor, base e mês)."""
    _filtro_sessao(CHAVE_EXEC_MONITOR, "Todos")
    _filtro_sessao(CHAVE_EXEC_BASE, "Todas")
    _filtro_sessao(CHAVE_EXEC_MES, mes_inicial)
    opcoes_monitor = ["Todos", *_opcoes(dados, "Monitor")]
    opcoes_base = ["Todas", *_opcoes(dados, "Base")]
    if st.session_state[CHAVE_EXEC_MONITOR] not in opcoes_monitor:
        st.session_state[CHAVE_EXEC_MONITOR] = opcoes_monitor[0]
    if st.session_state[CHAVE_EXEC_BASE] not in opcoes_base:
        st.session_state[CHAVE_EXEC_BASE] = opcoes_base[0]
    opcoes_mes = meses or ["Sem colunas de dia"]
    if st.session_state[CHAVE_EXEC_MES] not in opcoes_mes:
        st.session_state[CHAVE_EXEC_MES] = opcoes_mes[0]

    with st.container(border=True):
        col_monitor, col_base, col_mes, col_limpar = st.columns([1, 1, 1, 1])
        with col_monitor:
            monitor = st.selectbox(
                "Monitor",
                opcoes_monitor,
                key=CHAVE_EXEC_MONITOR,
                help="Delimita o painel executivo; não altera a chamada diária.",
            )
        with col_base:
            base = st.selectbox(
                "Base",
                opcoes_base,
                key=CHAVE_EXEC_BASE,
                help="Base da planilha lista_de_presenca.",
            )
        with col_mes:
            mes = st.selectbox(
                "Mês de referência",
                opcoes_mes,
                key=CHAVE_EXEC_MES,
                disabled=not meses,
            )
        with col_limpar:
            st.write("")
            if st.button("Limpar filtros", key="presenca_ext_limpar", width="stretch"):
                _limpar_filtros_executivos()
                _rerun()
    return str(monitor), str(base), str(mes)


def _filtrar_executivo(dados: pd.DataFrame, monitor: str, base: str) -> pd.DataFrame:
    """Recorte de cadastro do painel executivo."""
    filtrado = dados
    if monitor != "Todos" and "Monitor" in filtrado.columns:
        filtrado = filtrado.loc[filtrado["Monitor"].eq(monitor)]
    if base != "Todas" and "Base" in filtrado.columns:
        filtrado = filtrado.loc[filtrado["Base"].eq(base)]
    return filtrado.reset_index(drop=True)


def _tabela_percentual(tabela: pd.DataFrame) -> pd.DataFrame:
    """Percentuais em pt-BR para leitura, sem alterar o DataFrame exportável."""
    exibicao = tabela.copy()
    for coluna in ("% Presença", "% Preenchimento"):
        if coluna in exibicao.columns:
            exibicao[coluna] = exibicao[coluna].map(formatar_percentual)
    return exibicao


def _resumo_por_dimensoes(
    recorte: pd.DataFrame, colunas_mes: list[str], dimensoes: list[str]
) -> pd.DataFrame:
    """Resumo agregado pelas dimensões existentes, ordenado por faltas."""
    if not dimensoes or not colunas_mes or recorte.empty:
        return pd.DataFrame()
    resumo = agrupar_marcacoes_presenca(recorte, colunas_mes, dimensoes)
    if resumo.empty:
        return resumo
    ordenacao = [c for c in ("FALTA + ATESTADO", "% Presença") if c in resumo.columns]
    if ordenacao:
        resumo = resumo.sort_values(ordenacao, ascending=[False, True][: len(ordenacao)])
    return resumo.reset_index(drop=True)


def renderizar_painel_executivo(dados: pd.DataFrame, hoje: date) -> pd.DataFrame:
    """Painel executivo da planilha externa; devolve o recorte exportável."""
    colunas_dias = identificar_colunas_dias_planilha(dados)
    grupos = agrupar_colunas_dias_por_mes(colunas_dias)
    meses = list(grupos)
    monitor, base, mes = _filtros_executivos(dados, meses, _mes_padrao(grupos, hoje))

    if dados.empty:
        render_empty_state(
            tipo="dados",
            titulo="Planilha lista_de_presenca não carregada",
            descricao=(
                "Confira a conexão com o Google Sheets, o SHEET_ID_PRESENCA e a "
                "permissão de leitura da conta de serviço."
            ),
        )
        return pd.DataFrame()

    colunas_mes = grupos.get(mes, [])
    recorte = _filtrar_executivo(dados, monitor, base)
    if not colunas_mes:
        st.warning(
            "Nenhuma coluna de dia (ex.: 1/nov.) foi reconhecida na planilha. "
            "Confira o cabeçalho da lista de presença."
        )
        return pd.DataFrame()

    resumo = resumir_marcacoes_presenca(recorte, colunas_mes)
    _kpis_executivos(
        {
            "tecnicos": int(resumo["tecnicos"]),
            "ativo": int(resumo["ativo"]),
            "falta": int(resumo["falta"]),
            "atestado": int(resumo["atestado"]),
            "faltas_atestados": int(resumo["faltas_atestados"]),
            "pendentes": int(resumo["nao_preenchido"]),
            "preenchidos": int(resumo["dias_preenchidos"]),
            "pct_presenca": float(resumo["percentual_presenca"]),
        },
        monitor,
        base,
    )
    st.caption(
        "Percentuais consideram somente os dias do mês escolhido. Pendências não reduzem "
        "a taxa de presença e aparecem separadas na distribuição."
    )

    with st.expander("Gráficos e rankings", expanded=False):
        # ── Distribuição de status do recorte ─────────────────────────────────
        resumo_numerico = {
            "ativo": int(resumo["ativo"]),
            "falta": int(resumo["falta"]),
            "atestado": int(resumo["atestado"]),
            "outros": int(resumo["outros"]),
            "pendentes": int(resumo["nao_preenchido"]),
        }
        st.markdown(f"**Distribuição de status · {mes}**")
        render_grafico(
            _figura_donut(resumo_numerico),
            chave="presenca_executiva_status_donut",
        )

        # ── Ranking de absenteísmo por Monitor e Base ─────────────────────────
        st.markdown("**Ranking de absenteísmo por Monitor e Base**")
        st.caption(
            "Barras horizontais: maiores ocorrências de FALTA + ATESTADO e menores taxas "
            "de presença, considerando somente os dias do mês e os filtros acima."
        )
        resumo_dimensoes = {
            dimensao: _resumo_por_dimensoes(recorte, colunas_mes, [dimensao])
            for dimensao in ("Monitor", "Base")
            if dimensao in recorte.columns
        }
        dimensoes_ranking = [dimensao for dimensao, tabela in resumo_dimensoes.items() if not tabela.empty]
        if not dimensoes_ranking:
            st.info("A planilha não contém Monitor/Base com dados para o ranking.")
        else:
            abas_ranking = st.tabs([f"Por {dimensao}" for dimensao in dimensoes_ranking])
            for aba, dimensao in zip(abas_ranking, dimensoes_ranking):
                agrupado = resumo_dimensoes[dimensao]
                with aba:
                    coluna_absencia, coluna_presenca = st.columns(2)
                    with coluna_absencia:
                        if agrupado["FALTA + ATESTADO"].sum() <= 0:
                            st.info(f"Sem FALTA/ATESTADO por {dimensao.lower()} no recorte.")
                        else:
                            render_grafico(
                                _figura_ranking(
                                    agrupado,
                                    dimensao,
                                    "FALTA + ATESTADO",
                                    f"FALTA + ATESTADO por {dimensao.lower()} · Top 10",
                                ),
                                chave=f"presenca_ranking_absencia_{normalizar_chave(dimensao)}",
                            )
                    with coluna_presenca:
                        render_grafico(
                            _figura_presenca(agrupado, dimensao),
                            chave=f"presenca_ranking_pct_{normalizar_chave(dimensao)}",
                        )

    with st.expander("Técnicos com faltas e atestados", expanded=False):
        # ── Alerta: técnicos com mais faltas e atestados ──────────────────────
        st.subheader("Alerta · técnicos com mais faltas e atestados")
        dimensoes_tecnico = [
            coluna for coluna in ("Técnico", "Login", "Monitor", "Base") if coluna in recorte.columns
        ]
        if not dimensoes_tecnico or recorte.empty:
            st.info("Sem dados suficientes para identificar técnicos no recorte.")
        else:
            alerta = _ranking_alerta(recorte, colunas_mes, dimensoes_tecnico)
            if alerta.empty:
                st.success("Nenhuma FALTA ou ATESTADO registrado no mês para os filtros selecionados.")
            else:
                st.dataframe(_tabela_percentual(alerta), hide_index=True, width="stretch")

    # ── Resumo por Monitor e Base (leitura densa) ─────────────────────────
    resumo_consolidado = _resumo_por_dimensoes(recorte, colunas_mes, ["Monitor", "Base"])
    colunas_base = [c for c in COLUNAS_IDENTIDADE if c in recorte.columns]
    aba_tabela, aba_resumo = st.tabs(["Tabela detalhada", "Resumo por Monitor e Base"])
    with aba_tabela:
        st.dataframe(
            recorte.loc[:, [*colunas_base, *colunas_mes]],
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Cada coluna é um dia da planilha externa. Células vazias são pendência e "
            "nunca são convertidas em presença."
        )
    with aba_resumo:
        if resumo_consolidado.empty:
            st.caption("Sem dados suficientes para agrupar por Monitor e Base.")
        else:
            colunas = [c for c in COLUNAS_RESUMO if c in resumo_consolidado.columns]
            st.dataframe(
                _tabela_percentual(resumo_consolidado[colunas]),
                hide_index=True,
                width="stretch",
            )

    recorte_exportacao = recorte.loc[:, [*colunas_base, *colunas_mes]]
    st.download_button(
        "⬇️ Exportar painel executivo (Excel)",
        data=gerar_excel_executivo_presenca(recorte_exportacao, resumo_consolidado),
        file_name=f"presenca_executivo_{normalizar_chave(mes).replace(' ', '_') or 'mes'}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="presenca_exportar_executivo",
        width="stretch",
        help="Inclui o recorte filtrado e uma aba de resumo por Monitor/Base.",
    )
    return recorte_exportacao


# ====================================================
# ✍️ BLOCO 5: CHAMADA DIÁRIA (PLANILHA EXTERNA)
# ====================================================
def _resumo_status_externo(df: pd.DataFrame, dia: date) -> dict[str, int]:
    """Contagem das situações da planilha externa para uma data."""
    rotulo = coluna_dia(dia)
    valores = (
        df[rotulo].map(status_cellula)
        if rotulo in df.columns
        else pd.Series("", index=df.index, dtype="object")
    )
    contagem = valores.value_counts()
    resumo: dict[str, int] = {"Pendentes": int(valores.eq("").sum())}
    for status in OPCOES_STATUS_DIA[1:]:
        if status in contagem.index:
            resumo[status] = int(contagem[status])
    for status, quantidade in contagem.items():
        if status and status not in resumo:
            resumo[str(status)] = int(quantidade)
    return resumo


def _filtros_chamada(dados: pd.DataFrame, dias: list[date], hoje: date) -> tuple[date, list[date]]:
    """Data da chamada, visualização e filtros de equipe (devolve os dias)."""
    passados = [dia for dia in dias if dia <= hoje]
    dia_padrao = passados[-1] if passados else dias[0]
    chave = _chave_data(dias[0])
    if chave not in st.session_state or st.session_state[chave] not in dias:
        st.session_state[chave] = dia_padrao

    with st.container(border=True):
        col_data, col_unidade, col_monitor = st.columns([1, 1.4, 1.4])
        with col_data:
            dia_escolhido = st.selectbox(
                "Data da chamada",
                dias,
                key=chave,
                format_func=lambda valor: valor.strftime("%d/%m/%Y"),
            )
        with col_unidade:
            unidades = _opcoes(dados, "U.N.")
            st.multiselect(
                "U.N. cadastral",
                unidades,
                key="absenteismo_unidades",
                placeholder="Todas as unidades",
                help="Filtra a equipe exibida; não altera a planilha.",
            )
        with col_monitor:
            monitores = _opcoes(dados, "Monitor")
            st.multiselect(
                "Monitor",
                monitores,
                key="absenteismo_monitores",
                placeholder="Todos os monitores",
            )
        col_busca, col_visual = st.columns([2, 1])
        with col_busca:
            st.text_input(
                "Localizar técnico",
                placeholder="Digite nome ou login…",
                key="absenteismo_busca",
            )
        with col_visual:
            visualizacao = st.selectbox(
                "Visualização",
                ["Chamada do dia", "Preenchimento por período"],
                key="absenteismo_visualizacao",
            )
        dias_visiveis = [dia_escolhido]
        if visualizacao == "Preenchimento por período":
            escolhidos = st.multiselect(
                "Dias do período",
                dias,
                default=[dia_escolhido],
                key="absenteismo_periodo_dias",
                format_func=lambda valor: valor.strftime("%d/%m"),
                help="Selecione poucos dias para manter as situações legíveis.",
            )
            dias_visiveis = sorted(escolhidos) or [dia_escolhido]
        st.caption(
            "Estes filtros afetam somente o preenchimento; eles não alteram a planilha."
        )
    if not passados:
        st.info("A planilha só tem datas futuras: confira o ano das colunas diárias.")
    return dia_escolhido, dias_visiveis


def _equipe_da_chamada(dados: pd.DataFrame) -> pd.DataFrame:
    """Equipe filtrada pelos seletores da chamada."""
    return filtrar_equipe(
        dados,
        unidades=st.session_state.get("absenteismo_unidades") or [],
        monitores=st.session_state.get("absenteismo_monitores") or [],
        busca=st.session_state.get("absenteismo_busca") or "",
    )


def _configuracao_editor(
    tabela: pd.DataFrame, dias_visiveis: list[date]
) -> dict[str, Any]:
    """Identidade protegida e células de status que abrem o diálogo."""
    configuracao: dict[str, Any] = {
        coluna: st.column_config.TextColumn(coluna, width="medium")
        for coluna in COLUNAS_IDENTIDADE
        if coluna in tabela.columns
    }
    for dia in dias_visiveis:
        coluna_status = "Status" if len(dias_visiveis) == 1 else dia.isoformat()
        configuracao[coluna_status] = st.column_config.ButtonColumn(
            "Status" if len(dias_visiveis) == 1 else f"{dia:%d/%m}",
            help="Clique para escolher o status em uma janela.",
            type="tertiary", width="medium",
            key=f"presenca_status_{dia.isoformat()}",
        )
    return configuracao


def _fechar_chamada(equipe: pd.DataFrame, dia: date) -> None:
    """Conclui a chamada do dia: confere a planilha remota e grava o fechamento.

    O fechamento é um retrato auditável (equipe, totais, recorte e assinatura)
    gravado em ``fechamentos_presenca`` na mesma planilha do controle. Ele não
    trava a lista: novas correções exigem um novo fechamento.
    """
    detalhes = montar_tabela(equipe, [dia]).rename(columns={"Status": dia})
    if detalhes.empty or "Login" not in detalhes.columns:
        st.caption("Sem equipe no recorte para concluir a chamada.")
        return
    pendentes = int(detalhes[dia].map(status_cellula).eq("").sum())
    st.write(
        f"{dia:%d/%m/%Y} · {len(detalhes)} técnico(s) no recorte · "
        f"{pendentes} pendente(s)."
    )
    st.caption(
        "O fechamento grava um retrato deste recorte no Drive, sem bloquear correções "
        "futuras. O responsável informado é declaratório, não é autenticação."
    )
    with st.form("presenca_fechar_form"):
        responsavel = st.text_input("Responsável pelo fechamento")
        confirma_pendencias = st.checkbox("Confirmo concluir mesmo com pendências")
        confirma_conferencia = st.checkbox("Conferi a data, a equipe e os totais acima")
        concluir = st.form_submit_button("Concluir chamada")
    if concluir:
        try:
            if not confirma_conferencia:
                raise ValueError("Confirme a conferência da chamada.")
            evento = fechar_chamada(
                detalhes, dia, responsavel, confirma_pendencias, fonte_grade=False
            )
        except Exception as exc:
            st.error(f"Fechamento não confirmado: {exc}")
        else:
            st.session_state["presenca_ultimo_fechamento"] = evento
            st.success(
                f"Fechamento registrado no Drive por {evento['Responsável']} "
                f"às {evento['Horário']}."
            )

    ultimo = st.session_state.get("presenca_ultimo_fechamento")
    if ultimo and ultimo.get("Data") == dia.isoformat():
        if ultimo.get("Assinatura") == assinatura(detalhes[["Login", dia]]):
            st.caption("O recorte atual confere com o último fechamento desta data.")
        else:
            st.warning(
                "O recorte ou as marcações mudaram desde o último fechamento. Conclua "
                "novamente para registrar a nova versão."
            )
    if st.button("Consultar fechamentos desta data no Drive", key="presenca_consultar_fechamentos"):
        try:
            historico = consultar_fechamentos(dia)
        except Exception as exc:  # pragma: no cover - depende do Drive em runtime
            st.error(f"Não foi possível consultar os fechamentos: {exc}")
        else:
            if historico.empty:
                st.info("Nenhum fechamento encontrado para esta data.")
            else:
                st.dataframe(historico, hide_index=True, width="stretch")


def _limpar_dialogo_status() -> None:
    st.session_state.pop("presenca_dialogo_status", None)


@st.dialog("Escolher status", width="small", on_dismiss=_limpar_dialogo_status)
def _dialogo_status(original: pd.DataFrame, dia: date) -> None:
    """Edita só a célula escolhida, preservando a conferência remota ao salvar."""
    tabela = montar_tabela(original, [dia])
    pessoa = original.iloc[0]
    st.write(f"**{pessoa.get('Técnico', '')}** · {dia:%d/%m/%Y}")
    opcoes = opcoes_status(tabela, "Status")
    atual = tabela.iloc[0]["Status"]
    with st.form("presenca_status_form"):
        escolhido = st.selectbox(
            "Status", opcoes,
            index=opcoes.index(atual) if atual in opcoes else 0,
            format_func=lambda valor: valor or "Não preenchido",
            key="presenca_status_escolhido",
        )
        cancelar, confirmar = st.columns(2)
        cancelado = cancelar.form_submit_button("Cancelar", width="stretch")
        enviado = confirmar.form_submit_button("Salvar status", type="primary", width="stretch")
    if cancelado:
        _limpar_dialogo_status()
        _rerun()
        return
    if not enviado:
        return
    tabela.loc[:, "Status"] = escolhido
    try:
        ok, motivo, remoto, quantidade = salvar(original, tabela, [dia])
    except Exception as exc:
        st.error(f"Não foi possível salvar o status: {exc}")
        return
    if not ok:
        st.error(motivo or "A planilha não confirmou a gravação.")
        return
    st.session_state[CHAVE_PLANILHA] = remoto
    st.session_state["presenca_status_sucesso"] = (
        "Status salvo." if quantidade else "Status mantido, sem alterações."
    )
    _limpar_dialogo_status()
    _rerun()


def _processar_botoes_status(equipe: pd.DataFrame, dias: list[date]) -> None:
    for dia in dias:
        clique = st.session_state.get(f"presenca_status_{dia.isoformat()}")
        if clique is None:
            continue
        linha = clique.row
        if not isinstance(linha, int) or not 0 <= linha < len(equipe):
            st.error("Não foi possível identificar o técnico selecionado.")
            return
        st.session_state.pop("presenca_status_escolhido", None)
        # Snapshot da linha no clique: não trocar o alvo se o recorte mudar.
        st.session_state["presenca_dialogo_status"] = (equipe.iloc[[linha]].copy(), dia)
        break
    alvo = st.session_state.get("presenca_dialogo_status")
    if alvo is not None:
        _dialogo_status(*alvo)


def renderizar_chamada_diaria(dados: pd.DataFrame, hoje: date) -> None:
    """Chamada com escolha de status em diálogo e gravação na planilha externa."""
    if dados.empty:
        render_empty_state(
            tipo="filtro",
            titulo="Sem planilha de presença carregada",
            descricao=(
                "Não há equipe para preencher. Confira a conexão com o Drive e use "
                "Atualizar registros para reler a lista_de_presenca."
            ),
        )
        return
    dias = datas_da_planilha(dados, referencia=hoje)
    if not dias:
        st.warning(
            "A planilha de presença não tem colunas de dia reconhecíveis (ex.: 1/nov.)."
        )
        return

    dia_escolhido, dias_visiveis = _filtros_chamada(dados, dias, hoje)
    equipe = _equipe_da_chamada(dados)
    if equipe.empty:
        st.info(
            "Nenhum técnico encontrado. Ajuste a U.N. cadastral, o monitor ou a busca."
        )
        return

    resumo = _resumo_status_externo(equipe, dia_escolhido)
    preenchidos = len(equipe) - resumo["Pendentes"]
    st.caption(
        f"{len(equipe)} técnicos · {preenchidos} preenchidos · {resumo['Pendentes']} pendentes"
    )
    mensagem = st.session_state.pop("presenca_status_sucesso", None)
    if mensagem:
        st.success(mensagem)

    col_pendentes, col_recarregar = st.columns([1.4, 1])
    with col_pendentes:
        somente_pendentes = st.toggle("Somente pendentes", key="presenca_so_pendentes")
    with col_recarregar:
        if st.button("Recarregar da planilha", key="diario_bordo_recarregar", width="stretch"):
            carregar_planilha(forcar=True)
            _rerun()
    if somente_pendentes:
        pendentes = pd.Series(False, index=equipe.index)
        for dia in dias_visiveis:
            rotulo = coluna_dia(dia)
            valores = (
                equipe[rotulo].map(status_cellula)
                if rotulo in equipe.columns
                else pd.Series("", index=equipe.index, dtype="object")
            )
            pendentes |= valores.eq("")
        equipe = equipe.loc[pendentes].copy()
    if equipe.empty:
        st.success("Chamada concluída para os dias exibidos. Nenhum pendente no recorte.")
        return

    tabela = montar_tabela(equipe, dias_visiveis)
    configuracao = _configuracao_editor(tabela, dias_visiveis)
    tabela_editor = tabela.copy()
    for dia in dias_visiveis:
        coluna_status = "Status" if len(dias_visiveis) == 1 else dia.isoformat()
        tabela_editor[coluna_status] = tabela_editor[coluna_status].replace("", "Não preenchido")
    for dia in dias_visiveis:
        coluna_edicao = f"Editar {dia:%d/%m}"
        chave_edicao = _chave_editar_ocorrencia(dia)
        tabela_editor[coluna_edicao] = ":material/edit:"
        configuracao[coluna_edicao] = st.column_config.ButtonColumn(
            "Editar",
            width="small",
            help="Editar registro do dia",
            type="tertiary",
            key=chave_edicao,
        )
    st.caption("Clique no status para alterar · lápis para ocorrência · não preenchido é pendência")
    st.data_editor(
        tabela_editor,
        hide_index=True,
        num_rows="fixed",
        disabled=list(COLUNAS_IDENTIDADE),
        column_config=configuracao,
        column_order=list(tabela_editor.columns),
        height=min(600, 40 + len(equipe) * 30),
        width="stretch",
        alt="Chamada diária de presença por técnico e data",
        key=f"absenteismo_planilha_editor_{dias_visiveis[0]:%Y_%m_%d}",
    )
    if not st.session_state.get(CHAVE_DIALOGO_OCORRENCIA):
        _processar_botoes_status(equipe, dias_visiveis)
    if not st.session_state.get("presenca_dialogo_status"):
        _processar_botoes_ocorrencia(equipe, dias_visiveis)
    with st.expander("Exportar recorte da chamada", expanded=False):
        st.download_button(
            "Baixar chamada em Excel",
            data=gerar_excel_executivo_presenca(equipe, pd.DataFrame()),
            file_name=f"chamada_presenca_{dia_escolhido:%Y_%m_%d}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="presenca_exportar_chamada_externa",
        )
    with st.expander("Concluir chamada e consultar fechamentos", expanded=False):
        _fechar_chamada(equipe, dia_escolhido)



# ====================================================
# 📓 BLOCO 6: OCORRÊNCIAS (DIÁRIO DE BORDO)
# ====================================================
def _formulario_ocorrencia(dados: pd.DataFrame, registros: pd.DataFrame) -> None:
    """Formulário de lançamento de uma nova ocorrência na aba do Diário."""
    tecnico_opcoes = tecnicos_sugeridos(registros) or _opcoes(dados, "Técnico")
    if not tecnico_opcoes:
        st.info(
            "Nenhum técnico disponível para lançamento. Carregue a planilha de presença "
            "para sugerir nomes."
        )
        return
    with st.form("diario_bordo_formulario", clear_on_submit=True):
        col_tecnico, col_base = st.columns(2)
        with col_tecnico:
            tecnico = st.selectbox("Técnico", tecnico_opcoes, key="diario_bordo_tecnico")
        with col_base:
            base = st.selectbox(
                "Base", bases_sugeridas(registros), key="diario_bordo_base"
            )
        col_tipo, col_situacao = st.columns(2)
        with col_tipo:
            tipo = st.selectbox("Tipo", TIPOS_PADRAO, key="diario_bordo_tipo")
        with col_situacao:
            situacao = st.selectbox(
                "Situação", SITUACOES_PADRAO, key="diario_bordo_situacao"
            )
        col_inicio, col_fim = st.columns(2)
        with col_inicio:
            inicio = st.date_input("Data de início", value=agora_operacao().date(), key="diario_bordo_inicio")
        with col_fim:
            fim = st.date_input("Data de fim", value=agora_operacao().date(), key="diario_bordo_fim")
        responsavel = st.text_input("Responsável", key="diario_bordo_responsavel")
        observacoes = st.text_area("Observações", key="diario_bordo_observacoes", height=80)
        enviado = st.form_submit_button("Registrar ocorrência", type="primary")

    if not enviado:
        return
    if fim < inicio:
        st.error("A data de fim não pode ser anterior à data de início.")
        return
    if not responsavel.strip():
        st.error("Informe o responsável pelo lançamento.")
        return
    sucesso, erro = registrar_ocorrencia(
        data_hora=agora_operacao().strftime("%d/%m/%Y %H:%M"),
        tecnico=tecnico,
        base=base,
        tipo=tipo,
        data_inicio=inicio.strftime("%d/%m/%Y"),
        data_fim=fim.strftime("%d/%m/%Y"),
        situacao=situacao,
        responsavel=responsavel.strip(),
        observacoes=observacoes.strip(),
    )
    if not sucesso:
        st.error(erro or "A planilha não confirmou o lançamento.")
        return
    _invalidar_ocorrencias(f"Ocorrência de {tecnico} registrada em {inicio:%d/%m/%Y}.")
    _rerun()


def _histórico_ocorrencias(registros: pd.DataFrame, hoje: date) -> pd.DataFrame:
    """Filtros, indicadores, tabela e ação de resolução do histórico."""
    col_tipo, col_situacao, col_janela = st.columns([1, 1, 1])
    with col_tipo:
        tipo_filtro = st.selectbox(
            "Tipo de ocorrência", ["Todos", *TIPOS_PADRAO], key="diario_bordo_filtro_tipo"
        )
    with col_situacao:
        situacao_filtro = st.selectbox(
            "Situação", ["Todas", *SITUACOES_PADRAO], key="diario_bordo_filtro_situacao"
        )
    with col_janela:
        janela = st.slider(
            "Janela (dias)", min_value=7, max_value=365, value=90, step=7,
            key="diario_bordo_janela",
        )

    recorte = registros.copy()
    data_inicio = pd.to_datetime(recorte["_inicio"], errors="coerce")
    limite = pd.Timestamp(hoje) - pd.Timedelta(days=int(janela))
    recorte = recorte.loc[data_inicio.isna() | data_inicio.ge(limite)]
    if tipo_filtro != "Todos":
        recorte = recorte.loc[recorte["Tipo"].eq(tipo_filtro)]
    if situacao_filtro != "Todas":
        recorte = recorte.loc[recorte["Situação"].eq(situacao_filtro)]

    ativos = recorte.loc[recorte["Status"].ne(STATUS_CANCELADO)]
    render_kpi_row(
        [
            {
                "label": "Ocorrências",
                "valor": formatar_inteiro(len(recorte)),
                "sub": f"últimos {janela} dias",
                "icone": "list_alt",
                "tema": "azul",
            },
            {
                "label": "Técnicos envolvidos",
                "valor": formatar_inteiro(ativos["Técnico"].nunique() if not ativos.empty else 0),
                "sub": "Nomes distintos no recorte",
                "icone": "groups",
                "tema": "verde",
            },
            {
                "label": "Em aberto",
                "valor": formatar_inteiro(
                    int(ativos["Situação"].ne("Resolvido").sum()) if not ativos.empty else 0
                ),
                "sub": "Aberto ou em análise",
                "icone": "pending_actions",
                "tema": "laranja",
            },
            {
                "label": "Dias corridos",
                "valor": formatar_inteiro(
                    int(pd.to_numeric(ativos["Dias Corridos"], errors="coerce").fillna(0).sum())
                    if not ativos.empty
                    else 0
                ),
                "sub": f"{formatar_inteiro(int(pd.to_numeric(ativos['Dias Úteis'], errors='coerce').fillna(0).sum()) if not ativos.empty else 0)} dias úteis",
                "icone": "calendar_month",
                "tema": "cinza",
            },
        ],
        colunas=4,
    )

    colunas = [
        coluna
        for coluna in (
            "Data/Hora",
            "Técnico",
            "Base",
            "Tipo",
            "Data Início",
            "Data Fim",
            "Situação",
            "Responsável",
            "Observações",
        )
        if coluna in recorte.columns
    ]
    if recorte.empty:
        st.caption("Nenhuma ocorrência no recorte selecionado.")
    else:
        st.dataframe(recorte.loc[:, colunas], hide_index=True, width="stretch")

    pendentes = recorte.loc[recorte["Situação"].ne("Resolvido") & recorte["ID"].ne("")]
    if pendentes.empty:
        return recorte
    with st.expander("Marcar ocorrência como resolvida", expanded=False):
        rotulos = {
            linha["ID"]: f"{linha['Técnico']} · {linha['Tipo']} · {linha['Data Início']} · {linha['ID']}"
            for _, linha in pendentes.iterrows()
        }
        escolhido = st.selectbox(
            "Lançamento",
            list(rotulos),
            format_func=lambda valor: str(rotulos.get(valor, valor)),
            key="diario_bordo_resolver_alvo",
        )
        if st.button("Marcar como resolvido", key="diario_bordo_resolver"):
            if escolhido is None:
                st.error("Selecione um lançamento válido.")
            else:
                sucesso, erro = atualizar_situacao(escolhido, "Resolvido")
                if not sucesso:
                    st.error(erro or "A planilha não confirmou a atualização.")
                else:
                    _invalidar_ocorrencias("Ocorrência marcada como resolvida.")
                    _rerun()
    return recorte


# ====================================================
# 🚀 BLOCO 7: PÁGINA
# ====================================================
def _render_painel_executivo(dados: pd.DataFrame, hoje: date) -> None:
    """Aba 1 — painel executivo da planilha externa (somente leitura)."""
    with secao(
        "Painel executivo",
        icone="📊",
        subtitulo="Situações do mês por técnico, monitor e base — somente leitura.",
    ):
        recorte = renderizar_painel_executivo(dados, hoje)
    if isinstance(recorte, pd.DataFrame) and not recorte.empty:
        secao_exportacao(
            recorte,
            nome_arquivo="presenca_recorte_executivo",
            chave="presenca_recorte_executivo",
            titulo="Exportação",
            subtitulo="Recorte do painel executivo em CSV e Excel.",
        )


def _render_forca_trabalho(dados: pd.DataFrame) -> None:
    """Aba 2 — disponibilidade estimada do quadro (grade ``absenteismo``)."""
    if dados.empty:
        return
    registros_grade = carregar_forca_trabalho()
    if registros_grade.empty:
        st.caption(
            "Força de trabalho indisponível nesta sessão: a grade de ausências "
            "(aba absenteismo) não pôde ser lida. A chamada diária segue funcionando."
        )
        return
    with secao(
        "Força de trabalho",
        icone="👷",
        subtitulo="Disponibilidade estimada a partir do quadro e das ausências registradas.",
    ):
        colunas_quadro = [
            coluna
            for coluna in ("RE", "Login", "Técnico", "Monitor", "Base", "U.N.")
            if coluna in dados.columns
        ]
        resumo_forca, detalhes_forca = calcular_forca_trabalho(
            dados.loc[:, colunas_quadro], registros_grade, agora_operacao().date()
        )
        if resumo_forca.empty:
            st.info("Sem quadro cadastrado para estimar a disponibilidade.")
        else:
            render_forca_trabalho(resumo_forca, detalhes_forca, agora_operacao().date())


def _render_ocorrencias(
    dados: pd.DataFrame,
    registros: pd.DataFrame,
    erro_registros: str | None,
    hoje: date,
) -> None:
    """Aba 3 — histórico e lançamento de ocorrências do Diário de Bordo."""
    with secao(
        "Ocorrências",
        icone="📓",
        subtitulo="Faltas, atestados, suspensões, licenças e afastamentos.",
    ):
        if erro_registros:
            render_insight(erro_registros, tipo="alerta", titulo="Diário de Bordo indisponível")
        if registros.empty:
            st.info(
                "Nenhum lançamento no Diário de Bordo. Registre a primeira ocorrência "
                "abaixo; a aba diario_de_bordo é criada na planilha configurada."
            )
            recorte = registros
        else:
            recorte = _histórico_ocorrencias(registros, hoje)
        st.markdown("##### Novo lançamento")
        _formulario_ocorrencia(dados, registros)
    if isinstance(recorte, pd.DataFrame) and not recorte.empty:
        secao_exportacao(
            recorte.drop(columns=["_inicio", "_fim"], errors="ignore"),
            nome_arquivo="diario_de_bordo",
            chave="diario_bordo_exportacao",
            titulo="Exportação",
            subtitulo="Histórico de ocorrências do recorte em CSV e Excel.",
        )


def main() -> None:
    """Renderiza o Diário de Bordo completo."""
    st.set_page_config(page_title=f"{PAGINA} | TOTALE", page_icon="📓", layout="wide")
    aplicar_estilo()
    render_page_sidebar_theme_selector()

    hoje = agora_operacao().date()
    dados = carregar_planilha()
    erro_presenca = st.session_state.get("diario_bordo_erro_presenca")
    atualizar_historico = st.button("Atualizar histórico", key="diario_bordo_atualizar_historico")
    registros, erro_registros = carregar_ocorrencias(forcar=atualizar_historico)
    atualizado_em = st.session_state.get("diario_bordo_atualizado_em")
    if atualizado_em:
        st.caption(f"Histórico atualizado em {atualizado_em:%d/%m/%Y %H:%M:%S} (São Paulo).")

    abrir_dashboard(
        PAGINA,
        subtitulo=(
            "Presença diária e ocorrências da equipe."
        ),
        icone="📓",
        secoes=(),
        resumo=None,
        registros=len(dados) if isinstance(dados, pd.DataFrame) and not dados.empty else None,
        origem="lista_de_presenca (executivo e chamada) · diario_de_bordo (ocorrências)",
        mostrar_sumario=False,
    )
    if erro_presenca:
        render_insight(erro_presenca, tipo="alerta", titulo="Lista de presença indisponível")
    sucesso_ocorrencia = st.session_state.pop(CHAVE_SUCESSO_OCORRENCIA, None)
    if sucesso_ocorrencia:
        st.success(sucesso_ocorrencia)

    aba_executivo, aba_chamada, aba_ocorrencias = st.tabs(
        list(ABAS_PRINCIPAIS), key=CHAVE_ABA_PRINCIPAL
    )

    with aba_executivo:
        _render_painel_executivo(dados, hoje)

    with aba_chamada:
        with secao(
            "Preencher presença do dia",
            icone="🗓️",
            subtitulo="Gravação célula a célula na planilha lista_de_presenca.",
        ):
            renderizar_chamada_diaria(dados, hoje)
        with st.expander("Força de trabalho", expanded=False):
            _render_forca_trabalho(dados)

    with aba_ocorrencias:
        _render_ocorrencias(dados, registros, erro_registros, hoje)

    fechar_dashboard()


if __name__ == "__main__":
    main()
