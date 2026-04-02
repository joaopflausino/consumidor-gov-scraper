import logging
import time
from contextlib import contextmanager

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.select import Select
from selenium.webdriver.support.ui import WebDriverWait

from .storage import crash_recovery_context, save_checkpoint

logger = logging.getLogger(__name__)

URL = "https://www.consumidor.gov.br/pages/indicador/relatos/abrir"
CARD_SELECTOR = "div.cartao-relato.conteudoEstatico"


def _build_driver() -> webdriver.Chrome:
    options = webdriver.ChromeOptions()
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-extensions")
    options.add_argument("--disable-infobars")
    options.add_argument("--js-flags=--max-old-space-size=4096")
    return webdriver.Chrome(options=options)


@contextmanager
def managed_driver():
    driver = _build_driver()
    try:
        yield driver
    finally:
        driver.quit()


def _apply_filters(
    driver,
    start_date: str | None,
    end_date: str | None,
    select_problem: str | None,
    select_area: str | None,
    select_subject: str | None,
) -> None:
    logger.info("Clicando no botão de busca...")
    search_button = WebDriverWait(driver, 10).until(
        EC.element_to_be_clickable(
            (By.CSS_SELECTOR, "button[data-toggle='dropdown'].dropdown-toggle")
        )
    )
    search_button.click()
    time.sleep(1)

    logger.info("Selecionando 'Operadoras de Telecomunicações'...")
    Select(
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.ID, "segmentoMercado"))
        )
    ).select_by_value("1")
    time.sleep(2)

    if start_date and end_date:
        logger.info(f"Preenchendo data início: {start_date}")
        date_inicio = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.ID, "dataInicio"))
        )
        date_inicio.clear()
        date_inicio.send_keys(start_date)
        time.sleep(1)

        logger.info(f"Preenchendo data término: {end_date}")
        date_termino = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.ID, "dataTermino"))
        )
        date_termino.clear()
        date_termino.send_keys(end_date)
        time.sleep(2)

    if select_problem:
        logger.info(f"Selecionando problema: {select_problem}")
        Select(
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "problema"))
            )
        ).select_by_visible_text(select_problem)
        time.sleep(2)

    if select_area:
        logger.info(f"Selecionando área: {select_area}")
        Select(
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "area"))
            )
        ).select_by_value(select_area)
        time.sleep(2)

    if select_subject:
        logger.info(f"Selecionando assunto: {select_subject}")
        Select(
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "assunto"))
            )
        ).select_by_value(select_subject)
        time.sleep(2)


def _card_count(driver) -> int:
    return len(driver.find_elements(By.CSS_SELECTOR, CARD_SELECTOR))


def _button_present(driver) -> bool:
    return bool(driver.find_elements(By.ID, "btn-mais-resultados"))


def _wait_for_count_increase(driver, current_count: int, timeout: int = 60) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if _card_count(driver) > current_count:
            return True
        time.sleep(0.5)
    return False


def _load_all_results(driver, num_clicks: int, save_interval: int) -> None:
    checkpoint_ref: list[str | None] = [None]

    with crash_recovery_context(checkpoint_ref):
        for i in range(num_clicks):
            if not _button_present(driver):
                logger.info("Todos os resultados foram carregados.")
                break

            current_count = _card_count(driver)
            logger.info(
                f"Carregando mais resultados ({i + 1}/{num_clicks})... "
                f"[{current_count} relatos até agora]"
            )

            driver.find_element(By.ID, "btn-mais-resultados").click()

            if not _wait_for_count_increase(driver, current_count):
                logger.warning("Servidor não respondeu em 60s, parando.")
                break

            if save_interval and (i + 1) % save_interval == 0:
                checkpoint_ref[0] = driver.page_source
                path = save_checkpoint(checkpoint_ref[0], _card_count(driver))
                logger.info(f"Checkpoint salvo: {path}")


def collect_page_source(
    start_date: str | None = None,
    end_date: str | None = None,
    select_problem: str | None = None,
    select_area: str | None = None,
    select_subject: str | None = None,
    num_clicks: int = 10000,
    save_interval: int = 500,
) -> str:
    with managed_driver() as driver:
        logger.info(f"Abrindo {URL}")
        driver.get(URL)
        time.sleep(5)

        _apply_filters(driver, start_date, end_date, select_problem, select_area, select_subject)

        logger.info("Aplicando filtros...")
        driver.find_element(By.ID, "btn-pesquisar").click()

        logger.info("Aguardando resposta do servidor...")
        WebDriverWait(driver, 60).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, CARD_SELECTOR))
        )
        logger.info("Resposta recebida.")

        _load_all_results(driver, num_clicks, save_interval)

        return driver.page_source
