import logging
import sys

import pandas as pd
import questionary
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from .browser import collect_page_source
from .parser import parse_complaints, scrape_from_file
from .storage import ensure_data_dirs, save_csv, save_html

console = Console()
logger = logging.getLogger(__name__)


def _banner() -> None:
    console.print(
        Panel.fit(
            "[bold cyan]consumidor.gov.br[/bold cyan] [white]— Scraper de Reclamações[/white]",
            border_style="cyan",
            padding=(0, 2),
        )
    )
    console.print()


def _ask_source() -> dict:
    """Pergunta a fonte dos dados: arquivo local ou scraping."""
    source = questionary.select(
        "Fonte dos dados:",
        choices=[
            questionary.Choice("Scraping (Selenium)", value="scraping"),
            questionary.Choice("Arquivo HTML local", value="arquivo"),
        ],
    ).ask()

    if source is None:
        sys.exit(0)

    if source == "arquivo":
        path = questionary.path(
            "Caminho do arquivo HTML:",
            validate=lambda p: True if p else "Informe um caminho válido.",
        ).ask()
        if path is None:
            sys.exit(0)
        return {"source": "arquivo", "arquivo": path}

    return {"source": "scraping"}


def _ask_scraping_params() -> dict:
    """Coleta os parâmetros de scraping interativamente."""
    console.print("\n[bold]Filtros[/bold] [dim](deixe em branco para ignorar)[/dim]\n")

    data_inicio = questionary.text(
        "Data de início (DD/MM/AAAA):",
        validate=lambda v: True if not v or len(v) == 10 else "Use o formato DD/MM/AAAA",
    ).ask()
    if data_inicio is None:
        sys.exit(0)

    data_fim = questionary.text(
        "Data de término (DD/MM/AAAA):",
        validate=lambda v: True if not v or len(v) == 10 else "Use o formato DD/MM/AAAA",
    ).ask()
    if data_fim is None:
        sys.exit(0)

    problema = questionary.text("Problema (texto visível):").ask()
    if problema is None:
        sys.exit(0)

    area = questionary.text("Área (valor do select):").ask()
    if area is None:
        sys.exit(0)

    assunto = questionary.text("Assunto (valor do select):").ask()
    if assunto is None:
        sys.exit(0)

    console.print("\n[bold]Opções avançadas[/bold]\n")

    cliques_str = questionary.text(
        "Número de cliques em 'mais resultados':",
        default="3",
        validate=lambda v: True if v.isdigit() and int(v) > 0 else "Informe um número inteiro positivo",
    ).ask()
    if cliques_str is None:
        sys.exit(0)

    checkpoint_str = questionary.text(
        "Salvar checkpoint a cada N cliques (0 = desabilitado):",
        default="100",
        validate=lambda v: True if v.isdigit() else "Informe um número inteiro",
    ).ask()
    if checkpoint_str is None:
        sys.exit(0)

    return {
        "source": "scraping",
        "data_inicio": data_inicio or None,
        "data_fim": data_fim or None,
        "problema": problema or None,
        "area": area or None,
        "assunto": assunto or None,
        "cliques": int(cliques_str),
        "checkpoint": int(checkpoint_str),
    }


def _ask_output_params() -> dict:
    """Pergunta nome do arquivo de saída e modo verbose."""
    console.print()
    saida = questionary.text(
        "Nome do arquivo CSV de saída (vazio = auto-gerado):",
    ).ask()
    if saida is None:
        sys.exit(0)

    verbose = questionary.confirm("Ativar logs detalhados (verbose)?", default=False).ask()
    if verbose is None:
        sys.exit(0)

    return {"saida": saida or None, "verbose": verbose}


def _confirm_params(params: dict) -> bool:
    """Exibe resumo dos parâmetros e pede confirmação."""
    console.print()
    table = Table(title="Resumo da execução", box=box.ROUNDED, border_style="cyan", show_header=False)
    table.add_column("Parâmetro", style="dim")
    table.add_column("Valor", style="bold")

    labels = {
        "source": "Fonte",
        "arquivo": "Arquivo",
        "data_inicio": "Data início",
        "data_fim": "Data fim",
        "problema": "Problema",
        "area": "Área",
        "assunto": "Assunto",
        "cliques": "Cliques",
        "checkpoint": "Checkpoint",
        "saida": "Arquivo de saída",
        "verbose": "Verbose",
    }

    for key, label in labels.items():
        if key in params and params[key] is not None:
            value = str(params[key])
            if key == "source":
                value = "Arquivo local" if params[key] == "arquivo" else "Scraping (Selenium)"
            if key == "saida" and not params[key]:
                value = "[dim]auto-gerado[/dim]"
            table.add_row(label, value)

    console.print(table)
    console.print()

    confirmed = questionary.confirm("Iniciar execução?", default=True).ask()
    return confirmed if confirmed is not None else False


def print_stats(df: pd.DataFrame) -> None:
    console.print()

    summary = Table(title="Resumo dos dados coletados", box=box.ROUNDED, border_style="green")
    summary.add_column("Métrica", style="dim")
    summary.add_column("Valor", style="bold green")
    summary.add_row("Total de reclamações", str(len(df)))
    if "nota" in df.columns:
        summary.add_row("Nota média", f"{df['nota'].mean():.2f}")
    console.print(summary)

    if "status" in df.columns:
        console.print()
        status_table = Table(title="Distribuição de status", box=box.SIMPLE_HEAD, border_style="cyan")
        status_table.add_column("Status")
        status_table.add_column("Qtd", justify="right", style="bold")
        for status, count in df["status"].value_counts().items():
            status_table.add_row(str(status), str(count))
        console.print(status_table)

    if "empresa" in df.columns:
        console.print()
        top_table = Table(title="Top 10 empresas por reclamações", box=box.SIMPLE_HEAD, border_style="cyan")
        top_table.add_column("Empresa")
        top_table.add_column("Qtd", justify="right", style="bold")
        for empresa, count in df["empresa"].value_counts().head(10).items():
            top_table.add_row(str(empresa), str(count))
        console.print(top_table)


def main() -> None:
    _banner()

    source_info = _ask_source()

    if source_info["source"] == "scraping":
        scraping_params = _ask_scraping_params()
        params = {**source_info, **scraping_params}
    else:
        params = source_info

    output_params = _ask_output_params()
    params.update(output_params)

    if not _confirm_params(params):
        console.print("[yellow]Operação cancelada.[/yellow]")
        sys.exit(0)

    logging.basicConfig(
        level=logging.DEBUG if params.get("verbose") else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    ensure_data_dirs()

    console.print()

    with console.status("[bold cyan]Executando...[/bold cyan]"):
        if params["source"] == "arquivo":
            logger.info(f"Lendo HTML de: {params['arquivo']}")
            df = scrape_from_file(params["arquivo"])
        else:
            logger.info("Iniciando scraping via Selenium...")
            html = collect_page_source(
                start_date=params.get("data_inicio"),
                end_date=params.get("data_fim"),
                select_problem=params.get("problema"),
                select_area=params.get("area"),
                select_subject=params.get("assunto"),
                num_clicks=params.get("cliques", 3),
                save_interval=params.get("checkpoint", 100),
            )
            html_path = save_html(html)
            logger.info(f"HTML salvo em: {html_path}")
            df = parse_complaints(html)

    print_stats(df)

    csv_path = save_csv(df, params.get("saida"))
    console.print()
    console.print(Panel(f"[bold green]Dados salvos em:[/bold green] {csv_path}", border_style="green"))
