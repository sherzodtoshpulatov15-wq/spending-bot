# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

A single-file Telegram bot (`spending_bot.py`) that lets users record spending via voice or text messages. Voice is transcribed by OpenAI Whisper; spending details are extracted by Claude; data is persisted locally in a JSON file.

## Required Environment Variables

```
TELEGRAM_BOT_TOKEN
ANTHROPIC_API_KEY
OPENAI_API_KEY        # used only for Whisper STT
```

## Commands

**Install dependencies:**
```bash
pip install -r requirements.txt
```

**Run the bot:**
```bash
python spending_bot.py
```

**Lint (matches CI config):**
```bash
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics
flake8 . --count --exit-zero --max-complexity=10 --max-line-length=127 --statistics
```

**Run tests:**
```bash
pytest
```

**Run a single test:**
```bash
pytest tests/test_foo.py::test_bar -v
```

## Architecture

The entire bot lives in `spending_bot.py` with these logical sections (marked by `# ──` comments):

1. **CONFIG** – reads env vars, sets `DATA_FILE = Path("spendings.json")` and `CURRENCY = "UZS"`.
2. **DATA HELPERS** – `load_data`/`save_data` read/write `spendings.json`. Data is a dict keyed by `"YYYY-MM"`, each value a list of entry dicts. Entry IDs are sequential *per month* (not globally unique).
3. **TRANSCRIPTION** – `transcribe_voice` calls Whisper with language hint `"uz"` (Uzbek). Audio is downloaded to a temp `.ogg` file and deleted after use.
4. **CLAUDE PARSING** – `parse_spending_with_claude` sends free-form text to `claude-opus-4-5` and expects a JSON response `{amount, category, description}` or `{"error": "no_spending"}`. Uses a strict system prompt that forbids markdown in the response.
5. **FORMATTERS** – `fmt_amount` formats large UZS values as `K`/`M` suffixes. `fmt_summary` builds the Markdown monthly report with ASCII bar charts.
6. **HANDLERS** – async Telegram handler functions. `handle_voice` and `handle_text` both funnel into `process_spending_text`, which calls Claude and saves the entry, then shows inline buttons for "Undo" and "Summary".
7. **MAIN** – wires all handlers into `python-telegram-bot`'s `Application` and runs polling.

**Message flow:**
- Voice → temp OGG → Whisper → text → Claude → `add_spending` → reply with inline keyboard
- Text → Claude → `add_spending` → reply with inline keyboard
- Inline "Undo" button → removes entry by ID from the month's list and re-saves

## Key Conventions

- **Linting**: max line length is 127 characters (matches CI).
- **Claude model**: currently `claude-opus-4-5`. Update this string if upgrading.
- **Currency/locale**: `CURRENCY` and Whisper `language` are hardcoded at the top of the file for easy customization.
- **Deployment**: Heroku (or any platform supporting a `Procfile`) runs it as a `worker` dyno — no web server.
- **No tests exist yet** — the CI step runs `pytest` but there are no test files; adding them goes in a `tests/` directory.
