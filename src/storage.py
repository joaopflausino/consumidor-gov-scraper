import logging
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

DATA_DIR = Path("data")
HTML_DIR = DATA_DIR / "HTML"
CSV_DIR = DATA_DIR / "CSV"


def ensure_data_dirs() -> None:
    HTML_DIR.mkdir(parents=True, exist_ok=True)
    CSV_DIR.mkdir(parents=True, exist_ok=True)


def save_html(html: str, prefix: str = "resultado") -> Path:
    filename = HTML_DIR / f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
    filename.write_text(html, encoding="utf-8")
    return filename


def save_checkpoint(html: str, count: int) -> Path:
    filename = HTML_DIR / f"checkpoint_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{count}.html"
    filename.write_text(html, encoding="utf-8")
    return filename


def save_crash_recovery(html: str) -> Path:
    filename = HTML_DIR / f"crash_recovery_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
    filename.write_text(html, encoding="utf-8")
    return filename


def save_csv(df: pd.DataFrame, path: str | None = None) -> Path:
    filename = Path(path) if path else CSV_DIR / f"reclamacoes_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    df.to_csv(filename, index=False, encoding="utf-8-sig")
    return filename


@contextmanager
def crash_recovery_context(checkpoint_ref: list[str | None]):
    """Salva HTML de recuperação se uma exceção inesperada propagar pelo loop de paginação."""
    try:
        yield
    except Exception:
        html = checkpoint_ref[0]
        if html:
            path = save_crash_recovery(html)
            logger.error(f"Dados de recuperação salvos em: {path}")
        else:
            logger.error("Não foi possível salvar os dados após o crash (nenhum checkpoint disponível).")
        raise
