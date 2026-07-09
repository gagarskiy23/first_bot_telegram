import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler
from db import Database

logger = logging.getLogger(__name__)

ANSWERING, CONFIRMING = range(2)


async def start_survey_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    survey_id = int(query.data.split(":")[1])

    db = Database()
    survey = db.get_survey(survey_id)
    questions = db.get_questions(survey_id)

    if not survey or not survey.is_active:
        await query.edit_message_text("Этот опрос недоступен.")
        return ConversationHandler.END

    if not questions:
        await query.edit_message_text("В этом опросе нет вопросов.")
        return ConversationHandler.END

    response_id = db.create_response(survey_id, query.from_user.id)

    context.user_data["survey_id"] = survey_id
    context.user_data["response_id"] = response_id
    context.user_data["questions"] = questions
    context.user_data["current_q"] = 0
    context.user_data["answers"] = []

    await _send_question(query, context)
    return ANSWERING


async def _send_question(query_or_update, context):
    questions = context.user_data["questions"]
    idx = context.user_data["current_q"]

    if idx >= len(questions):
        return await _ask_confirmation(query_or_update, context)

    q = questions[idx]
    text = f"Вопрос {idx + 1}/{len(questions)}:\n{q.text}"

    if q.type == "text":
        if hasattr(query_or_update, "message"):
            await query_or_update.message.reply_text(text)
        else:
            await query_or_update.edit_message_text(text)
        return ANSWERING

    elif q.type == "choice":
        keyboard = [
            [InlineKeyboardButton(opt, callback_data=f"ans:{q.id}:{opt}")]
            for opt in (q.options or [])
        ]
        keyboard.append([InlineKeyboardButton("Отмена", callback_data="ans:cancel")])
        markup = InlineKeyboardMarkup(keyboard)
        if hasattr(query_or_update, "message"):
            await query_or_update.message.reply_text(text, reply_markup=markup)
        else:
            await query_or_update.edit_message_text(text, reply_markup=markup)
        return ANSWERING

    elif q.type == "multiple":
        context.user_data["multi_sel"] = set()
        return await _show_multiple(query_or_update, context, q)


async def _show_multiple(query_or_update, context, q=None):
    questions = context.user_data["questions"]
    idx = context.user_data["current_q"]
    if q is None:
        q = questions[idx]
    selected = context.user_data.get("multi_sel", set())

    text = f"Вопрос {idx + 1}/{len(questions)}:\n{q.text}\n(выберите один или несколько)"

    keyboard = []
    for opt in (q.options or []):
        mark = " ✅" if opt in selected else ""
        keyboard.append([
            InlineKeyboardButton(f"{opt}{mark}", callback_data=f"multi_toggle:{q.id}:{opt}")
        ])
    keyboard.append([InlineKeyboardButton("Готово", callback_data=f"multi_done:{q.id}")])
    keyboard.append([InlineKeyboardButton("Отмена", callback_data="ans:cancel")])

    markup = InlineKeyboardMarkup(keyboard)
    if hasattr(query_or_update, "message"):
        await query_or_update.message.reply_text(text, reply_markup=markup)
    else:
        await query_or_update.edit_message_text(text, reply_markup=markup)
    return ANSWERING


async def handle_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        if update.callback_query:
            return await _handle_callback(update, context)
        elif update.message:
            return await _handle_text(update, context)
    except Exception as e:
        logger.error(f"handle_answer error: {e}", exc_info=True)
        await update.effective_message.reply_text("Произошла ошибка. Попробуйте ещё раз.")
        return ConversationHandler.END
    return ANSWERING


async def _handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "ans:cancel":
        await query.edit_message_text("Прохождение опроса отменено.")
        _clean_survey_data(context)
        return ConversationHandler.END

    parts = data.split(":", 2)

    if parts[0] == "ans":
        return await _handle_ans_callback(query, context, parts)

    elif parts[0] == "multi_toggle":
        return await _handle_multi_toggle(query, context, parts)

    elif parts[0] == "multi_done":
        return await _handle_multi_done(query, context, parts)

    elif parts[0] == "confirm":
        if parts[1] == "yes":
            return await _finish_survey(update, context)
        else:
            return await _cancel_survey(query, context)

    return ANSWERING


async def _handle_ans_callback(query, context, parts):
    questions = context.user_data["questions"]
    idx = context.user_data["current_q"]

    if idx >= len(questions):
        await query.edit_message_text("Опрос уже завершён.")
        return ConversationHandler.END

    current_q = questions[idx]
    cb_q_id = int(parts[1])

    if cb_q_id != current_q.id:
        await query.answer("Пожалуйста, ответьте на текущий вопрос.", show_alert=True)
        return ANSWERING

    context.user_data["answers"].append(parts[2])
    context.user_data["current_q"] = idx + 1
    return await _send_question(query, context)


async def _handle_multi_toggle(query, context, parts):
    opt = parts[2]
    selected = context.user_data.get("multi_sel", set())
    if opt in selected:
        selected.remove(opt)
    else:
        selected.add(opt)
    context.user_data["multi_sel"] = selected
    return await _show_multiple(query, context)


async def _handle_multi_done(query, context, parts):
    selected = context.user_data.get("multi_sel", set())
    value = ", ".join(sorted(selected)) if selected else "(нет выбора)"
    context.user_data["answers"].append(value)
    context.user_data["current_q"] += 1
    context.user_data.pop("multi_sel", None)
    return await _send_question(query, context)


async def _handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    questions = context.user_data["questions"]
    idx = context.user_data["current_q"]

    if idx >= len(questions):
        await update.message.reply_text("Опрос уже завершён.")
        return ConversationHandler.END

    if questions[idx].type != "text":
        await update.message.reply_text("Пожалуйста, выберите вариант из предложенных.")
        return ANSWERING

    context.user_data["answers"].append(update.message.text)
    context.user_data["current_q"] = idx + 1
    return await _send_question(update, context)


async def _ask_confirmation(query_or_update, context):
    text = "Все вопросы пройдены. Отправить ответы?"
    keyboard = [
        [
            InlineKeyboardButton("Да", callback_data="confirm:yes"),
            InlineKeyboardButton("Нет", callback_data="confirm:no"),
        ]
    ]
    markup = InlineKeyboardMarkup(keyboard)
    if hasattr(query_or_update, "message"):
        await query_or_update.message.reply_text(text, reply_markup=markup)
    else:
        await query_or_update.edit_message_text(text, reply_markup=markup)
    return CONFIRMING


async def _finish_survey(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db = Database()
    survey_id = context.user_data["survey_id"]
    response_id = context.user_data["response_id"]
    questions = context.user_data["questions"]
    answers = context.user_data["answers"]

    for i, q in enumerate(questions):
        if i < len(answers):
            db.save_answer(response_id, q.id, answers[i])

    db.complete_response(response_id)

    survey = db.get_survey(survey_id)
    completion_msg = survey.completion_message if survey else "Спасибо! Ваши ответы сохранены."

    query = update.callback_query
    if query:
        await query.edit_message_text(completion_msg)

    user = update.effective_user
    survey_title = survey.title if survey else "(без названия)"
    notification = (
        f"Пользователь {user.full_name} (@{user.username or 'нет юзернейма'}, ID: {user.id})\n"
        f"прошёл опрос «{survey_title}»"
    )
    for admin_id in db.get_admins():
        try:
            await context.bot.send_message(chat_id=admin_id, text=notification)
        except Exception as e:
            logger.warning(f"Не удалось уведомить админа {admin_id}: {e}")

    _clean_survey_data(context)
    return ConversationHandler.END


async def _cancel_survey(query, context):
    await query.edit_message_text("Прохождение опроса отменено.")
    _clean_survey_data(context)
    return ConversationHandler.END


def _clean_survey_data(context):
    for key in ["survey_id", "response_id", "questions", "current_q", "answers", "multi_sel"]:
        context.user_data.pop(key, None)


async def cancel_survey(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Прохождение опроса отменено.")
    _clean_survey_data(context)
    return ConversationHandler.END
