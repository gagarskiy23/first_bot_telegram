from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler
from db import Database
from config import ADMIN_ID

(
    ASK_SURVEY_TITLE,
    ASK_SURVEY_DESC,
    ASK_SURVEY_MSG,
    ASK_Q_SURVEY,
    ASK_Q_TEXT,
    ASK_Q_TYPE,
    ASK_Q_OPTIONS,
    ASK_ADMIN_ID,
) = range(8)


def _admin_filter(update: Update) -> bool:
    db = Database()
    user_id = update.effective_user.id
    return db.is_admin(user_id) or user_id == ADMIN_ID


async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_filter(update):
        await update.message.reply_text("У вас нет прав администратора.")
        return

    keyboard = [
        [InlineKeyboardButton("Создать опрос", callback_data="admin:new_survey")],
        [InlineKeyboardButton("Добавить вопрос", callback_data="admin:add_question")],
        [InlineKeyboardButton("Результаты", callback_data="admin:results")],
        [InlineKeyboardButton("Деактивировать опрос", callback_data="admin:deactivate")],
        [InlineKeyboardButton("Добавить админа", callback_data="admin:add_admin")],
    ]
    await update.message.reply_text(
        "Панель администратора:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    action = query.data.split(":", 1)[1]

    if action == "new_survey":
        await query.edit_message_text("Введите название опроса:")
        return ASK_SURVEY_TITLE
    elif action == "add_question":
        return await _select_survey_for_question(update, context)
    elif action == "add_admin":
        await query.edit_message_text("Введите Telegram ID нового администратора:")
        return ASK_ADMIN_ID
    return ConversationHandler.END


async def ask_survey_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["survey_title"] = update.message.text
    await update.message.reply_text("Введите описание опроса (или отправьте '-' без описания):")
    return ASK_SURVEY_DESC


async def ask_survey_desc(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["survey_desc"] = update.message.text
    if context.user_data["survey_desc"] == "-":
        context.user_data["survey_desc"] = ""
    await update.message.reply_text(
        "Введите сообщение, которое увидит пользователь после прохождения опроса\n"
        "(или отправьте '-' для сообщения по умолчанию):"
    )
    return ASK_SURVEY_MSG


async def ask_survey_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db = Database()
    title = context.user_data["survey_title"]
    desc = context.user_data["survey_desc"]
    msg = update.message.text
    if msg == "-":
        msg = "Спасибо! Ваши ответы сохранены."
    survey_id = db.create_survey(title, desc, msg)
    await update.message.reply_text(f"Опрос создан! ID: {survey_id}.\nСообщение финала: {msg}")
    del context.user_data["survey_title"]
    del context.user_data["survey_desc"]
    return ConversationHandler.END


async def _select_survey_for_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db = Database()
    surveys = db.get_surveys()

    if not surveys:
        if update.callback_query:
            await update.callback_query.edit_message_text("Нет опросов. Сначала создайте опрос.")
        else:
            await update.message.reply_text("Нет опросов. Сначала создайте опрос.")
        return ConversationHandler.END

    keyboard = []
    for s in surveys:
        status = " (активен)" if s.is_active else " (неактивен)"
        keyboard.append([
            InlineKeyboardButton(f"{s.title}{status}", callback_data=f"q_survey:{s.id}")
        ])
    keyboard.append([InlineKeyboardButton("Отмена", callback_data="q_survey:cancel")])

    markup = InlineKeyboardMarkup(keyboard)
    if update.callback_query:
        await update.callback_query.edit_message_text(
            "Выберите опрос для добавления вопроса:", reply_markup=markup
        )
    else:
        await update.message.reply_text(
            "Выберите опрос для добавления вопроса:", reply_markup=markup
        )
    return ASK_Q_SURVEY


async def ask_q_survey_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data.split(":")[1]

    if data == "cancel":
        await query.edit_message_text("Отменено.")
        return ConversationHandler.END

    context.user_data["q_survey_id"] = int(data)
    await query.edit_message_text("Введите текст вопроса:")
    return ASK_Q_TEXT


async def ask_q_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["q_text"] = update.message.text
    keyboard = [
        [InlineKeyboardButton("Текст", callback_data="qtype:text")],
        [InlineKeyboardButton("Несколько вариантов", callback_data="qtype:multiple")],
    ]
    await update.message.reply_text(
        "Выберите тип вопроса:", reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return ASK_Q_TYPE


async def ask_q_type_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    qtype = query.data.split(":")[1]
    context.user_data["q_type"] = qtype

    if qtype == "text":
        db = Database()
        db.add_question(
            survey_id=context.user_data["q_survey_id"],
            text=context.user_data["q_text"],
            qtype=qtype,
        )
        await query.edit_message_text("Вопрос добавлен!")
        _clean_q_data(context)
        return ConversationHandler.END
    else:
        await query.edit_message_text(
            "Введите варианты ответа, каждый с новой строки:"
        )
        return ASK_Q_OPTIONS


async def ask_q_options(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db = Database()
    options = [line.strip() for line in update.message.text.split("\n") if line.strip()]

    if len(options) < 2:
        await update.message.reply_text(
            "Нужно минимум 2 варианта. Попробуйте снова:"
        )
        return ASK_Q_OPTIONS

    db.add_question(
        survey_id=context.user_data["q_survey_id"],
        text=context.user_data["q_text"],
        qtype=context.user_data["q_type"],
        options=options,
    )
    await update.message.reply_text("Вопрос добавлен!")
    _clean_q_data(context)
    return ConversationHandler.END


def _clean_q_data(context):
    for key in ["q_survey_id", "q_text", "q_type"]:
        context.user_data.pop(key, None)


async def show_results_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db = Database()
    surveys = db.get_surveys()

    if not surveys:
        if update.callback_query:
            await update.callback_query.edit_message_text("Нет опросов.")
        else:
            await update.message.reply_text("Нет опросов.")
        return ConversationHandler.END

    keyboard = []
    for s in surveys:
        keyboard.append([
            InlineKeyboardButton(s.title, callback_data=f"results:{s.id}")
        ])
    keyboard.append([InlineKeyboardButton("Отмена", callback_data="results:cancel")])

    markup = InlineKeyboardMarkup(keyboard)
    if update.callback_query:
        await update.callback_query.edit_message_text(
            "Выберите опрос для просмотра результатов:", reply_markup=markup
        )
    else:
        await update.message.reply_text(
            "Выберите опрос для просмотра результатов:", reply_markup=markup
        )


async def results_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data.split(":")[1]

    if data == "cancel":
        await query.edit_message_text("Отменено.")
        return ConversationHandler.END

    db = Database()
    results = db.get_results(int(data))
    survey = results["survey"]
    questions = results["questions"]
    total = results["total_responses"]
    answers = results["answers"]

    lines = [f"Результаты опроса: {survey.title}\n"]
    lines.append(f"Всего участников: {total}\n")

    for q in questions:
        lines.append(f"\n{q.text}")
        if q.type == "text":
            for val in answers.get(q.id, []):
                lines.append(f"  - {val}")
        elif q.type in ("choice", "multiple"):
            counts = {}
            for val in answers.get(q.id, []):
                for v in val.split(", "):
                    counts[v] = counts.get(v, 0) + 1
            for opt in (q.options or []):
                count = counts.get(opt, 0)
                bar = "█" * count if count else ""
                lines.append(f"  {opt}: {count} {bar}")

    await query.edit_message_text("\n".join(lines))


async def deactivate_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db = Database()
    surveys = db.get_active_surveys()

    if not surveys:
        if update.callback_query:
            await update.callback_query.edit_message_text("Нет активных опросов.")
        else:
            await update.message.reply_text("Нет активных опросов.")
        return ConversationHandler.END

    keyboard = []
    for s in surveys:
        keyboard.append([
            InlineKeyboardButton(s.title, callback_data=f"deactivate:{s.id}")
        ])
    keyboard.append([InlineKeyboardButton("Отмена", callback_data="deactivate:cancel")])

    markup = InlineKeyboardMarkup(keyboard)
    if update.callback_query:
        await update.callback_query.edit_message_text(
            "Выберите опрос для деактивации:", reply_markup=markup
        )
    else:
        await update.message.reply_text(
            "Выберите опрос для деактивации:", reply_markup=markup
        )


async def deactivate_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data.split(":")[1]

    if data == "cancel":
        await query.edit_message_text("Отменено.")
        return

    db = Database()
    db.deactivate_survey(int(data))
    await query.edit_message_text("Опрос деактивирован.")


async def ask_admin_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        new_id = int(update.message.text.strip())
    except ValueError:
        await update.message.reply_text("Некорректный ID. Введите число:")
        return ASK_ADMIN_ID

    db = Database()
    db.add_admin(new_id)
    await update.message.reply_text(f"Пользователь {new_id} добавлен в администраторы!")
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Отменено.")
    return ConversationHandler.END


async def cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Отменено.")
    return ConversationHandler.END
