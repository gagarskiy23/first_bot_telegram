import logging
import warnings
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ConversationHandler,
)
from config import BOT_TOKEN, ADMIN_ID
from db import Database
from handlers.common import start, help_command, surveys_command
from handlers.admin import (
    admin_panel,
    admin_callback,
    show_results_menu,
    deactivate_menu,
    ask_survey_title,
    ask_survey_desc,
    ask_survey_msg,
    ask_q_survey_callback,
    ask_q_text,
    ask_q_type_callback,
    ask_q_options,
    ask_admin_id,
    results_callback,
    deactivate_callback,
    cancel,
    ASK_SURVEY_TITLE,
    ASK_SURVEY_DESC,
    ASK_SURVEY_MSG,
    ASK_Q_SURVEY,
    ASK_Q_TEXT,
    ASK_Q_TYPE,
    ASK_Q_OPTIONS,
    ASK_ADMIN_ID,
)
from handlers.survey import (
    start_survey_callback,
    handle_answer,
    cancel_survey,
    ANSWERING,
    CONFIRMING,
)

warnings.filterwarnings("ignore", message="If 'per_message=False'")
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)


def main():
    db = Database()
    db.add_admin(ADMIN_ID)

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("surveys", surveys_command))

    admin_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(admin_callback, pattern=r"^admin:(?!results|deactivate)"),
        ],
        states={
            ASK_SURVEY_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_survey_title)],
            ASK_SURVEY_DESC: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_survey_desc)],
            ASK_SURVEY_MSG: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_survey_msg)],
            ASK_Q_SURVEY: [CallbackQueryHandler(ask_q_survey_callback, pattern=r"^q_survey:")],
            ASK_Q_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_q_text)],
            ASK_Q_TYPE: [CallbackQueryHandler(ask_q_type_callback, pattern=r"^qtype:")],
            ASK_Q_OPTIONS: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_q_options)],
            ASK_ADMIN_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_admin_id)],
        },
        fallbacks=[
            CommandHandler("cancel", cancel),
            CallbackQueryHandler(cancel, pattern=r"^admin:cancel$"),
        ],
    )

    survey_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(start_survey_callback, pattern=r"^take:"),
        ],
        states={
            ANSWERING: [
                CallbackQueryHandler(handle_answer, pattern=r"^(ans:|multi_toggle:|multi_done:|confirm:)"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_answer),
            ],
            CONFIRMING: [
                CallbackQueryHandler(handle_answer, pattern=r"^confirm:"),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cancel_survey),
            CallbackQueryHandler(cancel_survey, pattern=r"^ans:cancel$"),
        ],
    )

    app.add_handler(admin_conv)
    app.add_handler(survey_conv)

    app.add_handler(CallbackQueryHandler(show_results_menu, pattern=r"^admin:results$"))
    app.add_handler(CallbackQueryHandler(deactivate_menu, pattern=r"^admin:deactivate$"))
    app.add_handler(CallbackQueryHandler(results_callback, pattern=r"^results:"))
    app.add_handler(CallbackQueryHandler(deactivate_callback, pattern=r"^deactivate:"))
    app.add_handler(CommandHandler("admin", admin_panel))

    print("Бот запущен...")
    app.run_polling()


if __name__ == "__main__":
    main()
