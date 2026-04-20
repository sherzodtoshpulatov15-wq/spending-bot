"""
Telegram Spending Tracker Bot
Uses Whisper for voice transcription + Claude for parsing spending + tracks monthly data
"""

import os
import json
import logging
import asyncio
from datetime import datetime, date
from pathlib import Path
import tempfile
import subprocess

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    filters, ContextTypes, CallbackQueryHandler
)
import anthropic
import openai  # for Whisper STT

# ── CONFIG ──────────────────────────────────────────────────────────────────
TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ANTHROPIC_KEY  = os.environ["ANTHROPIC_API_KEY"]
OPENAI_KEY     = os.environ["OPENAI_API_KEY"]   # for Whisper
DATA_FILE      = Path("spendings.json")
CURRENCY       = "UZS"  # Change to your currency: USD, EUR, etc.

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
log = logging.getLogger(__name__)

claude  = anthropic.Anthropic(api_key=ANTHROPIC_KEY)
whisper = openai.OpenAI(api_key=OPENAI_KEY)

# ── DATA HELPERS ─────────────────────────────────────────────────────────────
def load_data() -> dict:
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text())
    return {}

def save_data(data: dict):
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2))

def month_key() -> str:
    return date.today().strftime("%Y-%m")

def add_spending(amount: float, category: str, description: str, raw_text: str) -> dict:
    data = load_data()
    mk = month_key()
    if mk not in data:
        data[mk] = []
    entry = {
        "id": len(data[mk]) + 1,
        "amount": amount,
        "category": category,
        "description": description,
        "raw": raw_text,
        "date": date.today().isoformat(),
        "time": datetime.now().strftime("%H:%M"),
    }
    data[mk].append(entry)
    save_data(data)
    return entry

def get_monthly_summary(month: str | None = None) -> dict:
    data = load_data()
    mk = month or month_key()
    entries = data.get(mk, [])
    if not entries:
        return {"total": 0, "by_category": {}, "entries": [], "month": mk}
    
    by_cat: dict[str, float] = {}
    total = 0.0
    for e in entries:
        cat = e["category"]
        by_cat[cat] = by_cat.get(cat, 0) + e["amount"]
        total += e["amount"]
    
    return {
        "total": total,
        "by_category": dict(sorted(by_cat.items(), key=lambda x: -x[1])),
        "entries": entries,
        "month": mk,
        "count": len(entries),
    }

# ── TRANSCRIPTION ────────────────────────────────────────────────────────────
async def transcribe_voice(file_path: str) -> str:
    with open(file_path, "rb") as f:
        transcript = whisper.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            language="uz",   # Uzbek – Whisper auto-detects but hint helps
            response_format="text"
        )
    return transcript.strip()

# ── CLAUDE PARSING ───────────────────────────────────────────────────────────
def parse_spending_with_claude(text: str) -> dict | None:
    """Extract amount, category, description from free-form text."""
    system = """You extract spending information from spoken text. 
Return ONLY valid JSON with these fields:
{
  "amount": <number>,
  "category": "<one of: food, transport, shopping, health, entertainment, utilities, education, other>",
  "description": "<short 3-5 word description in English>"
}

If no clear spending is mentioned, return {"error": "no_spending"}.
Do not include markdown or explanation, just the JSON object."""

    response = claude.messages.create(
        model="claude-opus-4-5",
        max_tokens=200,
        system=system,
        messages=[{"role": "user", "content": f"Extract spending from: {text}"}]
    )
    
    try:
        result = json.loads(response.content[0].text.strip())
        return result
    except Exception:
        return None

# ── FORMATTERS ───────────────────────────────────────────────────────────────
CATEGORY_EMOJI = {
    "food": "🍽️", "transport": "🚌", "shopping": "🛍️",
    "health": "💊", "entertainment": "🎬", "utilities": "💡",
    "education": "📚", "other": "📦"
}

def fmt_amount(amount: float) -> str:
    if amount >= 1_000_000:
        return f"{amount/1_000_000:.1f}M {CURRENCY}"
    elif amount >= 1_000:
        return f"{amount/1_000:.0f}K {CURRENCY}"
    return f"{amount:.0f} {CURRENCY}"

def fmt_summary(summary: dict) -> str:
    if summary["total"] == 0:
        return "📭 No spendings recorded this month yet."
    
    year, month_num = summary["month"].split("-")
    month_name = datetime(int(year), int(month_num), 1).strftime("%B %Y")
    
    lines = [f"📊 *{month_name} Summary*\n"]
    lines.append(f"💰 Total: *{fmt_amount(summary['total'])}*")
    lines.append(f"📝 Entries: {summary['count']}\n")
    lines.append("*By Category:*")
    
    for cat, amt in summary["by_category"].items():
        emoji = CATEGORY_EMOJI.get(cat, "📦")
        pct = (amt / summary["total"]) * 100
        bar = "█" * int(pct / 10) + "░" * (10 - int(pct / 10))
        lines.append(f"{emoji} {cat.title()}: {fmt_amount(amt)} ({pct:.0f}%)\n`{bar}`")
    
    return "\n".join(lines)

# ── HANDLERS ─────────────────────────────────────────────────────────────────
async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = (
        "👋 *Spending Tracker Bot*\n\n"
        "Send me a *voice message* describing your spending:\n"
        "_'Spent 50,000 soum on lunch'_\n"
        "_'Taxi to airport, 80,000'_\n\n"
        "Commands:\n"
        "• /summary – this month's report\n"
        "• /last – last 5 entries\n"
        "• /undo – remove last entry\n"
        "• /help – usage guide"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")

async def help_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = (
        "🎙️ *How to use:*\n\n"
        "1. Press the mic button in Telegram\n"
        "2. Say what you spent (any language)\n"
        "3. I'll parse amount + category automatically\n\n"
        "📝 *Or type:* `50000 lunch` or `bought groceries 120000`\n\n"
        "🗂 *Categories:* food, transport, shopping, health, entertainment, utilities, education, other"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")

async def handle_voice(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("🎙️ Transcribing…")
    
    voice = update.message.voice
    file = await ctx.bot.get_file(voice.file_id)
    
    with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
        await file.download_to_drive(tmp.name)
        tmp_path = tmp.name
    
    try:
        text = await transcribe_voice(tmp_path)
        await msg.edit_text(f"📝 Heard: _{text}_\n\n⚙️ Parsing…", parse_mode="Markdown")
        await process_spending_text(update, ctx, text, msg)
    except Exception as e:
        log.error(f"Voice error: {e}")
        await msg.edit_text("❌ Could not process voice. Try again or type your spending.")
    finally:
        Path(tmp_path).unlink(missing_ok=True)

async def handle_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if text.startswith("/"):
        return
    msg = await update.message.reply_text("⚙️ Parsing…")
    await process_spending_text(update, ctx, text, msg)

async def process_spending_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE, text: str, msg):
    parsed = parse_spending_with_claude(text)
    
    if not parsed or "error" in parsed:
        await msg.edit_text("🤷 Couldn't detect a spending. Try: _'50000 lunch'_ or _'taxi 30000'_", parse_mode="Markdown")
        return
    
    amount   = float(parsed["amount"])
    category = parsed["category"]
    description = parsed["description"]
    
    entry = add_spending(amount, category, description, text)
    emoji = CATEGORY_EMOJI.get(category, "📦")
    
    keyboard = [[
        InlineKeyboardButton("❌ Undo", callback_data=f"undo:{entry['id']}:{month_key()}"),
        InlineKeyboardButton("📊 Summary", callback_data="summary")
    ]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    response = (
        f"✅ *Recorded!*\n\n"
        f"{emoji} {description.title()}\n"
        f"💰 {fmt_amount(amount)}\n"
        f"🏷 {category.title()}\n"
        f"📅 {entry['date']} {entry['time']}"
    )
    await msg.edit_text(response, parse_mode="Markdown", reply_markup=reply_markup)

async def summary_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    summary = get_monthly_summary()
    keyboard = [[InlineKeyboardButton("📋 Show all entries", callback_data="last_all")]]
    await update.message.reply_text(
        fmt_summary(summary),
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def last_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    summary = get_monthly_summary()
    entries = summary["entries"][-5:][::-1]
    if not entries:
        await update.message.reply_text("📭 No entries yet this month.")
        return
    
    lines = ["*Last entries:*\n"]
    for e in entries:
        emoji = CATEGORY_EMOJI.get(e["category"], "📦")
        lines.append(f"{emoji} {fmt_amount(e['amount'])} – {e['description']} _{e['date']}_")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

async def undo_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    data = load_data()
    mk = month_key()
    if not data.get(mk):
        await update.message.reply_text("Nothing to undo.")
        return
    removed = data[mk].pop()
    save_data(data)
    await update.message.reply_text(
        f"🗑 Removed: {removed['description']} ({fmt_amount(removed['amount'])})"
    )

async def button_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    if query.data == "summary":
        summary = get_monthly_summary()
        await query.edit_message_text(fmt_summary(summary), parse_mode="Markdown")
    
    elif query.data.startswith("undo:"):
        _, entry_id, mk = query.data.split(":")
        data = load_data()
        before = len(data.get(mk, []))
        data[mk] = [e for e in data.get(mk, []) if str(e["id"]) != entry_id]
        save_data(data)
        if len(data.get(mk, [])) < before:
            await query.edit_message_text("🗑 Entry removed.")
        else:
            await query.edit_message_text("⚠️ Entry not found.")

# ── MAIN ──────────────────────────────────────────────────────────────────────
def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("summary", summary_cmd))
    app.add_handler(CommandHandler("last", last_cmd))
    app.add_handler(CommandHandler("undo", undo_cmd))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(CallbackQueryHandler(button_handler))
    log.info("Bot started!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
