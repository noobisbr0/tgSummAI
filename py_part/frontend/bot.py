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
                "Произошла ошибка при выполнении команды. Пожалуйста, попробуйте позже.",
                parse_mode=ParseMode.HTML
            )
            
            # Уведомление администратора
            error_message = f"Ошибка при выполнении команды /{command_name}:\n{str(e)}\nПользователь: {user.full_name} (ID: {user.id})\nЧат ID: {chat_id}"
            await NotificationManager.notify_admin(error_message, level="ERROR")
            
    return wrapper

def escape_html_simple(text: str) -> str:
    """
    Простое экранирование HTML символов
    
    Args:
        text: Текст для экранирования
        
    Returns:
        Экранированный текст
    """
    if not text:
        return text
    
    # Заменяем только опасные символы, оставляя наши теги
    # Временная замена наших тегов
    temp_tags = {
        '<b>': '__B_OPEN__',
        '</b>': '__B_CLOSE__',
        '<i>': '__I_OPEN__',
        '</i>': '__I_CLOSE__',
        '<u>': '__U_OPEN__',
        '</u>': '__U_CLOSE__',
        '<s>': '__S_OPEN__',
        '</s>': '__S_CLOSE__',
        '<code>': '__CODE_OPEN__',
        '</code>': '__CODE_CLOSE__',
        '<pre>': '__PRE_OPEN__',
        '</pre>': '__PRE_CLOSE__'
    }
    
    # Сохраняем наши теги
    for tag, temp in temp_tags.items():
        text = text.replace(tag, temp)
    
    # Экранируем HTML символы
    result = []
    for char in text:
        if char == '&':
            result.append('&amp;')
        elif char == '<':
            result.append('&lt;')
        elif char == '>':
            result.append('&gt;')
        elif char == '"':
            result.append('&quot;')
        elif char == "'":
            result.append('&#39;')
        else:
            result.append(char)
    
    text = ''.join(result)
    
    # Восстанавливаем наши теги
    for temp, tag in temp_tags.items():
        text = text.replace(temp, tag)
    
    # Исправляем двойное экранирование
    text = text.replace('&amp;amp;', '&amp;')
    
    return text

def clean_telegram_html(text: str) -> str:
    """
    Очистка HTML для Telegram - убирает вложенные теги
    
    Args:
        text: Текст с HTML
        
    Returns:
        Очищенный HTML текст
    """
    if not text:
        return text
    
    # Убираем экранирование если есть
    text = text.replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')
    
    # Убираем вложенные теги
    tags = ['b', 'i', 'u', 's', 'code', 'pre']
    
    for tag in tags:
        open_tag = f'<{tag}>'
        close_tag = f'</{tag}>'
        
        # Если есть вложенность
        open_count = text.count(open_tag)
        if open_count > 1:
            # Находим первый открывающий и последний закрывающий
            first_open = text.find(open_tag)
            last_close = text.rfind(close_tag)
            
            if first_open != -1 and last_close != -1:
                # Извлекаем содержимое между первым и последним тегом
                content = text[first_open + len(open_tag):last_close]
                # Убираем все внутренние теги этого типа
                content = content.replace(open_tag, '').replace(close_tag, '')
                # Собираем обратно
                text = text[:first_open] + f'<{tag}>{content}</{tag}>' + text[last_close + len(close_tag):]
    
    return text

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start с HTML форматированием"""
    user = update.effective_user
    
    html_welcome = (
        f"<b>Привет, {escape_html_simple(user.first_name)}!</b> Я бот для создания кратких резюме обсуждений в Telegram.\n\n"
        "<b>Доступные команды:</b>\n"
        "• <code>/summarize [количество]</code> - Получить резюме последних сообщений\n"
        "• <code>/topics [количество]</code> - Анализ основных тем обсуждения\n"
        "• <code>/export &lt;формат&gt; [количество]</code> - Экспорт данных чата\n"
        "• <code>/stats</code> - Статистика сохраненных сообщений\n"
        "• <code>/clear_history</code> - Очистить историю сообщений\n\n"
        "<b>Доступные форматы для экспорта:</b> text, json, summary\n\n"
        "<b>Примеры использования:</b>\n"
        "• <code>/summarize 20</code> - суммаризация 20 сообщений\n"
        "• <code>/export json 30</code> - экспорт 30 сообщений в JSON\n"
        "• <code>/export summary</code> - экспорт в виде резюме\n\n"
        "<i>Бот использует HTML форматирование для лучшей читаемости результатов.</i>"
    )
    
    await update.message.reply_text(
        html_welcome,
        parse_mode=ParseMode.HTML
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

@command_handler
async def summarize(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /summarize с HTML выводом"""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    logger.info(f"Команда /summarize от пользователя {user.id} в чате {chat_id}")
    
    # Отправка сообщения о начале обработки
    processing_message = await update.message.reply_text(
        "⏳ <b>Получаю историю сообщений...</b>",
        parse_mode=ParseMode.HTML
    )
    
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
                "<b>⚠️ Не найдено сохраненных сообщений</b>\n\n"
                "<i>Возможные причины:</i>\n"
                "• В чате нет сохраненных сообщений\n"
                "• Бот был добавлен недавно\n"
                "• Сообщения были удалены\n\n"
                "<i>Решение: отправьте несколько текстовых сообщений в чат</i>",
                parse_mode=ParseMode.HTML
            )
            return
        
        logger.info(f"Получено {len(messages)} сообщений для суммаризации")
        
        await processing_message.edit_text(
            f"⏳ <b>Анализирую и очищаю {len(messages)} сообщений...</b>",
            parse_mode=ParseMode.HTML
        )
        
        # Получение резюме от AI (через ai_service из bot_data)
        ai_service = context.application.bot_data.get('ai_service')
        if ai_service is None:
            # Если ai_service нет в bot_data, создаем новый
            ai_service = AIService()
            await ai_service.initialize()
            context.application.bot_data['ai_service'] = ai_service
        
        summary = await ai_service.summarize_text(messages)
        
        # Дополнительная очистка HTML перед отправкой
        cleaned_summary = clean_telegram_html(summary)
        
        # Отправка резюме пользователю с HTML парсингом
        await processing_message.edit_text(
            f"<b>💬 Резюме обсуждения ({len(messages)} сообщений):</b>\n\n{cleaned_summary}",
            parse_mode=ParseMode.HTML
        )
        
        logger.info(f"Суммаризация завершена успешно для чата {chat_id}")
    
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /summarize: {e}", exc_info=True)
        error_msg = escape_html_simple(f"Произошла ошибка при создании резюме: {str(e)[:100]}")
        await processing_message.edit_text(
            f"<b>❌ Ошибка</b>\n\n{error_msg}\n\n<i>Пожалуйста, проверьте права бота в чате.</i>",
            parse_mode=ParseMode.HTML
        )
        
@command_handler
async def topics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /topics для анализа основных тем обсуждения"""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    # Отправка сообщения о начале обработки
    processing_message = await update.message.reply_text(
        "⏳ <b>Получаю историю сообщений для анализа...</b>",
        parse_mode=ParseMode.HTML
    )
    
    try:
        # Получение количества сообщений для анализа
        messages_count = DEFAULT_MESSAGES_COUNT
        if context.args and context.args[0].isdigit():
            messages_count = min(int(context.args[0]), MAX_MESSAGES_COUNT)
        
        # Получаем сообщения из файлового хранилища
        messages = await get_recent_messages_from_storage(chat_id, messages_count)
        
        if not messages:
            await processing_message.edit_text(
                "<b>⚠️ Нет сохраненных сообщений</b>\n\n"
                "<i>В чате нет текстовых сообщений для анализа тем.</i>",
                parse_mode=ParseMode.HTML
            )
            return
        
        await processing_message.edit_text(
            f"⏳ <b>Анализирую темы в {len(messages)} сообщениях...</b>",
            parse_mode=ParseMode.HTML
        )
        
        # Получение анализа тем от AI
        ai_service = context.application.bot_data.get('ai_service')
        if ai_service is None:
            ai_service = AIService()
            await ai_service.initialize()
            context.application.bot_data['ai_service'] = ai_service
        
        topics_analysis = await ai_service.analyze_topics(messages)
        
        # Отправка результата пользователю с HTML парсингом
        await processing_message.edit_text(
            f"<b>📊 Анализ тем обсуждения ({len(messages)} сообщений):</b>\n\n{topics_analysis}",
            parse_mode=ParseMode.HTML
        )
    
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /topics: {e}")
        
        # Уведомление администратора о проблеме
        error_message = f"Ошибка при выполнении команды /topics:\n{str(e)}\nПользователь: {user.full_name} (ID: {user.id})\nЧат ID: {chat_id}"
        await NotificationManager.notify_admin(error_message, level="ERROR")

@command_handler
async def export_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /export для экспорта данных чата в файлы"""
    user = update.effective_user
    chat_id = update.effective_chat.id
    
    # Отправка сообщения о начале обработки
    processing_message = await update.message.reply_text(
        "⏳ <b>Получаю историю сообщений для экспорта...</b>",
        parse_mode=ParseMode.HTML
    )
    
    try:
        # Проверка аргументов
        if not context.args:
            await processing_message.edit_text(
                "<b>📁 Экспорт данных чата</b>\n\n"
                "<b>Использование:</b>\n"
                "<code>/export text [количество]</code> - экспорт в текстовый файл (.txt)\n"
                "<code>/export json [количество]</code> - экспорт в JSON файл (.json)\n"
                "<code>/export summary [количество]</code> - экспорт резюме в текстовый файл\n\n"
                "<b>Примеры:</b>\n"
                "<code>/export text 50</code> - 50 сообщений в txt\n"
                "<code>/export json</code> - все сообщения в json\n"
                "<code>/export summary 30</code> - резюме 30 сообщений в txt",
                parse_mode=ParseMode.HTML
            )
            return
        
        # Получение формата экспорта
        format_type = context.args[0].lower()
        if format_type not in ["text", "json", "summary"]:
            await processing_message.edit_text(
                "<b>⚠️ Неподдерживаемый формат</b>\n\n"
                "<b>Доступные форматы:</b>\n"
                "• <code>text</code> - экспорт в текстовый файл (.txt)\n"
                "• <code>json</code> - экспорт в JSON файл (.json)\n"
                "• <code>summary</code> - экспорт резюме в текстовый файл\n\n"
                "<b>Примеры:</b>\n"
                "<code>/export text 50</code>\n"
                "<code>/export json</code>\n"
                "<code>/export summary 30</code>",
                parse_mode=ParseMode.HTML
            )
            return
        
        # Получение количества сообщений
        messages_count = DEFAULT_MESSAGES_COUNT
        if len(context.args) > 1 and context.args[1].isdigit():
            messages_count = min(int(context.args[1]), MAX_MESSAGES_COUNT)
        
        # Получаем сообщения из файлового хранилища
        messages = await get_recent_messages_from_storage(chat_id, messages_count)
        
        if not messages:
            await processing_message.edit_text(
                "<b>⚠️ Нет сообщений для экспорта</b>\n\n"
                "<i>В чате нет сохраненных текстовых сообщений.</i>",
                parse_mode=ParseMode.HTML
            )
            return
        
        await processing_message.edit_text(
            f"⏳ <b>Подготавливаю экспорт {len(messages)} сообщений...</b>",
            parse_mode=ParseMode.HTML
        )
        
        # Получаем ai_service
        ai_service = context.application.bot_data.get('ai_service')
        if ai_service is None:
            ai_service = AIService()
            await ai_service.initialize()
            context.application.bot_data['ai_service'] = ai_service
        
        # Создаем временный файл с нужным расширением
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        if format_type == "json":
            # Получаем данные в формате JSON
            data = await ai_service.export_chat_data(messages, "json", return_raw=True)
            file_extension = ".json"
            filename = f"chat_export_{chat_id}_{timestamp}.json"
            mime_type = "application/json"
        elif format_type == "summary":
            # Получаем резюме
            data = await ai_service.export_chat_data(messages, "summary", return_raw=True)
            file_extension = ".txt"
            filename = f"chat_summary_{chat_id}_{timestamp}.txt"
            mime_type = "text/plain"
        else:  # text
            # Получаем текстовый экспорт
            data = await ai_service.export_chat_data(messages, "text", return_raw=True)
            file_extension = ".txt"
            filename = f"chat_messages_{chat_id}_{timestamp}.txt"
            mime_type = "text/plain"
        
        # Сохраняем во временный файл
        with tempfile.NamedTemporaryFile(mode="w", suffix=file_extension, 
                                        encoding="utf-8", delete=False) as temp_file:
            temp_file.write(data)
            temp_file_path = temp_file.name
        
        try:
            # Превью для пользователя
            preview = await ai_service.export_chat_data(messages, format_type, return_raw=False)
            
            # Отправляем файл с превью
            with open(temp_file_path, "rb") as file:
                if format_type == "json":
                    caption = (
                        f"📁 <b>Экспорт JSON</b>\n\n"
                        f"• Сообщений: <code>{len(messages)}</code>\n"
                        f"• Размер: <code>{len(data) / 1024:.1f} KB</code>\n"
                        f"• Чат ID: <code>{chat_id}</code>\n\n"
                        f"<i>Файл содержит полные данные с метаданными очистки.</i>"
                    )
                elif format_type == "summary":
                    caption = (
                        f"📋 <b>Резюме чата</b>\n\n"
                        f"• Сообщений проанализировано: <code>{len(messages)}</code>\n"
                        f"• Размер: <code>{len(data) / 1024:.1f} KB</code>\n"
                        f"• Чат ID: <code>{chat_id}</code>\n\n"
                        f"<i>Файл содержит краткое резюме обсуждения.</i>"
                    )
                else:  # text
                    caption = (
                        f"📝 <b>Текстовый экспорт</b>\n\n"
                        f"• Сообщений: <code>{len(messages)}</code>\n"
                        f"• Размер: <code>{len(data) / 1024:.1f} KB</code>\n"
                        f"• Чат ID: <code>{chat_id}</code>\n\n"
                        f"<i>Файл содержит полный текст сообщений.</i>"
                    )
                
                # Отправляем файл
                await update.message.reply_document(
                    document=file,
                    filename=filename,
                    caption=caption,
                    parse_mode=ParseMode.HTML
                )
            
            # Удаляем сообщение о обработке
            await processing_message.delete()
            
            # Логируем успешный экспорт
            logger.info(f"Экспорт {format_type} выполнен для чата {chat_id}: {len(messages)} сообщений, {len(data)} байт")
            
        finally:
            # Удаляем временный файл
            try:
                os.remove(temp_file_path)
            except Exception as e:
                logger.warning(f"Не удалось удалить временный файл {temp_file_path}: {e}")
    
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /export: {e}", exc_info=True)
        
        try:
            error_msg = escape_html_simple(f"Произошла ошибка при экспорте: {str(e)[:200]}")
            await processing_message.edit_text(
                f"<b>❌ Ошибка экспорта</b>\n\n{error_msg}",
                parse_mode=ParseMode.HTML
            )
        except:
            await update.message.reply_text(
                f"<b>❌ Ошибка при экспорте</b>\n\n<i>Попробуйте позже.</i>",
                parse_mode=ParseMode.HTML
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
        
        # Формируем HTML сообщение
        stats_message = (
            f"<b>📊 Статистика сохраненных сообщений</b>\n\n"
            f"<b>Общая статистика:</b>\n"
            f"• Всего чатов: <code>{stats_data['total_chats']}</code>\n"
            f"• Всего сообщений: <code>{stats_data['total_messages']}</code>\n"
            f"• Директория: <code>{stats_data['storage_dir']}</code>\n\n"
            f"<b>Статистика текущего чата (ID: {chat_id}):</b>\n"
            f"• Сообщений сохранено: <code>{chat_message_count}</code>\n"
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
            
            stats_message += f"• Последнее сообщение: <code>{date_str}</code>\n"
        
        await update.message.reply_text(
            stats_message,
            parse_mode=ParseMode.HTML
        )
        
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /stats: {e}")
        await update.message.reply_text(
            "<b>❌ Ошибка</b>\n\n<i>Произошла ошибка при получении статистики.</i>",
            parse_mode=ParseMode.HTML
        )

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
                    f"✅ <b>История чата очищена</b>\n\n"
                    f"Все сообщения для чата ID: <code>{chat_id}</code> были удалены из хранилища.",
                    parse_mode=ParseMode.HTML
                )
            else:
                await update.message.reply_text(
                    "❌ <b>Не удалось очистить историю чата</b>",
                    parse_mode=ParseMode.HTML
                )
        else:
            # Запрос подтверждения
            await update.message.reply_text(
                f"⚠️ <b>ВНИМАНИЕ: Очистка истории чата</b>\n\n"
                f"Вы собираетесь удалить <b>все сохраненные сообщения</b> для этого чата.\n\n"
                f"<b>Это действие необратимо!</b>\n\n"
                f"Для подтверждения используйте команду:\n"
                f"<code>/clear_history confirm</code>\n\n"
                f"Чат ID: <code>{chat_id}</code>",
                parse_mode=ParseMode.HTML
            )
        
    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /clear_history: {e}")
        await update.message.reply_text(
            "<b>❌ Ошибка</b>\n\n<i>Произошла ошибка при очистке истории.</i>",
            parse_mode=ParseMode.HTML
        )

@command_handler
async def test_notification(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Тестирование системы уведомлений администратора"""
    user = update.effective_user
    
    # Проверка, настроены ли уведомления администратора
    if not ADMIN_CHAT_ID:
        await update.message.reply_text(
            "❌ <b>Настройки администратора не заданы</b>\n\n"
            "<i>Для использования системы уведомлений необходимо настроить "
            "ADMIN_CHAT_ID в файле sumBot.conf</i>",
            parse_mode=ParseMode.HTML
        )
        return
    
    # Проверка, является ли пользователь администратором
    if ADMIN_CHAT_ID and str(user.id) != ADMIN_CHAT_ID:
        await update.message.reply_text(
            "<b>⚠️ Доступ запрещен</b>\n\n"
            "<i>У вас нет прав для выполнения этой команды.</i>",
            parse_mode=ParseMode.HTML
        )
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
        await update.message.reply_text(
            "✅ <b>Тестовое уведомление успешно отправлено администратору</b>",
            parse_mode=ParseMode.HTML
        )
    else:
        await update.message.reply_text(
            "❌ <b>Не удалось отправить тестовое уведомление</b>\n\n"
            "<i>Проверьте настройки и логи.</i>",
            parse_mode=ParseMode.HTML
        )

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
            "<b>⚠️ Произошла ошибка</b>\n\n"
            "<i>Администратор уведомлен о проблеме.</i>",
            parse_mode=ParseMode.HTML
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
        application.bot_data['ai_service'] = ai_service
        
        # Добавление обработчиков команд
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("summarize", summarize))
        # Добавьте остальные обработчики команд здесь
        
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
        print(f"📄 Используется HTML форматирование в ответах")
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
        
        # Создаем приложение
        application = Application.builder().token(TELEGRAM_TOKEN).build()
        application.bot_data['ai_service'] = ai_service
        
        # ДОБАВЬТЕ ВСЕ ОБРАБОТЧИКИ КОМАНД:
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("summarize", summarize))
        application.add_handler(CommandHandler("topics", topics))
        application.add_handler(CommandHandler("export", export_chat))
        application.add_handler(CommandHandler("stats", stats))
        application.add_handler(CommandHandler("clear_history", clear_history))
        application.add_handler(CommandHandler("test_notification", test_notification))
        
        # Добавляем обработчик всех сообщений для сохранения
        application.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, handle_message))
        
        print("✅ Бот запускается с полным набором команд...")
        application.run_polling()
        
    except KeyboardInterrupt:
        print("\n🛑 Бот остановлен")
    except Exception as e:
        print(f"❌ Ошибка: {e}")      
if __name__ == "__main__":
    main()

