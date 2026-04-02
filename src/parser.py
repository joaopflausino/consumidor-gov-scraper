import re

import pandas as pd
from bs4 import BeautifulSoup


def parse_complaints(html_content: str) -> pd.DataFrame:
    soup = BeautifulSoup(html_content, "lxml")
    complaint_divs = soup.find_all("div", class_="conteudoEstatico")
    complaints = []

    for div in complaint_divs:
        complaint = {}

        company_elem = div.find("h3", class_="relatos-nome-empresa")
        if company_elem:
            link = company_elem.find("a")
            complaint["empresa"] = link.text.strip() if link else ""
            complaint["empresa_url"] = link.get("href", "") if link else ""

        status_elem = div.find("h4", class_="relatos-status")
        complaint["status"] = status_elem.text.strip() if status_elem else ""
        complaint["status_class"] = (
            status_elem.get("class", [])[-1] if status_elem else ""
        )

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

        resposta_section = div.find("strong", string="Resposta")
        if resposta_section:
            resp_date = resposta_section.find_next("span", class_="relatos-data")
            complaint["data_resposta"] = resp_date.text.strip() if resp_date else ""

            response_text = resposta_section.find_next("p")
            complaint["texto_resposta"] = (
                response_text.text.strip() if response_text else ""
            )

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

        counter = div.find("h5", class_="relatos-contador")
        complaint["numero_sequencial"] = counter.text.strip() if counter else ""

        complaints.append(complaint)

    return pd.DataFrame(complaints)


def scrape_from_file(file_path: str) -> pd.DataFrame:
    with open(file_path, "r", encoding="utf-8") as f:
        return parse_complaints(f.read())
