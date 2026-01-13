import os
import logging
import asyncio
import traceback
import tempfile
from datetime import datetime
from telegram import Update, Bot, Message
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
from telegram.error import TelegramError, BadRequest
from telegram.constants import ParseMode
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

# Импорт модулей проекта
try:
    from config import (
        TELEGRAM_TOKEN, 
        OPENROUTER_API_KEY, 
        OPENROUTER_DEFAULT_MODEL,
        DEFAULT_MESSAGES_COUNT, 
        MAX_MESSAGES_COUNT,
        LOG_PATH, 
        ADMIN_CHAT_ID,
        NOTIFICATION_LEVEL,
        ALLOWED_USERS,
        ALLOWED_CHATS
    )
except ImportError as e:
    print(f"❌ Ошибка импорта config.py: {e}")
    # Значения по умолчанию
    TELEGRAM_TOKEN = ''
    OPENROUTER_API_KEY = ''
    OPENROUTER_DEFAULT_MODEL = 'openai/gpt-4-turbo'
    DEFAULT_MESSAGES_COUNT = 15
    MAX_MESSAGES_COUNT = 50
    LOG_PATH = 'logs/bot.log'
    ADMIN_CHAT_ID = ''
    NOTIFICATION_LEVEL = 'ERROR'
    ALLOWED_USERS = []
    ALLOWED_CHATS = []

# Импорт остальных модулей
from ai_service import AIService
from error_handler import ErrorHandler
from notifications import NotificationManager
from state_manager import StateManager
from message_storage import MessageStorage  # Новый импорт

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    filename=LOG_PATH
)
logger = logging.getLogger(__name__)

# Инициализация менеджера состояний
state_manager = StateManager()

# Инициализация хранилища сообщений
message_storage = MessageStorage()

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
        "/stats - Статистика сохраненных сообщений\n"
        "/clear_history - Очистить историю сообщений в этом чате\n"
        "\nДоступные форматы для экспорта: text, json, summary\n"
        "\nПримеры:\n"
        "/summarize 20 - суммаризация 20 сообщений\n"
        "/export json 30 - экспорт 30 сообщений в JSON\n"
        "/export summary - экспорт в виде резюме\n"
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Обработчик всех входящих сообщений.
    Сохраняет текстовые сообщения в файловое хранилище.
    """
    try:
        if update.message:
            user = update.effective_user
            chat_id = update.effective_chat.id
            
            # Сохраняем текстовые сообщения
            if update.message.text and not update.message.text.startswith('/'):
                message_data = {
                    'message_id': update.message.message_id,
                    'user_id': user.id,
                    'username': user.username,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'text': update.message.text,
                    'date': update.message.date,
                    'timestamp': update.message.date.timestamp() if update.message.date else datetime.now().timestamp(),
                    'chat_id': chat_id
                }
                
                # Сохраняем в хранилище
                success = message_storage.add_message(chat_id, message_data)
                
                if success:
                    logger.debug(f"Сообщение сохранено: chat_id={chat_id}, user={user.first_name}, text={update.message.text[:50]}...")
                else:
                    logger.error(f"Ошибка сохранения сообщения: chat_id={chat_id}")
            
            # Можете добавить обработку голосовых сообщений, если нужно
            # if update.message.voice:
            #     # Обработка голосовых сообщений
            #     pass
            
    except Exception as e:
        logger.error(f"Ошибка при обработке сообщения: {e}")

async def get_recent_messages_from_storage(chat_id: int, limit: int = 15) -> list:
    """
    Получение последних сообщений из файлового хранилища
    
    Args:
        chat_id: ID чата
        limit: Максимальное количество сообщений
        
    Returns:
        Список сообщений в формате для AI обработки
    """
    try:
        # Получаем сообщения из хранилища
        stored_messages = message_storage.get_recent_messages(chat_id, limit)
        
        # Преобразуем в формат для AI обработки
        messages = []
        for msg in stored_messages:
            messages.append({
                'text': msg.get('text', ''),
                'from': {
                    'first_name': msg.get('first_name', 'Пользователь'),
                    'id': msg.get('user_id')
                },
                'date': msg.get('date'),
                'message_id': msg.get('message_id'),
                'timestamp': msg.get('timestamp')
            })
        
        logger.info(f"Получено {len(messages)} сообщений из хранилища для чата {chat_id}")
        return messages
        
    except Exception as e:
        logger.error(f"Ошибка при получении сообщений из хранилища: {e}")
        return []

def escape_markdown_simple(text: str) -> str:
    """Простое экранирование для обычного Markdown в Telegram"""
    if not text:
        return text
    
    # Для обычного Markdown нужно экранировать только _, *, `, [
    escape_chars = r'_*`['
    result = []
    
    for char in text:
        if char in escape_chars:
            result.append('\\' + char)
        else:
            result.append(char)
    
    return ''.join(result)

@command_handler
async def summarize(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /summarize"""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    logger.info(f"Команда /summarize от пользователя {user.id} в чате {chat_id}")
    
    # Отправка сообщения о начале обработки
    processing_message = await update.message.reply_text("⏳ Получаю историю сообщений...")
    
    try:
        # Получение количества сообщений для анализа
        messages_count = DEFAULT_MESSAGES_COUNT
        if context.args and context.args[0].isdigit():
            messages_count = min(int(context.args[0]), MAX_MESSAGES_COUNT)
        
        logger.info(f"Запрошено {messages_count} сообщений для суммаризации")
        
        # Получаем сообщения из файлового хранилища
        messages = await get_recent_messages_from_storage(chat_id, messages_count)
        
        if not messages:
            logger.warning(f"Не найдено сообщений в хранилище для чата {chat_id}")
            await processing_message.edit_text(
                "Не удалось найти сохраненные сообщения в этом чате.\n\n"
                "Возможные причины:\n"
                "1. В чате действительно нет сохраненных сообщений\n"
                "2. Бот был добавлен недавно и еще не успел сохранить сообщения\n"
                "3. Сообщения были удалены\n\n"
                "Решение:\n"
                "1. Подождите пока в чате появятся новые сообщения\n"
                "2. Убедитесь, что бот имеет права на чтение сообщений\n"
                "3. Отправьте несколько текстовых сообщений в чат"
            )
            return
        
        logger.info(f"Получено {len(messages)} сообщений для суммаризации")
        
        await processing_message.edit_text(f"⏳ Анализирую и очищаю {len(messages)} сообщений...")
        
        # Получение резюме от AI (через ai_service из bot_data)
        ai_service = context.application.bot_data.get('ai_service')
        if ai_service is None:
            # Если ai_service нет в bot_data, создаем новый
            ai_service = AIService()
            await ai_service.initialize()
            context.application.bot_data['ai_service'] = ai_service
        
        summary = await ai_service.summarize_text(messages)
        
        # Экранируем для обычного Markdown
        escaped_summary = escape_markdown_simple(summary)
        
        # Отправка резюме пользователю
        await processing_message.edit_text(
            f"💬 Резюме обсуждения ({len(messages)} сообщений):\n\n{escaped_summary}",
            parse_mode=ParseMode.MARKDOWN
        )
        
        logger.info(f"Суммаризация завершена успешно для чата {chat_id}")
    
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /summarize: {e}", exc_info=True)
        error_msg = escape_markdown_simple(f"Произошла ошибка при создании резюме: {str(e)[:100]}\n\nПожалуйста, проверьте права бота в чате.")
        await processing_message.edit_text(
            error_msg,
            parse_mode=ParseMode.MARKDOWN
        )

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
        
        # Получаем сообщения из файлового хранилища
        messages = await get_recent_messages_from_storage(chat_id, messages_count)
        
        if not messages:
            await processing_message.edit_text("В чате нет сохраненных текстовых сообщений для анализа.")
            return
        
        await processing_message.edit_text(f"⏳ Анализирую темы в {len(messages)} сообщениях...")
        
        # Получение анализа тем от AI
        ai_service = context.application.bot_data.get('ai_service')
        if ai_service is None:
            ai_service = AIService()
            await ai_service.initialize()
            context.application.bot_data['ai_service'] = ai_service
        
        topics_analysis = await ai_service.analyze_topics(messages)
        
        # Экранируем для обычного Markdown
        escaped_analysis = escape_markdown_simple(topics_analysis)
        
        # Отправка результата пользователю
        await processing_message.edit_text(
            f"📊 Анализ тем обсуждения ({len(messages)} сообщений):\n\n{escaped_analysis}",
            parse_mode=ParseMode.MARKDOWN
        )
    
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /topics: {e}")
        error_msg = escape_markdown_simple("Произошла ошибка при анализе тем. Пожалуйста, попробуйте позже.")
        await processing_message.edit_text(
            error_msg,
            parse_mode=ParseMode.MARKDOWN
        )
        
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
                    "/export json 30 - экспорт 30 сообщений в JSON",
                    parse_mode=ParseMode.MARKDOWN
                )
                return
        
        # Получение количества сообщений
        messages_count = DEFAULT_MESSAGES_COUNT
        if len(context.args) > 1 and context.args[1].isdigit():
            messages_count = min(int(context.args[1]), MAX_MESSAGES_COUNT)
        
        # Получаем сообщения из файлового хранилища
        messages = await get_recent_messages_from_storage(chat_id, messages_count)
        
        if not messages:
            await processing_message.edit_text("В чате нет сохраненных текстовых сообщений для экспорта.")
            return
        
        await processing_message.edit_text(f"⏳ Подготавливаю экспорт {len(messages)} сообщений...")
        
        # Экспорт данных
        ai_service = context.application.bot_data.get('ai_service')
        if ai_service is None:
            ai_service = AIService()
            await ai_service.initialize()
            context.application.bot_data['ai_service'] = ai_service
        
        export_data = await ai_service.export_chat_data(messages, format_type)
        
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
                escaped_chunk = escape_markdown_simple(chunk)
                await update.message.reply_text(
                    f"Часть {i}/{len(chunks)}:\n\n{escaped_chunk}",
                    parse_mode=ParseMode.MARKDOWN
                )
            
            await processing_message.delete()
        else:
            # Отправка текстом
            format_names = {
                "text": "текстовом формате",
                "json": "формате JSON",
                "summary": "виде краткого резюме"
            }
            
            escaped_data = escape_markdown_simple(export_data)
            
            await processing_message.edit_text(
                f"📤 Экспорт {len(messages)} сообщений в {format_names.get(format_type, 'текстовом формате')}:\n\n{escaped_data}",
                parse_mode=ParseMode.MARKDOWN
            )
    
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /export: {e}")
        error_msg = escape_markdown_simple("Произошла ошибка при экспорте данных. Пожалуйста, попробуйте позже.")
        await processing_message.edit_text(
            error_msg,
            parse_mode=ParseMode.MARKDOWN
        )
        
        # Уведомление администратора о проблеме
        error_message = f"Ошибка при выполнении команды /export:\n{str(e)}\nПользователь: {user.full_name} (ID: {user.id})\nЧат ID: {chat_id}"
        await NotificationManager.notify_admin(error_message, level="ERROR")

@command_handler
async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /stats для отображения статистики"""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    try:
        # Получаем статистику хранилища
        stats_data = message_storage.get_statistics()
        
        # Получаем статистику для текущего чата
        chat_messages = message_storage.load_messages(chat_id)
        chat_message_count = len(chat_messages)
        
        # Формируем сообщение
        stats_message = (
            f"📊 *Статистика сохраненных сообщений*\n\n"
            f"*Общая статистика:*\n"
            f"• Всего чатов: {stats_data['total_chats']}\n"
            f"• Всего сообщений: {stats_data['total_messages']}\n"
            f"• Директория: `{stats_data['storage_dir']}`\n\n"
            f"*Статистика текущего чата (ID: {chat_id}):*\n"
            f"• Сообщений сохранено: {chat_message_count}\n"
        )
        
        # Добавляем информацию о последних сообщениях
        if chat_messages:
            latest_message = chat_messages[-1]
            if isinstance(latest_message.get('date'), str):
                date_str = latest_message['date']
            elif latest_message.get('timestamp'):
                date_str = datetime.fromtimestamp(latest_message['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
            else:
                date_str = "Неизвестно"
            
            stats_message += f"• Последнее сообщение: {date_str}\n"
        
        await update.message.reply_text(
            stats_message,
            parse_mode=ParseMode.MARKDOWN
        )
        
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /stats: {e}")
        await update.message.reply_text("Произошла ошибка при получении статистики. Пожалуйста, попробуйте позже.")

@command_handler
async def clear_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /clear_history для очистки истории чата"""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    try:
        # Подтверждение очистки
        if context.args and context.args[0].lower() == 'confirm':
            # Очищаем историю
            success = message_storage.clear_chat_history(chat_id)
            
            if success:
                await update.message.reply_text(
                    f"✅ История чата очищена.\n"
                    f"Все сообщения для чата ID: {chat_id} были удалены из хранилища."
                )
            else:
                await update.message.reply_text("❌ Не удалось очистить историю чата.")
        else:
            # Запрос подтверждения
            await update.message.reply_text(
                f"⚠️ *ВНИМАНИЕ: Очистка истории чата*\n\n"
                f"Вы собираетесь удалить все сохраненные сообщения для этого чата.\n"
                f"Это действие необратимо!\n\n"
                f"Для подтверждения используйте команду:\n"
                f"`/clear_history confirm`\n\n"
                f"Чат ID: {chat_id}",
                parse_mode=ParseMode.MARKDOWN
            )
        
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /clear_history: {e}")
        await update.message.reply_text("Произошла ошибка при очистке истории. Пожалуйста, попробуйте позже.")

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

async def main_async():
    """Асинхронная основная функция"""
    try:
        # Проверка конфигурации
        if not TELEGRAM_TOKEN:
            print("❌ Ошибка: TELEGRAM_TOKEN не задан в файле sumBot.conf")
            print("Создайте файл sumBot.conf в корне проекта или папке frontend")
            print("Пример содержимого:")
            print("TELEGRAM_TOKEN=ваш_токен_телеграм_бота")
            print("OPENROUTER_API_KEY=ваш_ключ_api_openrouter")
            return
        
        print("✅ Конфигурация загружена успешно")
        
        # Создаем и инициализируем AIService
        ai_service = AIService()
        await ai_service.initialize()
        
        # Создание приложения
        application = Application.builder().token(TELEGRAM_TOKEN).build()
        application.bot_data['ai_service'] = ai_service  # <-- ИЗМЕНЕНИЕ ЗДЕСЬ
        
        # Добавление обработчиков команд
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("summarize", summarize))
        application.add_handler(CommandHandler("stats", stats))
        application.add_handler(CommandHandler("clear_history", clear_history))
        application.add_handler(CommandHandler("test_notification", test_notification))
        application.add_handler(CommandHandler("topics", topics))
        application.add_handler(CommandHandler("export", export_chat))
        
        # Добавляем обработчик всех сообщений для сохранения
        application.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, handle_message))
        
        # Добавление обработчика ошибок
        application.add_error_handler(error_handler)
        
        # Логирование запуска бота
        logger.info("AI Summary Bot запущен")
        print("✅ AI Summary Bot запущен успешно!")
        
        # Выводим информацию о хранилище
        storage_stats = message_storage.get_statistics()
        print(f"📁 Хранилище сообщений: {storage_stats['storage_dir']}")
        print(f"📊 Сохранено чатов: {storage_stats['total_chats']}")
        print(f"💾 Сохранено сообщений: {storage_stats['total_messages']}")
        
        # Уведомление администратора
        if ADMIN_CHAT_ID:
            try:
                await NotificationManager.notify_admin(
                    message="AI Summary Bot был запущен",
                    subject="Запуск бота",
                    level="INFO",
                    include_traceback=False
                )
                print(f"👤 Уведомления администратора включены (Chat ID: {ADMIN_CHAT_ID})")
            except Exception as e:
                print(f"⚠️  Не удалось отправить уведомление о запуске: {e}")
        
        print(f"📝 Логирование в: {LOG_PATH}")
        print(f"💾 Сообщения сохраняются в: chats_data/")
        print("\n🔄 Бот запущен. Нажмите Ctrl+C для остановки\n")
        
        # Запуск бота
        await application.run_polling()
        
    except KeyboardInterrupt:
        print("\n\n🛑 Бот остановлен пользователем")
        logger.info("Бот остановлен пользователем")
    except Exception as e:
        print(f"❌ Критическая ошибка: {e}")
        traceback.print_exc()
        logger.critical(f"Ошибка при запуске бота: {e}")

def main():
    """Минимальная версия запуска"""
    try:
        if not TELEGRAM_TOKEN:
            print("❌ Ошибка: TELEGRAM_TOKEN не задан")
            return
        
        # Инициализируем ai_service
        from ai_service import AIService
        import asyncio
        
        ai_service = AIService()
        asyncio.run(ai_service.initialize())
        
        # Просто запускаем бота
        application = Application.builder().token(TELEGRAM_TOKEN).build()
        application.bot_data['ai_service'] = ai_service  # <-- ИЗМЕНЕНИЕ ЗДЕСЬ
        
        # Добавляем обработчики команд
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("summarize", summarize))
        application.add_handler(CommandHandler("stats", stats))
        application.add_handler(CommandHandler("clear_history", clear_history))
        application.add_handler(CommandHandler("topics", topics))
        application.add_handler(CommandHandler("export", export_chat))
        
        # Добавляем обработчик всех сообщений для сохранения
        application.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, handle_message))
        
        print("✅ Бот запускается...")
        application.run_polling()
        
    except KeyboardInterrupt:
        print("\n🛑 Бот остановлен")
    except Exception as e:
        print(f"❌ Ошибка: {e}")

if __name__ == "__main__":
    main()