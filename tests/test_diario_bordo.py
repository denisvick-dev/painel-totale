"""Regressões de integridade e atualização do Diário, sem acesso ao Sheets."""
import sys
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest

from pages import diario_bordo as pagina
from services import diario_bordo as dados


@pytest.fixture
def argumentos():
    return dict(data_hora="", tecnico="Ana", base="CAPITAL", tipo="Falta",
                data_inicio="09/12/2026", data_fim="09/12/2026",
                situacao="Aberto", responsavel="", observacoes="=teste")


@pytest.mark.parametrize("alteracoes", [
    {"tecnico": " "}, {"tipo": "Inválido"}, {"situacao": "Inválida"},
    {"data_inicio": "31/02/2026"}, {"data_fim": "08/12/2026"},
    {"data_inicio": None},
])
def test_validacao_antes_de_acessar_planilha(monkeypatch, argumentos, alteracoes):
    obter = Mock()
    monkeypatch.setattr(dados, "_obter_aba", obter)
    argumentos.update(alteracoes)
    sucesso, erro = dados.registrar_ocorrencia(**argumentos)
    assert not sucesso and erro
    obter.assert_not_called()


def test_escrita_respeita_ordem_real_e_sanitiza(monkeypatch, argumentos):
    cabecalho = list(reversed(dados.COLUNAS_DIARIO))
    ws = Mock()
    ws.get_all_values.return_value = [cabecalho]
    monkeypatch.setattr(dados, "_obter_aba", lambda: ws)
    assert dados.registrar_ocorrencia(**argumentos) == (True, None)
    linha = ws.append_row.call_args.args[0]
    registro = dict(zip(cabecalho, linha))
    assert registro["Técnico"] == "Ana"
    assert registro["Observações"] == "'=teste"
    assert registro["Data Início"] == "09/12/2026"
    assert ws.append_row.call_args.kwargs == {"value_input_option": "RAW"}


@pytest.mark.parametrize("cabecalho", [
    list(dados.COLUNAS_DIARIO[:-1]),
    [*dados.COLUNAS_DIARIO, "ID"],
])
def test_cabecalho_incompativel_nao_grava(monkeypatch, argumentos, cabecalho):
    ws = Mock()
    ws.get_all_values.return_value = [cabecalho]
    monkeypatch.setattr(dados, "_obter_aba", lambda: ws)
    assert not dados.registrar_ocorrencia(**argumentos)[0]
    ws.append_row.assert_not_called()


def test_planilha_vazia_recebe_cabecalho(monkeypatch, argumentos):
    ws = Mock()
    ws.get_all_values.return_value = []
    monkeypatch.setattr(dados, "_obter_aba", lambda: ws)
    assert dados.registrar_ocorrencia(**argumentos) == (True, None)
    assert ws.append_row.call_args_list[0].args[0] == list(dados.COLUNAS_DIARIO)
    assert ws.append_row.call_count == 2


@pytest.mark.parametrize("ausente", [True, False])
def test_cria_aba_apenas_se_inexistente(monkeypatch, ausente):
    class WorksheetNotFound(Exception):
        pass

    monkeypatch.setitem(sys.modules, "gspread.exceptions",
                        SimpleNamespace(WorksheetNotFound=WorksheetNotFound))
    monkeypatch.setattr(dados, "obter_sheet_id_diario", lambda: "planilha")
    planilha = Mock()
    planilha.worksheet.side_effect = WorksheetNotFound() if ausente else PermissionError()
    monkeypatch.setattr(dados, "_obter_cliente_gspread",
                        lambda: SimpleNamespace(open_by_key=lambda _: planilha))
    if ausente:
        assert dados._obter_aba() is planilha.add_worksheet.return_value
        planilha.add_worksheet.assert_called_once()
    else:
        with pytest.raises(PermissionError):
            dados._obter_aba()
        planilha.add_worksheet.assert_not_called()


def test_cache_recarga_e_preservacao_em_falha(monkeypatch):
    estado = {}
    monkeypatch.setattr(pagina, "st", SimpleNamespace(session_state=estado))
    ler = Mock(side_effect=[
        (pd.DataFrame([{"ID": "1", "Técnico": "Ana", "Tipo": "Falta", "Data Início": "09/12/2026", "Data Fim": "09/12/2026"}]), None),
        (pd.DataFrame(), "Sem conexão"),
        (pd.DataFrame([{"ID": "2", "Técnico": "Bia", "Tipo": "Falta", "Data Início": "09/12/2026", "Data Fim": "09/12/2026"}]), None),
    ])
    monkeypatch.setattr(pagina, "ler_registros", ler)
    assert pagina.carregar_ocorrencias()[0].iloc[0]["ID"] == "1"
    instante = estado["diario_bordo_atualizado_em"]
    pagina.carregar_ocorrencias()
    assert ler.call_count == 1
    historico, erro = pagina.carregar_ocorrencias(forcar=True)
    assert erro == "Sem conexão" and historico.iloc[0]["ID"] == "1"
    assert estado["diario_bordo_atualizado_em"] == instante
    historico, erro = pagina.carregar_ocorrencias(forcar=True)
    assert erro is None and historico.iloc[0]["ID"] == "2"


def test_invalidacao_preserva_grade_e_feedback(monkeypatch):
    estado = {pagina.CHAVE_OCORRENCIAS: pd.DataFrame(),
              pagina.CHAVE_SESSAO_REGISTROS: "grade",
              "diario_bordo_erro_registros": "erro"}
    monkeypatch.setattr(pagina, "st", SimpleNamespace(session_state=estado))
    pagina._invalidar_ocorrencias("Salvo")
    assert pagina.CHAVE_OCORRENCIAS not in estado
    assert "diario_bordo_erro_registros" not in estado
    assert estado[pagina.CHAVE_SESSAO_REGISTROS] == "grade"
    assert estado[pagina.CHAVE_SUCESSO_OCORRENCIA] == "Salvo"


def test_fuso_operacao_na_virada_do_dia(monkeypatch):
    class Relogio:
        @staticmethod
        def now(fuso):
            return datetime(2026, 12, 10, 1, tzinfo=timezone.utc).astimezone(fuso)

    monkeypatch.setattr(dados, "datetime", Relogio)
    agora = dados.agora_operacao()
    assert str(agora.tzinfo) == "America/Sao_Paulo"
    assert agora.strftime("%d/%m/%Y %H:%M") == "09/12/2026 22:00"


def test_resolucao_valida_situacao_antes_de_acessar_planilha(monkeypatch):
    obter = Mock()
    monkeypatch.setattr(dados, "_obter_aba", obter)
    assert not dados.atualizar_situacao("1", "Inválida")[0]
    obter.assert_not_called()


def test_normalizacao_preserva_campos_sem_login():
    registro = {"ID": "db1", "Técnico": "Ana", "Tipo": "Falta",
                "Data Início": "09/12/2026", "Data Fim": "10/12/2026",
                "Situação": "Em análise", "Responsável": "Bia",
                "Observações": "Conferir documento"}
    normalizado = dados.normalizar_ocorrencias(pd.DataFrame([registro]))
    assert len(normalizado) == 1
    for campo, valor in registro.items():
        assert normalizado.iloc[0][campo] == valor
    assert normalizado.iloc[0]["Dias Corridos"] == 2


def test_resolver_rotulos_iguais_usa_id(monkeypatch):
    from streamlit.testing.v1 import AppTest

    atualizar = Mock(return_value=(True, None))
    monkeypatch.setattr(pagina, "atualizar_situacao", atualizar)
    app = AppTest.from_string('''
from datetime import date
import pandas as pd
from pages.diario_bordo import _histórico_ocorrencias
from services.diario_bordo import normalizar_ocorrencias
registros = normalizar_ocorrencias(pd.DataFrame([
    {"ID": id_, "Técnico": "Ana", "Tipo": "Falta", "Situação": "Aberto",
     "Data Início": "09/12/2026", "Data Fim": "09/12/2026"}
    for id_ in ("db1", "db2")
]))
registros["Status"] = "Ativo"
_histórico_ocorrencias(registros, date(2026, 12, 9))
''').run()
    assert not app.exception
    seletor = app.selectbox(key="diario_bordo_resolver_alvo")
    assert len(seletor.options) == 2
    seletor.select("db2").run()
    app.button(key="diario_bordo_resolver").click().run()
    assert not app.exception
    atualizar.assert_called_once_with("db2", "Resolvido")
    assert app.session_state[pagina.CHAVE_SUCESSO_OCORRENCIA] == "Ocorrência marcada como resolvida."
