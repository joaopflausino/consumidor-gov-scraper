# consumidor-gov-scraper

Ferramenta de linha de comando para extrair reclamações do portal [consumidor.gov.br](https://www.consumidor.gov.br), exportando os dados para CSV.

## Funcionalidades

- Scraping via Selenium com paginação automatizada (cliques em "mais resultados")
- Filtros por período, problema, área e assunto
- Parsing de arquivos HTML já coletados, sem necessidade de novo scraping
- Salvamento de checkpoints periódicos durante a coleta
- Recuperação automática de dados em caso de falha
- Interface interativa no terminal com resumo dos dados coletados ao final

## Dados coletados

Por reclamação, são extraídos os seguintes campos:

| Campo | Descrição |
|---|---|
| `empresa` | Nome da empresa |
| `empresa_url` | URL do perfil da empresa no portal |
| `status` | Status da reclamação (ex.: Respondida, Não respondida) |
| `status_class` | Classe CSS do status |
| `data_reclamacao` | Data em que a reclamação foi registrada |
| `localizacao` | Cidade/estado do reclamante |
| `texto_reclamacao` | Texto completo da reclamação |
| `data_resposta` | Data da resposta da empresa |
| `texto_resposta` | Texto completo da resposta |
| `nota` | Nota de avaliação do consumidor (1 a 5) |
| `comentario_avaliacao` | Comentário da avaliação do consumidor |
| `numero_sequencial` | Número de identificação da reclamação |

## Requisitos

- Python 3.11+
- Google Chrome instalado
- ChromeDriver compatível com a versão do Chrome instalada

## Instalação

```bash
git clone https://github.com/seu-usuario/consumidor-gov-scraper.git
cd consumidor-gov-scraper
pip install -r requirements.txt
```

## Uso

```bash
python scraper.py
```

A CLI guia o processo de forma interativa. Na sequência, serão solicitados:

1. **Fonte dos dados**: scraping via Selenium ou arquivo HTML local já coletado
2. **Filtros** (opcionais): data de início, data de término, problema, área, assunto
3. **Opcoes avancadas**: número de cliques em "mais resultados" e intervalo de checkpoint
4. **Saída**: nome do arquivo CSV (ou geração automática com timestamp)

Ao final, um resumo com total de reclamações, nota média, distribuição por status e top 10 empresas é exibido no terminal.

## Estrutura do projeto

```
consumidor-gov-scraper/
├── scraper.py          # Ponto de entrada
├── requirements.txt
├── src/
│   ├── cli.py          # Interface interativa (questionary + rich)
│   ├── browser.py      # Automacao Selenium
│   ├── parser.py       # Parsing HTML com BeautifulSoup
│   └── storage.py      # Leitura e escrita de arquivos
└── data/
    ├── HTML/           # HTMLs salvos (resultados e checkpoints)
    └── CSV/            # CSVs exportados
```

## Checkpoints e recuperacao de falhas

Durante o scraping, o HTML da pagina pode ser salvo periodicamente em `data/HTML/` com o prefixo `checkpoint_`. O intervalo e configurado na CLI (padrao: a cada 100 cliques).

Se ocorrer uma excecao inesperada durante a coleta, o ultimo checkpoint disponivel e salvo automaticamente com o prefixo `crash_recovery_`, permitindo retomar o processamento via a opcao de arquivo HTML local.

## Dependencias

| Pacote | Uso |
|---|---|
| `selenium` | Automacao do navegador |
| `beautifulsoup4` + `lxml` | Parsing do HTML |
| `pandas` | Estruturacao e exportacao dos dados |
| `questionary` | Prompts interativos na CLI |
| `rich` | Formatacao de tabelas e paineis no terminal |
