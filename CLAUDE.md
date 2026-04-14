# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Run the scraper
python scraper.py

# Install dependencies
pip install -r requirements.txt
```

There is no test suite or linter configured in this project.

## Architecture

`scraper.py` is a one-line entry point that calls `src.cli.main()`. All logic lives in the `src/` package, split across four modules with strict separation of concerns:

- **`src/browser.py`** — Everything that touches a Selenium `WebDriver`. Opens the browser, applies filters on the page (dates, problem, area, subject), and drives the "load more results" pagination loop. Uses a `managed_driver()` context manager to guarantee `driver.quit()`. A `crash_recovery_context()` wraps the pagination loop so the last good HTML checkpoint is written to disk if an unhandled exception propagates.

- **`src/parser.py`** — Everything that touches `BeautifulSoup`. Takes raw HTML (string or file path) and returns a `pd.DataFrame`. Has no Selenium dependency and can be used standalone to re-parse previously saved HTML files.

- **`src/storage.py`** — All file I/O. Owns the `data/HTML/` and `data/CSV/` path constants. Provides `save_html`, `save_checkpoint`, `save_crash_recovery`, and `save_csv`. All timestamp-based filename generation is centralised here. `ensure_data_dirs()` must be called once at startup before any I/O.

- **`src/cli.py`** — Interactive terminal UI built with `questionary` (prompts) and `rich` (tables/panels). Orchestrates the other three modules: collects parameters from the user, calls `browser.collect_page_source()` or `parser.scrape_from_file()`, then calls `storage.save_csv()`. Prints a stats summary (total complaints, average rating, status distribution, top 10 companies) at the end.

## Data flow

```
scraper.py
  └─> cli.main()
        ├─ browser.collect_page_source()   # Selenium → raw HTML string
        │    └─ storage.save_checkpoint()  # periodic HTML snapshots
        ├─ parser.parse_complaints()       # HTML → pd.DataFrame
        └─ storage.save_csv()             # DataFrame → data/CSV/*.csv
```

When the user chooses "local HTML file" instead of live scraping, `cli.main()` calls `parser.scrape_from_file()` directly, skipping `browser` entirely.

## Key implementation details

- The scraper currently hardcodes the market segment to "Operadoras de Telecomunicações" (`segmentoMercado` value `"1"`) inside `browser._apply_filters()`.
- Checkpoint files are saved as `data/HTML/checkpoint_<timestamp>_<card_count>.html`. On crash, the last checkpoint is re-saved as `crash_recovery_<timestamp>.html`. Both can be fed back into the tool via the "local HTML file" option.
- The pagination loop in `browser._load_all_results()` uses `find_elements` (no exceptions) and a polling helper `_wait_for_count_increase()` instead of `WebDriverWait` with `TimeoutException`, so the loop body contains no `try/except`.
