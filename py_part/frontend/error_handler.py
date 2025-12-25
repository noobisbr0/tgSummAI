import logging
import traceback
from telegram import Update
from telegram.ext import ContextTypes
from notifications import NotificationManager

class ErrorHandler:
    @staticmethod
    async def handle_error(update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка ошибок в боте"""
        # Получение информации об ошибке
        error = context.error
        tb_string = ''.join(traceback.format_exception(None, error, error.__traceback__))
        
        # Логирование ошибки
        logging.error(f"Произошла ошибка: {error}\n{tb_string}")
        
        # Подготовка информации о контексте ошибки
        update_str = update.to_dict() if update else "Нет данных"
        
        # Формирование сообщения об ошибке
        error_message = f"Произошла ошибка при обработке запроса:\n{error}"
        
        # Уведомление администратора
        await NotificationManager.notify_admin(
            message=error_message,
            subject="Ошибка в боте",
            level="ERROR",
            include_traceback=True
        )
        
        # Отправка сообщения пользователю, если возможно
        if update and update.effective_message:
            await update.effective_message.reply_text(
                "Произошла ошибка при обработке вашего запроса. Администратор уведомлен о проблеме."
            )
