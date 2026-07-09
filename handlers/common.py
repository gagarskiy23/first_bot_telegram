from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from db import Database


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db = Database()
    user = update.effective_user
    is_admin = db.is_admin(user.id)

    text = (
        f"Привет, {user.first_name}!\n\n"
        "Я бот-опросник. Вот что я умею:\n"
        "/surveys — посмотреть доступные опросы\n"
    )
    if is_admin:
        text += "/admin — панель администратора\n"
    text += "/help — помощь"

    await update.message.reply_text(text)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "Доступные команды:\n"
        "/start — приветствие\n"
        "/surveys — список опросов\n"
        "/help — помощь\n"
    )
    db = Database()
    if db.is_admin(update.effective_user.id):
        text += (
            "\nАдмин-команды:\n"
            "/admin — панель администратора\n"
        )
    await update.message.reply_text(text)


async def surveys_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db = Database()
    surveys = db.get_active_surveys()

    if not surveys:
        await update.message.reply_text("Нет доступных опросов.")
        return

    keyboard = []
    for s in surveys:
        desc = f" — {s.description}" if s.description else ""
        label = f"{s.title}{desc} ({s.question_count} вопр.)"
        keyboard.append([InlineKeyboardButton(label, callback_data=f"take:{s.id}")])

    await update.message.reply_text(
        "Выберите опрос для прохождения:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )
