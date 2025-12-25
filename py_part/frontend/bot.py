import os
import logging
import asyncio
import traceback
import tempfile
from datetime import datetime, timedelta
from telegram import Update, Bot, Message
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
from telegram.error import TelegramError, BadRequest
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

# Импорт модулей проекта
from config import (
    TELEGRAM_TOKEN, DEFAULT_MESSAGES_COUNT, MAX_MESSAGES_COUNT,
    LOG_PATH, ADMIN_CHAT_ID
)
from ai_service import AIService
from error_handler import ErrorHandler
from notifications import NotificationManager
from state_manager import StateManager

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    filename=LOG_PATH
)
logger = logging.getLogger(__name__)

# Инициализация менеджера состояний
state_manager = StateManager()

# Декоратор для обработки ошибок в командах
def command_handler(func):
    """Декоратор для обработки ошибок в командах"""
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        try:
            return await func(update, context)
        except Exception as e:
            user = update.effective_user
            chat_id = update.effective_chat.id
            command_name = func.__name__
            
            logger.error(f"Ошибка при выполнении команды /{command_name}: {e}")
            
            # Отправка сообщения об ошибке пользователю
            await update.message.reply_text(
                "Произошла ошибка при выполнении команды. Пожалуйста, попробуйте позже."
            )
            
            # Уведомление администратора
            error_message = f"Ошибка при выполнении команды /{command_name}:\n{str(e)}\nПользователь: {user.full_name} (ID: {user.id})\nЧат ID: {chat_id}"
            await NotificationManager.notify_admin(error_message, level="ERROR")
            
    return wrapper

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    user = update.effective_user
    
    await update.message.reply_text(
        f"Привет, {user.first_name}! Я бот для создания кратких резюме обсуждений в Telegram.\n\n"
        "Доступные команды:\n"
        "/summarize [количество] - Получить резюме последних сообщений в чате\n"
        "/topics [количество] - Анализ основных тем обсуждения\n"
        "/export <формат> [количество] - Экспорт данных чата\n"
        "\nДоступные форматы для экспорта: text, json, summary\n"
        "\nПримеры:\n"
        "/summarize 20 - суммаризация 20 сообщений\n"
        "/export json 30 - экспорт 30 сообщений в JSON\n"
        "/export summary - экспорт в виде резюме\n"
    )

async def get_recent_messages_from_api(chat_id: int, limit: int, bot: Bot) -> list:
    """Получение последних сообщений из чата через Telegram API"""
    messages = []
    
    try:
        # Получаем последние сообщения из чата
        offset_id = 0
        total_fetched = 0
        
        while total_fetched < limit:
            try:
                # Получаем порцию сообщений
                batch_messages = await bot.get_chat_history(
                    chat_id=chat_id,
                    limit=min(100, limit - total_fetched),
                    offset=offset_id
                )
                
                if not batch_messages:
                    break
                
                # Преобразуем сообщения в нужный формат
                async for msg in batch_messages:
                    if msg.text and not msg.text.startswith('/'):
                        messages.append({
                            'text': msg.text,
                            'from': {
                                'first_name': msg.from_user.first_name if msg.from_user else "Пользователь"
                            },
                            'date': msg.date
                        })
                        total_fetched += 1
                    
                    if total_fetched >= limit:
                        break
                
                if total_fetched >= limit:
                    break
                    
                # Обновляем offset для следующей порции
                if batch_messages:
                    offset_id = batch_messages[-1].message_id
                else:
                    break
                    
            except BadRequest as e:
                logger.error(f"Ошибка при получении истории чата: {e}")
                break
                
    except Exception as e:
        logger.error(f"Ошибка при получении сообщений из API: {e}")
    
    # Возвращаем сообщения в хронологическом порядке
    return list(reversed(messages))

@command_handler
async def summarize(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /summarize"""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    # Отправка сообщения о начале обработки
    processing_message = await update.message.reply_text("⏳ Получаю историю сообщений...")
    
    try:
        # Получение количества сообщений для анализа
        messages_count = DEFAULT_MESSAGES_COUNT
        if context.args and context.args[0].isdigit():
            messages_count = min(int(context.args[0]), MAX_MESSAGES_COUNT)
        
        # Создаем бота для доступа к API
        bot = context.bot
        
        # Получаем сообщения из API
        messages = await get_recent_messages_from_api(chat_id, messages_count, bot)
        
        if not messages:
            await processing_message.edit_text(
                "В чате нет текстовых сообщений для суммаризации за последнее время. "
                "Отправьте несколько сообщений и повторите команду."
            )
            return
        
        logger.info(f"Получено {len(messages)} сообщений для суммаризации")
        
        await processing_message.edit_text(f"⏳ Анализирую и очищаю {len(messages)} сообщений...")
        
        # Получение резюме от AI (через ai_service из контекста)
        ai_service = context.application.ai_service
        summary = await ai_service.summarize_text(messages)
        
        # Отправка резюме пользователю
        await processing_message.edit_text(f"💬 Резюме обсуждения ({len(messages)} сообщений):\n\n{summary}")
    
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /summarize: {e}")
        await processing_message.edit_text(f"Произошла ошибка при создании резюме: {str(e)}")

@command_handler
async def topics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /topics для анализа основных тем обсуждения"""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    # Отправка сообщения о начале обработки
    processing_message = await update.message.reply_text("⏳ Получаю историю сообщений для анализа...")
    
    try:
        # Получение количества сообщений для анализа
        messages_count = DEFAULT_MESSAGES_COUNT
        if context.args and context.args[0].isdigit():
            messages_count = min(int(context.args[0]), MAX_MESSAGES_COUNT)
        
        # Создаем бота для доступа к API
        bot = context.bot
        
        # Получаем сообщения из API
        messages = await get_recent_messages_from_api(chat_id, messages_count, bot)
        
        if not messages:
            await processing_message.edit_text("В чате нет текстовых сообщений для анализа за последнее время.")
            return
        
        await processing_message.edit_text(f"⏳ Анализирую темы в {len(messages)} сообщениях...")
        
        # Получение анализа тем от AI
        topics_analysis = await AIService.analyze_topics(messages)
        
        # Отправка результата пользователю
        await processing_message.edit_text(f"📊 Анализ тем обсуждения ({len(messages)} сообщений):\n\n{topics_analysis}")
    
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /topics: {e}")
        await processing_message.edit_text("Произошла ошибка при анализе тем. Пожалуйста, попробуйте позже.")
        
        # Уведомление администратора о проблеме
        error_message = f"Ошибка при выполнении команды /topics:\n{str(e)}\nПользователь: {user.full_name} (ID: {user.id})\nЧат ID: {chat_id}"
        await NotificationManager.notify_admin(error_message, level="ERROR")

@command_handler
async def export_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /export для экспорта данных чата"""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    # Отправка сообщения о начале обработки
    processing_message = await update.message.reply_text("⏳ Получаю историю сообщений для экспорта...")
    
    try:
        # Получение формата экспорта
        format_type = "text"  # По умолчанию
        if context.args:
            format_type = context.args[0].lower()
            if format_type not in ["text", "json", "summary"]:
                await processing_message.edit_text(
                    "Неподдерживаемый формат экспорта. Доступные форматы: text, json, summary\n\n"
                    "Примеры:\n"
                    "/export text - экспорт в текстовом формате\n"
                    "/export json - экспорт в JSON\n"
                    "/export summary - экспорт в виде резюме\n"
                    "/export json 30 - экспорт 30 сообщений в JSON"
                )
                return
        
        # Получение количества сообщений
        messages_count = DEFAULT_MESSAGES_COUNT
        if len(context.args) > 1 and context.args[1].isdigit():
            messages_count = min(int(context.args[1]), MAX_MESSAGES_COUNT)
        
        # Создаем бота для доступа к API
        bot = context.bot
        
        # Получаем сообщения из API
        messages = await get_recent_messages_from_api(chat_id, messages_count, bot)
        
        if not messages:
            await processing_message.edit_text("В чате нет текстовых сообщений для экспорта за последнее время.")
            return
        
        await processing_message.edit_text(f"⏳ Подготавливаю экспорт {len(messages)} сообщений...")
        
        # Экспорт данных
        export_data = await AIService.export_chat_data(messages, format_type)
        
        # Отправка результата
        if format_type == "json" and len(export_data) > 4000:
            # Если JSON слишком большой, отправляем как файл
            with tempfile.NamedTemporaryFile(suffix=".json", mode="w", delete=False, encoding="utf-8") as temp_file:
                temp_file.write(export_data)
                temp_file_path = temp_file.name
            
            await update.message.reply_document(
                document=open(temp_file_path, "rb"),
                filename=f"chat_export_{chat_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                caption=f"Экспорт {len(messages)} сообщений в формате JSON"
            )
            
            # Удаление временного файла
            os.remove(temp_file_path)
            
            await processing_message.delete()
        elif len(export_data) > 4000:
            # Если текст слишком длинный, разбиваем на части
            chunks = [export_data[i:i+4000] for i in range(0, len(export_data), 4000)]
            await processing_message.edit_text(f"📤 Экспорт {len(messages)} сообщений. Сообщение слишком длинное, отправляю частями...")
            
            for i, chunk in enumerate(chunks, 1):
                await update.message.reply_text(f"Часть {i}/{len(chunks)}:\n\n{chunk}")
            
            await processing_message.delete()
        else:
            # Отправка текстом
            format_names = {
                "text": "текстовом формате",
                "json": "формате JSON",
                "summary": "виде краткого резюме"
            }
            
            await processing_message.edit_text(
                f"📤 Экспорт {len(messages)} сообщений в {format_names.get(format_type, 'текстовом формате')}:\n\n{export_data}"
            )
    
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /export: {e}")
        await processing_message.edit_text("Произошла ошибка при экспорте данных. Пожалуйста, попробуйте позже.")
        
        # Уведомление администратора о проблеме
        error_message = f"Ошибка при выполнении команды /export:\n{str(e)}\nПользователь: {user.full_name} (ID: {user.id})\nЧат ID: {chat_id}"
        await NotificationManager.notify_admin(error_message, level="ERROR")

@command_handler
async def test_notification(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Тестирование системы уведомлений администратора"""
    user = update.effective_user
    
    # Проверка, настроены ли уведомления администратора
    if not ADMIN_CHAT_ID:
        await update.message.reply_text(
            "❌ Настройки администратора не заданы. Для использования системы уведомлений необходимо настроить "
            "ADMIN_CHAT_ID в файле .env"
        )
        return
    
    # Проверка, является ли пользователь администратором
    if ADMIN_CHAT_ID and str(user.id) != ADMIN_CHAT_ID:
        await update.message.reply_text("У вас нет прав для выполнения этой команды.")
        return
    
    # Отправка тестового уведомления
    test_message = f"Это тестовое уведомление от AI Summary Bot.\nОтправлено пользователем: {user.full_name}"
    
    notification_sent = await NotificationManager.notify_admin(
        message=test_message,
        subject="Тестовое уведомление",
        level="INFO",
        include_traceback=False
    )
    
    if notification_sent:
        await update.message.reply_text("✅ Тестовое уведомление успешно отправлено администратору.")
    else:
        await update.message.reply_text("❌ Не удалось отправить тестовое уведомление. Проверьте настройки и логи.")

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик ошибок"""
    # Получение информации об ошибке
    error = context.error
    tb_string = ''.join(traceback.format_exception(None, error, error.__traceback__))
    
    # Логирование ошибки
    logger.error(f"Произошла ошибка: {error}\n{tb_string}")
    
    # Подготовка информации о контексте ошибки
    update_str = update.to_dict() if update else "Нет данных"
    
    # Формирование сообщения об ошибке
    error_message = f"Произошла ошибка при обработке запроса:\n{error}\n\nКонтекст:\n{update_str}"
    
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

def main():
    """Основная функция запуска бота"""
    try:
        # Создание приложения
        application = Application.builder().token(TELEGRAM_TOKEN).build()
        
        # Создаем и инициализируем AIService
        ai_service = AIService()
        
        # Инициализируем асинхронно в основном потоке
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(ai_service.initialize())
        loop.close()
        
        # Передаем ai_service в контекст
        application.ai_service = ai_service
        
        # Добавление обработчиков команд
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("summarize", summarize))
        application.add_handler(CommandHandler("test_notification", test_notification))
        application.add_handler(CommandHandler("topics", topics))
        application.add_handler(CommandHandler("export", export_chat))
        
        # Добавление обработчика ошибок
        application.add_error_handler(error_handler)
        
        # Логирование запуска бота
        logger.info("AI Summary Bot запущен с DataCleaner")
        
        # Уведомление администратора о запуске
        if ADMIN_CHAT_ID:
            NotificationManager.notify_admin_sync(
                message="AI Summary Bot был запущен/перезапущен с DataCleaner", 
                subject="Запуск бота",
                level="INFO",
                include_traceback=False
            )
        
        # Запуск бота
        application.run_polling()
    
    except Exception as e:
        logger.critical(f"Критическая ошибка при запуске бота: {e}")
        traceback.print_exc()
        if ADMIN_CHAT_ID:
            NotificationManager.notify_admin_sync(
                message=f"Критическая ошибка при запуске бота: {e}", 
                subject="Ошибка запуска",
                level="CRITICAL",
                include_traceback=True
            )

if __name__ == "__main__":
    main()