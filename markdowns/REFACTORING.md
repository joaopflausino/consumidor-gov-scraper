# Plano de Refatoração — consumidorgov scraper

## Estrutura de diretórios proposta

```
consumidorgov/
├── src/
│   ├── __init__.py       # re-exporta os símbolos públicos do pacote
│   ├── browser.py        # ciclo de vida do Selenium e interação com a página
│   ├── parser.py         # parsing HTML com BeautifulSoup e construção do DataFrame
│   ├── storage.py        # I/O de arquivos: checkpoints, HTML, CSV
│   └── cli.py            # argparse e função main()
├── data/
│   ├── HTML/             # HTMLs brutos coletados (resultados e checkpoints)
│   └── CSV/              # DataFrames exportados em CSV
├── requirements.txt
├── .gitignore
├── README.md
└── scraper.py            # shim de compatibilidade: chama consumidorgov.cli.main()
```

O `scraper.py` raiz vira um shim de uma linha para preservar o comando `python scraper.py` existente.

---

## Módulos e responsabilidades

### `consumidorgov/browser.py`

Tudo que toca um `WebDriver` do Selenium.

| O que vai para cá | Origem |
|---|---|
| `collect_page_source()` (renomeado de `get_page_html`) | `scraper.py` |
| `_build_driver()` — fábrica das ChromeOptions | inline em `get_page_html` |
| `_apply_filters(driver, ...)` — preenche datas, problema, área, assunto | inline em `get_page_html` |
| `_load_all_results(driver, ...)` — loop de paginação | inline em `get_page_html` |
| `managed_driver(options)` — context manager que garante `driver.quit()` | novo |

### `consumidorgov/parser.py`

Tudo que toca `BeautifulSoup` e retorna dados estruturados.

| O que vai para cá | Origem |
|---|---|
| `parse_complaints(html_content)` | `scraper.py` |
| `scrape_from_file(file_path)` | `scraper.py` |

### `consumidorgov/storage.py`

Toda geração de nomes de arquivo e gravação em disco.

| O que vai para cá | Origem |
|---|---|
| `save_checkpoint(html, count)` | inline no loop de paginação |
| `save_crash_recovery(driver, last_good_html)` | inline no handler de exceção |
| `save_html(html, prefix)` | inline em `main()` |
| `save_csv(df, path)` | inline em `main()` |
| `ensure_data_dirs()` | novo — cria `data/HTML/` e `data/CSV/` se não existirem |

Toda lógica de timestamp para nomes de arquivo fica centralizada aqui.

`ensure_data_dirs()` é chamada uma única vez no início de `main()` antes de qualquer operação de I/O:

```python
# storage.py
from pathlib import Path

DATA_DIR = Path("data")
HTML_DIR = DATA_DIR / "HTML"
CSV_DIR  = DATA_DIR / "CSV"

def ensure_data_dirs() -> None:
    HTML_DIR.mkdir(parents=True, exist_ok=True)
    CSV_DIR.mkdir(parents=True, exist_ok=True)
```

Todas as funções de salvamento passam a usar esses caminhos como prefixo:
- `save_html` → `HTML_DIR / filename`
- `save_checkpoint` → `HTML_DIR / filename`
- `save_crash_recovery` → `HTML_DIR / filename`
- `save_csv` → `CSV_DIR / filename`

### `consumidorgov/cli.py`

Ponto de entrada da aplicação.

| O que vai para cá | Origem |
|---|---|
| `main()` — orquestra os outros três módulos | `scraper.py` |
| `print_stats(df)` — apresentação no terminal | `scraper.py` |

---

## Eliminação dos blocos try/except

O arquivo atual tem quatro blocos de tratamento de exceção. Todos serão removidos.

### Bloco 1 — `try/finally` externo em `get_page_html`

**Objetivo atual:** garantir que `driver.quit()` seja chamado mesmo em caso de erro.

**Substituição:** context manager `managed_driver(options)`.

```python
# browser.py
from contextlib import contextmanager

@contextmanager
def managed_driver(options):
    driver = webdriver.Chrome(options=options)
    try:
        yield driver
    finally:
        driver.quit()

# uso em collect_page_source:
with managed_driver(_build_driver()) as driver:
    ...
```

O `try/finally` vira estrutural — não precisa aparecer na lógica de negócio.

---

### Bloco 2 — `except TimeoutException: break` no loop de paginação

**Objetivo atual:** parar a paginação quando o botão "mais resultados" some ou o servidor não responde.

**Substituição:** função `_button_present(driver)` que usa `find_elements` (retorna lista vazia em vez de lançar exceção) + condição de poll que retorna booleano.

```python
def _button_present(driver) -> bool:
    return bool(driver.find_elements(By.ID, "btn-mais-resultados"))

def _wait_for_count_increase(driver, current_count, timeout=60) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        new_count = len(driver.find_elements(By.CSS_SELECTOR, "div.cartao-relato.conteudoEstatico"))
        if new_count > current_count:
            return True
        time.sleep(0.5)
    return False

# no loop:
for i in range(num_clicks):
    if not _button_present(driver):
        break
    ...
    if not _wait_for_count_increase(driver, current_count):
        logging.warning("Servidor não respondeu em 60s, parando.")
        break
```

Zero exceções capturadas — a condição de parada vira um `if/break` explícito.

---

### Bloco 3 — `except Exception as e` (crash handler) no loop de paginação

**Objetivo atual:** salvar um arquivo de recuperação antes de re-lançar a exceção.

**Substituição:** context manager `crash_recovery_context(driver, checkpoint_ref)` que age no `__exit__`.

```python
# storage.py
from contextlib import contextmanager

@contextmanager
def crash_recovery_context(driver, checkpoint_ref):
    """Salva HTML de recuperação se uma exceção propagar."""
    try:
        yield
    except Exception:
        html = checkpoint_ref[0]  # último bom, ou None
        if html:
            save_crash_recovery(html)
        raise  # re-lança sem engolir

# uso em _load_all_results:
checkpoint_ref = [None]

with crash_recovery_context(driver, checkpoint_ref):
    for i in range(num_clicks):
        ...
        if save_interval and (i + 1) % save_interval == 0:
            checkpoint_ref[0] = driver.page_source
            save_checkpoint(checkpoint_ref[0], current_count)
```

O loop fica completamente limpo de qualquer `except`.

---

### Bloco 4 — `try/except Exception: pass` ao ler `driver.page_source`

**Objetivo atual:** ignorar silenciosamente falha ao ler o HTML de um driver quebrado.

**Substituição:** verificar se o driver ainda está conectado antes de acessar `page_source`.

```python
def _safe_page_source(driver) -> str | None:
    if driver.service.is_connectable():
        return driver.page_source
    return None
```

Sem `except` — a condição é verificada explicitamente.

---

## Tabela resumo — eliminação de try/except

| # | Bloco atual | Mecanismo de substituição |
|---|---|---|
| 1 | `try/finally` para `driver.quit()` | Context manager `managed_driver()` |
| 2 | `except TimeoutException: break` | `_button_present()` + `_wait_for_count_increase()` retornando bool |
| 3 | `except Exception as e` (crash + re-raise) | Context manager `crash_recovery_context()` no `__exit__` |
| 4 | `except Exception: pass` em `driver.page_source` | Guard `driver.service.is_connectable()` |

---

## Outras melhorias para o GitHub

### Substituir `print` por `logging`

Todas as chamadas `print(...)` viram chamadas de log com nível adequado:

| Mensagem atual | Nível de log |
|---|---|
| Progresso normal ("Abrindo URL", "Aplicando filtros...") | `logging.info` |
| Timeout na paginação | `logging.warning` |
| Crash / falha ao salvar | `logging.error` |

O `main()` em `cli.py` configura `logging.basicConfig` e expõe um flag `--verbose` para nível DEBUG.

### Type hints

Todas as funções públicas recebem assinaturas tipadas:

```python
def parse_complaints(html_content: str) -> pd.DataFrame: ...
def collect_page_source(start_date: str | None = None, ...) -> str: ...
def save_csv(df: pd.DataFrame, path: str) -> None: ...
```

### `requirements.txt`

```
selenium>=4.18,<5
beautifulsoup4>=4.12,<5
lxml>=5.1,<6
pandas>=2.2,<3
```

### `.gitignore`

Entradas críticas a adicionar:

```
# Arquivos gerados pelo scraper (podem conter PII)
data/HTML/
data/CSV/

# Python
__pycache__/
*.pyc
.venv/
dist/
*.egg-info/

# IDEs
.idea/
.vscode/
```

As pastas `data/HTML/` e `data/CSV/` são ignoradas inteiramente pelo git. Para que o git rastreie a estrutura de pastas sem commitar os arquivos gerados, cada pasta recebe um `.gitkeep` vazio:

```
data/HTML/.gitkeep
data/CSV/.gitkeep
```

### `README.md`

Seções mínimas:

- Descrição do projeto e URL da fonte
- Pré-requisitos (Python 3.11+, Chrome, ChromeDriver)
- Instalação (`python -m venv .venv && pip install -r requirements.txt`)
- Exemplos de uso (scraping ao vivo e a partir de arquivo HTML local)
- Tabela de todos os flags do CLI
- Notas sobre checkpoints e recuperação de crash

---

## Ordem de execução da refatoração

1. Criar esqueleto do pacote (`src/__init__.py` e quatro módulos vazios)
2. Criar pastas `data/HTML/` e `data/CSV/` com `.gitkeep`; implementar `ensure_data_dirs()` em `storage.py`
3. Mover `parse_complaints` e `scrape_from_file` para `parser.py` — sem dependência de Selenium, mais fácil de validar
4. Mover toda lógica de I/O para `storage.py`, apontando saídas para `data/HTML/` e `data/CSV/`
5. Implementar `managed_driver` em `browser.py` e migrar `get_page_html` → elimina Bloco 1
6. Extrair `_apply_filters` e `_load_all_results`; substituir blocos de exceção 2, 3 e 4
7. Migrar `main()` e `print_stats` para `cli.py`; chamar `ensure_data_dirs()` no início; substituir prints por logging
8. Escrever o shim `scraper.py`
9. Adicionar `requirements.txt`, `.gitignore` (com `data/HTML/` e `data/CSV/`), `README.md`
10. Adicionar type hints
