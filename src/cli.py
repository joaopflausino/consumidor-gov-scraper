import argparse
import logging

import pandas as pd

from .browser import collect_page_source
from .parser import parse_complaints, scrape_from_file
from .storage import ensure_data_dirs, save_csv, save_html

logger = logging.getLogger(__name__)


def print_stats(df: pd.DataFrame) -> None:
    print(f"\nTotal de reclamações: {len(df)}")
    print(f"Nota média: {df['nota'].mean():.2f}")
    print("\nDistribuição de status:")
    print(df["status"].value_counts().to_string())
    print("\nTop 10 empresas por reclamações:")
    print(df["empresa"].value_counts().head(10).to_string())


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scraper de reclamações do consumidor.gov.br"
    )
    parser.add_argument(
        "--arquivo",
        type=str,
        help="Caminho para arquivo HTML local (pula o Selenium)",
    )
    parser.add_argument(
        "--data-inicio",
        type=str,
        help="Data de início no formato DD/MM/AAAA",
    )
    parser.add_argument(
        "--data-fim",
        type=str,
        help="Data de término no formato DD/MM/AAAA",
    )
    parser.add_argument(
        "--problema",
        type=str,
        help="Texto visível do problema a selecionar",
    )
    parser.add_argument(
        "--area",
        type=str,
        help="Valor da área a selecionar",
    )
    parser.add_argument(
        "--assunto",
        type=str,
        help="Valor do assunto a selecionar",
    )
    parser.add_argument(
        "--cliques",
        type=int,
        default=3,
        help="Número de vezes para clicar em 'mais resultados' (padrão: 3)",
    )
    parser.add_argument(
        "--saida",
        type=str,
        help="Nome do arquivo CSV de saída (padrão: auto-gerado com timestamp)",
    )
    parser.add_argument(
        "--checkpoint",
        type=int,
        default=100,
        help="Salvar checkpoint a cada N cliques (padrão: 100, 0 para desabilitar)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Exibir logs detalhados (nível DEBUG)",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    ensure_data_dirs()

    if args.arquivo:
        logger.info(f"Lendo HTML de: {args.arquivo}")
        df = scrape_from_file(args.arquivo)
    else:
        logger.info("Iniciando scraping via Selenium...")
        html = collect_page_source(
            start_date=args.data_inicio,
            end_date=args.data_fim,
            select_problem=args.problema,
            select_area=args.area,
            select_subject=args.assunto,
            num_clicks=args.cliques,
            save_interval=args.checkpoint,
        )
        html_path = save_html(html)
        logger.info(f"HTML salvo em: {html_path}")
        df = parse_complaints(html)

    print_stats(df)

    csv_path = save_csv(df, args.saida)
    logger.info(f"Dados salvos em: {csv_path}")
