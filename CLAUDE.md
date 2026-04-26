# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A single-file Telegram bot that lets users log personal spending via voice messages or text. The pipeline is: Telegram voice → OpenAI Whisper (transcription) → Claude (structured JSON extraction) → local JSON file storage.

## Required environment variables

```
TELEGRAM_BOT_TOKEN   # from @BotFather
ANTHROPIC_API_KEY    # for Claude parsing
OPENAI_API_KEY       # for Whisper STT
```

## Running the bot

```bash
pip install -r requirements.txt
python spending_bot.py
```

On Heroku/Railway the `Procfile` runs it as a worker dyno (`worker: python spending_bot.py`).

## Linting and tests

```bash
# Lint (matches CI config)
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics
flake8 . --count --exit-zero --max-complexity=10 --max-line-length=127 --statistics

# Tests
pytest
```

CI runs on Python 3.10. The workflow is in `.github/workflows/python-app.yml`.

## Architecture

Everything lives in `spending_bot.py`. Key sections, in order:

- **Config** – reads env vars, sets `DATA_FILE = Path("spendings.json")` and `CURRENCY = "UZS"`.
- **Data helpers** – `load_data`/`save_data` read/write a flat JSON file keyed by `"YYYY-MM"`, each month being a list of entry dicts. `add_spending` appends entries; `get_monthly_summary` aggregates by category.
- **Transcription** – `transcribe_voice` calls `whisper-1` with `language="uz"` (Uzbek hint, but Whisper auto-detects).
- **Claude parsing** – `parse_spending_with_claude` sends free-form text to `claude-opus-4-5` and expects a strict JSON response: `{amount, category, description}`. Categories are fixed: food, transport, shopping, health, entertainment, utilities, education, other.
- **Formatters** – `fmt_amount` shortens large UZS numbers (1 000 000 → "1.0M UZS"); `fmt_summary` builds a Markdown progress-bar report.
- **Handlers** – standard `python-telegram-bot` v21 async handlers. Voice goes through transcription then `process_spending_text`; plain text skips transcription and goes directly to `process_spending_text`. Inline keyboard buttons handle undo and quick summary.

## Data format

`spendings.json` structure:
```json
{
  "2024-01": [
    {
      "id": 1,
      "amount": 50000,
      "category": "food",
      "description": "lunch at cafe",
      "raw": "spent 50000 on lunch",
      "date": "2024-01-15",
      "time": "13:42"
    }
  ]
}
```

The `id` field is `len(entries) + 1` at insertion time — it is not globally unique across months and is used only for inline-button undo targeting within a month.

## Key conventions

- `CURRENCY` constant at the top of the file controls the display currency globally — change it there, not in formatter functions.
- The Claude model is hardcoded as `"claude-opus-4-5"` in `parse_spending_with_claude`. If upgrading the model, update it there with `max_tokens=200` kept small since only a tiny JSON object is expected.
- Voice files are downloaded to a `tempfile` with `.ogg` suffix and deleted in a `finally` block — keep this pattern for any new media handling.
- Telegram parse mode is `"Markdown"` (not `"MarkdownV2"`) throughout — keep consistent if adding new messages.
