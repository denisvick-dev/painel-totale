<div align="center">

![Totale Tecnologia](https://img.shields.io/badge/TOTALE-TECNOLOGIA-F37C04?style=for-the-badge&labelColor=012869)

# 📊 Painel TOTALE

### Plataforma Corporativa de Gestão de Ativos e Indicadores

[![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?style=flat&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![Google Sheets](https://img.shields.io/badge/Google_Sheets-34A853?style=flat&logo=google-sheets&logoColor=white)](https://sheets.google.com/)
[![Plotly](https://img.shields.io/badge/Plotly-3F4F75?style=flat&logo=plotly&logoColor=white)](https://plotly.com/)
[![License](https://img.shields.io/badge/License-Proprietary-red?style=flat)](LICENSE)

[🌐 Demo ao Vivo](https://painel-totale.streamlit.app) · 
[🐛 Reportar Bug](https://github.com/denisvick-dev/painel-totale/issues) · 
[✨ Solicitar Feature](https://github.com/denisvick-dev/painel-totale/issues)

</div>

---

## 📖 Sobre o Projeto

O **Painel TOTALE** é uma plataforma corporativa completa desenvolvida em [Streamlit](https://streamlit.io/) para gestão de ativos, técnicos de campo e indicadores operacionais da Totale Tecnologia. Integra-se diretamente ao [Google Sheets](https://sheets.google.com/) como backend, oferecendo dashboards interativos, controle de acesso por perfis e ferramentas de produtividade.

### 🎯 Objetivos

- ✅ Centralizar informações operacionais em uma única plataforma
- ✅ Fornecer visão em tempo real de KPIs estratégicos
- ✅ Automatizar processos manuais e reduzir erros
- ✅ Garantir rastreabilidade com auditoria completa
- ✅ Padronizar comunicações corporativas

---

## 🧭 Painéis do Portal

São **20 painéis** organizados em seis áreas. A fonte única é
[`config/navegacao.py`](config/navegacao.py) — o menu lateral e a página
**Visão Geral** consomem exatamente a lista abaixo.

### 🧭 Visão Geral
| | Painel | O que faz |
|---|---|---|
| 🏠 | **Home** | Estado das fontes, última sincronização e atalhos do portal. |
| 🧭 | **Visão Geral** | Índice de todos os dashboards, agrupados por área. |
| 🔁 | **Atualização de Dados** | Sincroniza planilhas (Sheets/Drive/upload) e alimenta os painéis. |

### 📈 Central de Performance
| | Painel | O que faz |
|---|---|---|
| 📈 | **Produção Mensal** | Pontos e O.S. por técnico, equipe e supervisor no mês. |
| ⚡ | **Quantidade de O.S.** | Volumetria, projeção de fechamento e metas por supervisor/projeto. |
| 📋 | **Consultivos** | Consultivos por base e monitor, com ranking e resumo diário. |
| 🎯 | **Metas Operacionais** | Atingimento de metas por equipe, com folga e ritmo necessário. |
| 🧮 | **Indicadores** | Painel consolidado de indicadores por período, base e categoria. |
| 📆 | **Prévia Diária** | Fechamento do dia para a diretoria: O.S., consultivo, quebras e equipe. |
| 🗓️ | **Lista de Presença** | Controle de faltas, folgas, férias e afastamentos do quadro. |
| 🧾 | **Produtividade · Contratos & Consultivos** | Visão unificada de O.S., contratos atendidos e consultivos por projeto e supervisor ([briefing](docs/BRIEFING_VISAO_OPERACIONAL.md)). |

### 🗺️ Rotas & Campo
| | Painel | O que faz |
|---|---|---|
| 🗺️ | **Rota Inicial** | Mapa e roteirização da carga inicial por município. |
| 🚏 | **Rota Geral** | Visão geral de rotas, turnos e distribuição da equipe. |
| 📊 | **Volumetria** | Técnicos escalados × montados e projeção de demanda. |
| ↩️ | **Retornos** | Retornos por equipe e cruzamento com a base Sinapse. |
| 🚙 | **1º Atendimento** | Primeiro atendimento: horários, pendências e ranking de monitores. |

### ⏱️ SLA & Quebra
| | Painel | O que faz |
|---|---|---|
| 📉 | **Quebra Geral** | Quebra de SLA consolidada, matriz executiva e auditoria. |
| 🧩 | **Quebra por Segmento** | Novos Domicílios, PME e Migração lado a lado, com causa raiz. |

### 🗂️ Cadastros & Disparos
| | Painel | O que faz |
|---|---|---|
| 👷 | **Gestão de Ativos** | Cadastro de técnicos, bases e monitores (com trilha de auditoria). |
| 📓 | **Diário de Bordo** | Registro e acompanhamento de faltas, atestados, suspensões e afastamentos (controle de frequência no Google Sheets). |

### 🧰 Utilitários
| | Painel | O que faz |
|---|---|---|
| ✉️ | **Assinatura de E-mail** | Gerador de assinatura corporativa de e-mail. |

---

## ✨ Funcionalidades

### 📊 Dashboard Operacional
- Panorama em tempo real com KPIs essenciais
- Filtros dinâmicos por Base, Monitor e Situação
- Gráficos interativos (pizza, barras, heatmap) via [Plotly](https://plotly.com/)
- Exportação em Excel e CSV
- Destaque: **Produtividade · Contratos & Consultivos** — O.S., contratos atendidos e consultivos na mesma tela, por base/supervisor ([briefing](docs/BRIEFING_VISAO_OPERACIONAL.md))

### 🗓️ Prévia Diária
- **Fluxo em três etapas** (`pages/previa_totale.py`): upload e cruzamento (ANIEL × TOA × Consultivo), dados operacionais por base (equipe, Rota Inicial e metas) e apresentação executiva
- **Regras em camada pura** (`services/previa_diaria.py`): classificação de O.S./quebra, métricas de produtividade, ND, GPON, migração, retorno WO e PME por contrato único, calendário sem domingos e projeções — testadas sem Streamlit
- **Parados sem digitação manual**: o e-mail `.msg` é lido e preenche os parados por supervisor (`extract-msg` é opcional; sem ela o corpo é varrido por expressão regular)
- **Histórico na planilha**: ao sincronizar, grava `Historico_OS`, `Historico_Consultivo`, `Config_Equipe`, `Historico_Equipe` e `Previas_Diarias`, permitindo reabrir qualquer prévia anterior
- **Apresentação fiel à diretoria**: tabela de 33 colunas com totais ponderados e detalhamento por base/supervisor, além do download da ANIEL tratada

### 🎛️ Design System & Desempenho (v3.8.0)

Versão atual: **3.8.0** — veja [`docs/DESIGN_SYSTEM.md`](docs/DESIGN_SYSTEM.md) para o guia de uso dos componentes.

- **Cartões de KPI avançados** (`components/kpi_cards.py`): variação D-1/W-1 com seta e cor semântica, sparkline SVG inline, barra de progresso contra meta, ícone Material, 6 temas e 3 densidades. `render_metric` é *drop-in replacement* de `st.metric` (nenhuma página usa mais o widget nativo)
- **Fábrica de gráficos minimalista** (`components/graficos.py`): 24 tipos (`criar_grafico("linha"|"ranking"|"cascata"|"gauge"|…)`) sobre Plotly Express com o tema `totale_min` — sem chrome, grade só no eixo Y, legenda horizontal e menu enxuto. A fábrica nunca levanta exceção: dado inválido vira figura com aviso
- **Cores oficiais em todos os gráficos**: azul `#012869` e laranja `#F37C04` lideram a paleta de 10 cores, as escalas contínuas e as faixas de gauge/bullet
- **CSS global dos componentes nativos** (`components/css_global.py`): botões, inputs, selects, abas, tabelas, alertas, upload, progresso e tooltips padronizados — injeção única por sessão (~40 KB a menos por rerun)
- **Organização de página** (`components/layout_pagina.py`): cabeçalho com contexto, sumário de âncoras, filtros fixos no topo ao rolar, seções, painéis com altura controlada, barra de ações e rodapé — ordem canônica em `ORDEM_PADRAO`
- **Carga de dados até 3× mais rápida** (`services/cache_dados.py`): requisições condicionais (ETag/`If-Modified-Since` → `304` sem reparse), cache Parquet em disco fora do repositório, downloads paralelos por fonte, sessão HTTP com pool e retry, leitura de CSV com detecção de separador/encoding
- **Processamento Pandas otimizado**: normalização vetorial de colunas (1,03 s → 0,22 s para 120 mil linhas, ~4,7×) e `otimizar_dtypes` com downcast numérico, texto→número sem perdas e categóricas opcionais (−81% de memória no caso medido)
- **Diagnóstico de desempenho** (`render_painel_desempenho`): tempos por fonte, origem do dado (rede/cache/`304`), linhas, memória e estado do cache em disco

### 🚀 Dashboards Aprimorados (v3.5.0)
- **Acabamento visual global** (`components/dashboard_kit.py`): hover com elevação nos cards de KPI, moldura de cartão nos gráficos Plotly, abas em estilo pill, expansores/tabelas arredondados e foco acessível — aplicado pelo entrypoint a todos os painéis
- **Gauge "Projeção × Meta"** com semáforo por faixas e **donut de participação por supervisor** em Metas Operacionais
- **Home com autoatualização opcional** (toggle a cada 2–15 min) e grade de KPIs declarativa (`render_kpi_grid`)
- **Fábricas de gráficos TOTALE** prontas para uso: ranking em barras, linha de tendência com média móvel, donut e gauge
- **Filtros persistentes padronizados** (`render_filtros_dashboard`) e **exportação CSV/Excel formatada** (`render_barra_exportacao`) disponíveis para todas as páginas
- **Insights automáticos** sobre qualquer série diária (`render_insights_automaticos`): variação D-1, melhor/pior dia, média móvel e concentração

### 👥 Gestão de Técnicos
- **Cadastro** de novos técnicos com validação
- **Edição rápida** de campos individuais
- **Importação em lote** via Excel/CSV
- **Desligamento** com registro de motivo
- **Histórico completo** de desligamentos

### 🗂️ Hierarquia Organizacional
- Visualização em treemap
- Análise Base → Monitor → Técnico
- Filtros multi-nível

### 📑 Relatórios Avançados
- Distribuição por Monitor
- Comparativo Ativos × Desligados
- Análise por Base
- Timeline de desligamentos

### 🔐 Segurança e Controle
- **Autenticação** por usuário e senha
- **Perfis de acesso**: Admin, Supervisor, Operador, Leitura
- **Filtros por base** conforme permissão
- **Auditoria completa** de todas as ações

### ✉️ Gerador de Assinatura de E-mail
- Template padronizado Totale
- Personalização Nome, Cargo e Telefones
- Exportação em PNG otimizado para e-mail
- Ajustes finos de posicionamento

---

## 🚀 Demonstração

### Screenshots

<details>
<summary>📊 Dashboard Principal</summary>

![Dashboard](docs/screenshots/dashboard.png)

</details>

<details>
<summary>🗂️ Hierarquia</summary>

![Hierarquia](docs/screenshots/hierarquia.png)

</details>

<details>
<summary>✉️ Gerador de Assinatura</summary>

![Assinatura](docs/screenshots/assinatura.png)

</details>

---

## 🛠️ Tecnologias

| Categoria | Tecnologias |
|-----------|-------------|
| **Framework** | Streamlit 1.52+ |
| **Linguagem** | Python 3.11+ |
| **Backend** | Google Sheets API |
| **Visualização** | Plotly, Pandas |
| **Autenticação** | Service Account OAuth 2.0 |
| **Processamento de Imagem** | Pillow |
| **Exportação** | OpenPyXL |

---

## 📋 Pré-requisitos

- Python **3.11** ou superior
- Conta Google Cloud com **Service Account**
- Planilha Google Sheets compartilhada
- Git

---

## ⚙️ Instalação Local

### 1. Clone o Repositório
```bash
git clone https://github.com/denisvick-dev/painel-totale.git
cd painel-totale
```

### 2. Crie o Ambiente Virtual
```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux/Mac
source .venv/bin/activate
```

### 3. Instale as Dependências

Para executar o portal com todas as páginas — incluindo mapas, relatórios PDF e
integrações opcionais — instale os dois manifestos:
```bash
pip install -r requirements.txt -r requirements-extras.txt
```

`requirements.txt` contém o núcleo; `requirements-extras.txt` reúne dependências de
páginas e integrações opcionais. Para desenvolver e executar a suíte completa,
instale o conjunto completo de execução e testes:
```bash
pip install -r requirements-dev.txt
```

### 4. Configure as Credenciais

Copie o arquivo de exemplo:
```bash
cp .streamlit/secrets.example.toml .streamlit/secrets.toml
```

Edite o `.streamlit/secrets.toml` com suas credenciais reais do Google Cloud e usuários.

A página de Gestão de Ativos só habilita contas declaradas em `[usuarios.<login>]`;
não há usuário/senha padrão. Configure uma senha forte antes de disponibilizar o app.

### 5. Configure o Google Sheets

1. Acesse o [Google Cloud Console](https://console.cloud.google.com/)
2. Crie um projeto ou selecione um existente
3. Ative as APIs:
   - Google Sheets API
   - Google Drive API
4. Crie uma **Service Account**
5. Baixe a chave JSON
6. Compartilhe sua planilha com o e-mail da service account
7. Preencha os dados no `secrets.toml`

### 6. Execute o Aplicativo
```bash
streamlit run streamlit_app.py
```

Acesse: **http://localhost:8501**

### Entrada de dados

Use a **Central de Atualização** para sincronizar Produção, Consultivos e Ativos.
Para bases de O.S., use o upload Excel/CSV nas páginas Quebra ou Volumetria.
Os arquivos são selecionados explicitamente; não há monitoramento de pastas locais.
A base enviada em Quebra fica compartilhada na sessão para os painéis compatíveis.

### Testes

```bash
# Guarda de sintaxe/estrutura, sem dependências externas
python tests/test_sintaxe.py

# Guarda de higiene: assets órfãos, lixo de SO, caminhos de máquina, árvore do README
python tests/test_higiene_repositorio.py

# Lint configurado no repositório
ruff check .

# Suíte completa (após instalar requirements-dev.txt)
pytest -q
```

---

## 🌐 Deploy no Streamlit Cloud

### Deploy Automático

1. Fork este repositório
2. Acesse o [Streamlit Community Cloud](https://share.streamlit.io)
3. Conecte sua conta GitHub
4. Clique em **"New app"**
5. Selecione o repositório e branch
6. Configure:
   - **Main file:** `streamlit_app.py`
   - **Python version:** `3.11`
7. Em **Advanced settings**, cole os secrets
8. Clique em **Deploy**

📚 [Guia completo do Streamlit Cloud](https://docs.streamlit.io/streamlit-community-cloud)

---

## 📁 Estrutura do Projeto

```
painel-totale/
├── streamlit_app.py              # Entry point, navegação e shell global
├── requirements.txt              # Dependências centrais de execução
├── requirements-extras.txt       # Mapas, PDF e integrações opcionais
├── requirements-dev.txt          # Runtime completo + ambiente de testes
├── requirements-test.txt         # Dependências mínimas para testes isolados
├── .ruff.toml                    # Regras de lint
├── pytest.ini                   # Testes em tests/ e imports a partir da raiz
├── README.md
├── docs/                        # Guias de manutenção e interface
│   ├── DESIGN_SYSTEM.md          # KPI, gráficos, layout e CSS
│   └── SIDEBAR_DOCUMENTATION.md  # Sidebar, temas e persistência
├── .github/workflows/quality.yml # Lint e testes em push/PR
├── .streamlit/
│   └── secrets.example.toml      # Modelo local de configuração (sem credenciais reais)
├── components/                   # Componentes compartilhados (Design System)
│   ├── componentes.py            # Design System (KPI, insight, herói, gráficos, CSS global)
│   ├── kpi_cards.py              # Cartões de KPI avançados (delta, sparkline, progresso)
│   ├── graficos.py               # Fábrica de 24 gráficos minimalistas + tema totale_min
│   ├── css_global.py             # CSS global dos componentes nativos do Streamlit
│   ├── layout_pagina.py          # Primitivas de página: secao/cabecalho_secao, sumário, filtros, rodapé
│   ├── dashboards.py             # Esqueleto único dos painéis: abrir_dashboard/secao_exportacao/fechar_dashboard
│   ├── dashboard_kit.py          # Kit v2 de dashboards: CSS global, gráficos, filtros e exportação
│   ├── sidebar.py                # Sidebar corporativa: temas, seletor e componentes
│   ├── criterios.py              # Regras de classificação operacional
│   ├── metricas_executivas.py    # Métricas e resumos executivos
│   ├── saude_dados.py            # Frescor e consistência das fontes
│   └── css_paginas.py            # Estilos reutilizáveis das páginas
├── config/                       # Parâmetros centralizados
│   ├── navegacao.py              # Menu declarativo: páginas, grupos, ícones e ordem da sidebar
│   └── settings.py               # IDs, URLs, versão e ambiente
├── services/                     # Camada de dados compartilhada (sem UI)
│   ├── datas.py                 # Parser ISO/BR, fusos e janelas de datas
│   ├── texto.py                  # Normalização e formatação pt-BR (números, colunas, logins)
│   ├── planilhas.py              # Leitura de uploads/bytes e exportação Excel/CSV padronizada
│   ├── hierarquia.py             # Hierarquia LOGIN → TÉCNICO/MONITOR/BASE com cache
│   ├── dados_sessao.py           # Chaves e leitores da base carregada na sessão
│   ├── previa_diaria.py          # Regras da Prévia Diária (consultivo, métricas, MSG e projeções)
│   ├── cache_dados.py            # Cache em disco, pool HTTP e retry
│   └── google_drive_client.py    # Clientes Google Drive/Sheets (CSV, gviz, download)
├── pages/                        # Somente páginas ativas do mapa de navegação
├── tests/                        # Testes de regressão e guardas estáticas
├── assets/                       # Ícones, imagens e marca usados pelo app
├── fonts/                        # Fontes corporativas
└── .streamlit_cache/             # Cache geoespacial versionado (Parquet)
```

> Não há diretório `old/`: scripts legados foram removidos e um teste-guarda
> (`tests/test_refatoracao_arquitetura.py`) impede que artefatos órfãos voltem.

### Organização e limpeza

- `pages/` contém somente telas registradas em `config/navegacao.py`.
- Regras de dados e integrações ficam em `services/`; componentes visuais, em `components/`.
- Guias técnicos ficam em `docs/`: [Design System](docs/DESIGN_SYSTEM.md),
  [Sidebar e temas](docs/SIDEBAR_DOCUMENTATION.md),
  [Briefing da Visão Operacional](docs/BRIEFING_VISAO_OPERACIONAL.md) e
  [Proposta de dashboards e melhorias](docs/PROPOSTA_DASHBOARDS_E_MELHORIAS.md) · [Changelog](CHANGELOG.md).
  O README é o ponto de entrada.
- `pages/login.py` (tela standalone não integrada ao portal) e
  `components/alertas_automaticos.py` (sem consumidores no app) foram removidos.
  A autenticação própria da Gestão de Ativos continua preservada.
- Fontes, imagens e `.streamlit_cache/geo_sp_2022.parquet` são usados pelo app:
  o Parquet geográfico é preservado para evitar baixar a malha novamente.
- Caches locais, ambientes virtuais e exportações não devem ser versionados.
  Os testes de higiene verificam assets órfãos e módulos sem ligação com o app.

### Padrão dos dashboards

Todo painel padronizado (`DASHBOARDS_PADRONIZADOS` em `config/navegacao.py`)
segue o mesmo esqueleto, na ordem de leitura definida por
`components/layout_pagina.py`: **cabeçalho → sumário → filtros → KPIs →
gráficos → detalhamento → exportação → rodapé**.

```python
from components.dashboards import abrir_dashboard, fechar_dashboard, secao_exportacao
from components.layout_pagina import cabecalho_secao, secao

abrir_dashboard(
    "Título do painel",
    secoes=SECOES_PAGINA,  # alimenta o sumário de âncoras
    chips={"Período": "01/10 a 15/10"},
    registros=len(df),
)
with secao("Indicadores", icone="insights"):
    ...
secao_exportacao(df, nome_arquivo="meu_painel", chave="meu_painel")
fechar_dashboard()
```

Regras que os guardas de `tests/test_organizacao_dashboards.py` fazem cumprir:

* abrir com `abrir_dashboard()` e fechar com `fechar_dashboard()`;
* corpo organizado em `secao()`/`cabecalho_secao()`;
* base vinda de `services.dados_sessao` (exceto as páginas que sincronizam as
  próprias fontes, listadas em `PAGINAS_SEM_BASE_DE_SESSAO`);
* nada de reimplementar helpers (`gerar_excel`, `ler_arquivo`, `normalizar_texto`,
  `render_kpi`, `render_hero`, …): use `services/` e `components/`.

---

## 🔐 Perfis de Acesso

| Perfil | Permissões |
|--------|-----------|
| 👑 **Admin** | Todas as funções + Auditoria |
| 🎯 **Supervisor** | Cadastro, Edição, Desligamento, Importação |
| ⚙️ **Operador** | Cadastro e Edição básica |
| 👁️ **Leitura** | Apenas visualização de dados |

---

## 🎨 Identidade Visual

Cores oficiais Totale Tecnologia:

| Cor | Hex | Uso |
|-----|-----|-----|
| 🔵 Azul Corporativo | `#012869` | Títulos, textos principais |
| 🟠 Laranja Marca | `#F37C04` | Destaques, botões, acentos |
| ⚪ Branco | `#FFFFFF` | Backgrounds |
| ⬜ Cinza Claro | `#F1F5F9` | Backgrounds secundários |

---

## 📊 Roadmap

- [x] ✅ Design System v3.6: KPIs avançados, fábrica de gráficos, CSS global e layout de página
- [x] ✅ Camada de desempenho: cache condicional em disco, downloads paralelos e Pandas vetorial
- [x] ✅ Dashboard Operacional
- [x] ✅ Gestão de Técnicos completa
- [x] ✅ Sistema de Auditoria
- [x] ✅ Gerador de Assinatura
- [x] ✅ Integração Google Sheets
- [x] ✅ Visão Operacional unificada (O.S. × Contratos × Consultivos)
- [ ] 🚧 Notificações via e-mail
- [ ] 🚧 API REST para integrações
- [ ] 🚧 Aplicativo mobile
- [ ] 🚧 Autenticação 2FA
- [ ] 🚧 Backup automático diário
- [ ] 🚧 Integração com WhatsApp Business

---

## 🤝 Contribuindo

Contribuições são bem-vindas! Siga estes passos:

1. Fork o projeto
2. Crie uma branch: `git checkout -b feature/MinhaFeature`
3. Commit suas mudanças: `git commit -m 'feat: adiciona MinhaFeature'`
4. Push para a branch: `git push origin feature/MinhaFeature`
5. Abra um Pull Request

### 📋 Padrão de Commits

Utilizamos [Conventional Commits](https://www.conventionalcommits.org/):

- `feat:` Nova funcionalidade
- `fix:` Correção de bug
- `docs:` Documentação
- `style:` Formatação
- `refactor:` Refatoração
- `test:` Testes
- `chore:` Manutenção

---

## 🐛 Reportar Bugs

Encontrou um bug? Abra uma [issue](https://github.com/denisvick-dev/painel-totale/issues) com:

- Descrição clara do problema
- Passos para reproduzir
- Comportamento esperado vs atual
- Screenshots (se aplicável)
- Ambiente (SO, versão Python, etc.)

---

## 👨‍💻 Sobre o Autor

<div align="center">

<table>
<tr>
<td align="center" width="150">
<img src="https://github.com/denisvick-dev.png" width="120" style="border-radius:50%"/>
</td>
<td align="left">

### **Denis Vick**
**Analista de COP** · *Totale Tecnologia*

Apaixonado por transformar dados em decisões estratégicas e por criar soluções que facilitam o dia a dia das operações.

</td>
</tr>
</table>

<br>

### 📬 Vamos Conectar!

<a href="https://www.linkedin.com/in/dvick13/">
  <img src="https://img.shields.io/badge/LinkedIn-Denis_Vick-0077B5?style=for-the-badge&logo=linkedin&logoColor=white" />
</a>
<a href="https://github.com/denisvick-dev">
  <img src="https://img.shields.io/badge/GitHub-denisvick--dev-181717?style=for-the-badge&logo=github&logoColor=white" />
</a>
<a href="https://instagram.com/denisvick">
  <img src="https://img.shields.io/badge/Instagram-@denisvick-E4405F?style=for-the-badge&logo=instagram&logoColor=white" />
</a>
<br>
<a href="https://wa.me/5511993045101">
  <img src="https://img.shields.io/badge/WhatsApp-(11)_99304--5101-25D366?style=for-the-badge&logo=whatsapp&logoColor=white" />
</a>
<a href="mailto:denis.vick@totaletecnologia.com.br">
  <img src="https://img.shields.io/badge/Email-denis.vick@totaletecnologia.com.br-D14836?style=for-the-badge&logo=gmail&logoColor=white" />
</a>

</div>

<br>

📱 **WhatsApp Corporativo:** [(11) 99304-5101](https://wa.me/5511993045101)  
📧 **E-mail:** denis.vick@totaletecnologia.com.br  
💼 **LinkedIn:** [/in/dvick13](https://www.linkedin.com/in/dvick13/)  
📸 **Instagram:** [@denisvick](https://instagram.com/denisvick)  
💻 **GitHub:** [@denisvick-dev](https://github.com/denisvick-dev)

</div>

---

## 🙏 Agradecimentos

- [Streamlit](https://streamlit.io/) pela framework incrível
- [Plotly](https://plotly.com/) pelas visualizações interativas
- [Google Cloud](https://cloud.google.com/) pela infraestrutura
- Em especial a **Vania S. Souza** pelo incentivo e confiança em meu trabalho

---

<div align="center">

**Feito com ❤️ por Denis Vick | Analista de COP | Totale Tecnologia**

⭐ Se este projeto foi útil, deixe uma estrela!

![Totale Tecnologia](https://img.shields.io/badge/TOTALE-TECNOLOGIA-F37C04?style=for-the-badge&labelColor=012869)

*Conexão em Movimento*

</div>