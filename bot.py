import os
import io
import json
import html
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("bot")

MAX_OUT = 3800

# ============================================================
# Health server
# ============================================================
class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Type", "text/plain"); self.end_headers()
        self.wfile.write(b"JSON Bot alive.")
    def do_HEAD(self):
        self.send_response(200); self.send_header("Content-Type", "text/plain"); self.end_headers()
    def log_message(self, format, *args):
        return

def run_health_server():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), HealthHandler).serve_forever()

# ============================================================
# JSON logic
# ============================================================
def pretty(src: str) -> str:
    return json.dumps(json.loads(src), indent=2, ensure_ascii=False)

def minify(src: str) -> str:
    return json.dumps(json.loads(src), separators=(",", ":"), ensure_ascii=False)

def kb(current):
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(("• " if current == "pretty" else "") + "🎨 Pretty", callback_data="js:pretty"),
        InlineKeyboardButton(("• " if current == "minify" else "") + "🗜 Minify", callback_data="js:minify"),
    ]])

async def send_result(target, context, mode):
    src = context.user_data.get("jsonsrc")
    if not src:
        await target.reply_text("Send me some JSON first.")
        return
    try:
        out = pretty(src) if mode == "pretty" else minify(src)
    except Exception as e:
        await target.reply_text(f"❌ Error: {html.escape(str(e))}")
        return
    label = "🎨 Formatted JSON" if mode == "pretty" else "🗜 Minified JSON"

    if len(out) > MAX_OUT:
        bio = io.BytesIO(out.encode("utf-8")); bio.name = "formatted.json"
        await target.reply_document(bio, caption=f"{label} (sent as a file — it's long).")
    else:
        await target.reply_text(f"<b>{label}:</b>\n\n<pre>{html.escape(out)}</pre>",
                                parse_mode="HTML", reply_markup=kb(mode))

# ============================================================
# Handlers
# ============================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🧩 *JSON Formatter & Validator*\n\n"
        "Paste any JSON and I'll pretty-print it. Tap *🗜 Minify* to compress it, "
        "or I'll point out exactly where any syntax error is.\n\n"
        "Paste your JSON below 👇",
        parse_mode="Markdown",
    )

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    src = update.message.text or ""
    if not src.strip():
        return
    try:
        json.loads(src)
    except json.JSONDecodeError as e:
        await update.message.reply_text(
            f"❌ <b>Invalid JSON</b>\nLine {e.lineno}, column {e.colno}: {html.escape(e.msg)}",
            parse_mode="HTML")
        return
    context.user_data["jsonsrc"] = src
    await send_result(update.message, context, "pretty")

async def mode_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    mode = q.data.split(":", 1)[1]
    await send_result(q.message, context, mode)

# ============================================================
# Main
# ============================================================
def main():
    token = os.environ.get("BOT_TOKEN")
    if not token:
        log.critical("BOT_TOKEN env var missing!")
        return

    threading.Thread(target=run_health_server, daemon=True).start()

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(mode_callback, pattern=r"^js:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    log.info("JSON Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
