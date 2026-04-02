import argparse
import re
import time
from datetime import datetime

import pandas as pd
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.select import Select
from selenium.webdriver.support.ui import WebDriverWait

URL = "https://www.consumidor.gov.br/pages/indicador/relatos/abrir"


def get_page_html(
    start_date=None,
    end_date=None,
    select_problem=None,
    select_area=None,
    select_subject=None,
    num_clicks=10000,
    save_interval=500,
):
    options = webdriver.ChromeOptions()
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-extensions")
    options.add_argument("--disable-infobars")
    options.add_argument("--js-flags=--max-old-space-size=4096")
    driver = webdriver.Chrome(options=options)

    last_good_html = None

    try:
        print(f"Abrindo {URL}")
        driver.get(URL)
        time.sleep(5)

        print("Clicando no botão de busca...")
        search_button = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "button[data-toggle='dropdown'].dropdown-toggle")
            )
        )
        search_button.click()
        time.sleep(1)

        print("Selecionando 'Operadoras de Telecomunicações'...")
        select_element = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.ID, "segmentoMercado"))
        )
        Select(select_element).select_by_value("1")
        time.sleep(2)

        if start_date and end_date:
            print(f"Preenchendo data início: {start_date}")
            date_inicio = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "dataInicio"))
            )
            date_inicio.clear()
            date_inicio.send_keys(start_date)
            time.sleep(1)

            print(f"Preenchendo data término: {end_date}")
            date_termino = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "dataTermino"))
            )
            date_termino.clear()
            date_termino.send_keys(end_date)
            time.sleep(2)

        if select_problem:
            print(f"Selecionando problema: {select_problem}")
            problem_element = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "problema"))
            )
            Select(problem_element).select_by_visible_text(select_problem)
            time.sleep(2)

        if select_area:
            print(f"Selecionando área: {select_area}")
            area_element = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "area"))
            )
            Select(area_element).select_by_value(select_area)
            time.sleep(2)

        if select_subject:
            print(f"Selecionando assunto: {select_subject}")
            subject_element = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "assunto"))
            )
            Select(subject_element).select_by_value(select_subject)
            time.sleep(2)

        print("Aplicando filtros...")
        driver.find_element(By.ID, "btn-pesquisar").click()
        print("Aguardando resposta do servidor...")
        WebDriverWait(driver, 60).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "div.cartao-relato.conteudoEstatico")
            )
        )
        print("Resposta recebida.")

        for i in range(num_clicks):
            try:
                button = WebDriverWait(driver, 10).until(
                    EC.element_to_be_clickable((By.ID, "btn-mais-resultados"))
                )
                current_count = len(
                    driver.find_elements(
                        By.CSS_SELECTOR, "div.cartao-relato.conteudoEstatico"
                    )
                )
                print(
                    f"Carregando mais resultados ({i + 1}/{num_clicks})... "
                    f"[{current_count} relatos até agora]"
                )
                button.click()
                WebDriverWait(driver, 60).until(
                    lambda d: len(
                        d.find_elements(
                            By.CSS_SELECTOR, "div.cartao-relato.conteudoEstatico"
                        )
                    )
                    > current_count
                )

                # Save intermediate results periodically
                if save_interval and (i + 1) % save_interval == 0:
                    last_good_html = driver.page_source
                    checkpoint_file = f"checkpoint_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{current_count}.html"
                    with open(checkpoint_file, "w", encoding="utf-8") as f:
                        f.write(last_good_html)
                    print(f"Checkpoint salvo: {checkpoint_file}")

            except TimeoutException:
                print(
                    f"Timeout no clique {i + 1} "
                    f"(servidor não respondeu em 60s), parando."
                )
                break
            except Exception as e:
                print(f"Erro inesperado: {e}")
                print("Salvando dados coletados até agora...")
                crash_file = f"crash_recovery_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
                # Try live page source first; fall back to last known good copy
                html_to_save = None
                try:
                    html_to_save = driver.page_source
                except Exception:
                    pass
                if not html_to_save:
                    html_to_save = last_good_html
                if html_to_save:
                    with open(crash_file, "w", encoding="utf-8") as f:
                        f.write(html_to_save)
                    print(f"Dados salvos em: {crash_file}")
                else:
                    print("Não foi possível salvar os dados após o crash (nenhum checkpoint disponível).")
                raise

        return driver.page_source

    finally:
        driver.quit()


def parse_complaints(html_content):
    soup = BeautifulSoup(html_content, "lxml")
    complaint_divs = soup.find_all("div", class_="conteudoEstatico")
    complaints = []

    for div in complaint_divs:
        complaint = {}

        # Empresa
        company_elem = div.find("h3", class_="relatos-nome-empresa")
        if company_elem:
            link = company_elem.find("a")
            complaint["empresa"] = link.text.strip() if link else ""
            complaint["empresa_url"] = link.get("href", "") if link else ""

        # Status
        status_elem = div.find("h4", class_="relatos-status")
        complaint["status"] = status_elem.text.strip() if status_elem else ""
        complaint["status_class"] = (
            status_elem.get("class", [])[-1] if status_elem else ""
        )

        # Relato (data, localização, texto)
        relato_section = div.find("strong", string="Relato")
        if relato_section:
            date_elem = relato_section.find_next("span", class_="relatos-data")
            if date_elem:
                date_text = date_elem.get_text(strip=True)
                match = re.search(r"(\d{2}/\d{2}/\d{4}),\s*(.+)", date_text)
                if match:
                    complaint["data_reclamacao"] = match.group(1)
                    complaint["localizacao"] = match.group(2)

            complaint_text = relato_section.find_next("p")
            complaint["texto_reclamacao"] = (
                complaint_text.text.strip() if complaint_text else ""
            )

        # Resposta
        resposta_section = div.find("strong", string="Resposta")
        if resposta_section:
            resp_date = resposta_section.find_next("span", class_="relatos-data")
            complaint["data_resposta"] = resp_date.text.strip() if resp_date else ""

            response_text = resposta_section.find_next("p")
            complaint["texto_resposta"] = (
                response_text.text.strip() if response_text else ""
            )

        # Avaliação
        avaliacao_section = div.find("strong", string="Avaliação")
        if avaliacao_section:
            rating_p = avaliacao_section.find_next("p")
            if rating_p:
                nota_match = re.search(r"Nota (\d)", rating_p.text.strip())
                complaint["nota"] = int(nota_match.group(1)) if nota_match else None

            eval_comment = rating_p.find_next("p") if rating_p else None
            complaint["comentario_avaliacao"] = (
                eval_comment.text.strip() if eval_comment else ""
            )

        # Número sequencial
        counter = div.find("h5", class_="relatos-contador")
        complaint["numero_sequencial"] = counter.text.strip() if counter else ""

        complaints.append(complaint)

    return pd.DataFrame(complaints)


def scrape_from_file(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        return parse_complaints(f.read())


def print_stats(df):
    print(f"\nTotal de reclamações: {len(df)}")
    print(f"Nota média: {df['nota'].mean():.2f}")
    print(f"\nDistribuição de status:")
    print(df["status"].value_counts().to_string())
    print(f"\nTop 10 empresas por reclamações:")
    print(df["empresa"].value_counts().head(10).to_string())


def main():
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

    args = parser.parse_args()

    if args.arquivo:
        print(f"Lendo HTML de: {args.arquivo}")
        df = scrape_from_file(args.arquivo)
    else:
        print("Iniciando scraping via Selenium...")
        html = get_page_html(
            start_date=args.data_inicio,
            end_date=args.data_fim,
            select_problem=args.problema,
            select_area=args.area,
            select_subject=args.assunto,
            num_clicks=args.cliques,
            save_interval=args.checkpoint,
        )

        html_file = f"resultado__{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        with open(html_file, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"HTML salvo em: {html_file}")

        df = parse_complaints(html)

    print_stats(df)

    output_file = args.saida or f"reclamacoes_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    df.to_csv(output_file, index=False, encoding="utf-8-sig")
    print(f"\nDados salvos em: {output_file}")


if __name__ == "__main__":
    main()
