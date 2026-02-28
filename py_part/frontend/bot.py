from user_data_manager import UserDataManager
from message_storage import MessageStorage
from state_manager import StateManager
from notifications import NotificationManager
from error_handler import ErrorHandler
from ai_service import AIService, HtmlCleaner
import os
import logging
import asyncio
import traceback
import tempfile
from datetime import datetime
from telegram import Update, Bot, Message
from telegram.ext import Application, CommandHandler
from telegram.ext import ContextTypes, MessageHandler, filters
from telegram.error import TelegramError, BadRequest
from telegram.constants import ParseMode
import sys
import os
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

sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

# Константы
BOT_USERNAME_FALLBACK = "SecureSumBot"

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    filename=LOG_PATH
)
logger = logging.getLogger(__name__)

# Инициализация менеджеров и сервисов
state_manager = StateManager()
message_storage = MessageStorage()
user_data_manager = UserDataManager()
html_cleaner = HtmlCleaner()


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

            await update.message.reply_text(
                ("Произошла ошибка при выполнении"
                 " команды. Пожалуйста, попробуйте позже."),
                parse_mode=ParseMode.HTML
            )

            error_message = (f"Ошибка при выполнении команды "
                             f"/{command_name}:\n{str(e)}\n"
                             f"Пользователь: {user.full_name} "
                             f"(ID: {user.id})\nЧат ID: {chat_id}")
            await NotificationManager.notify_admin(error_message,
                                                   level="ERROR")

    return wrapper


def send_to_private_chat(func):
    """Декоратор для отправки результатов
    команд в личные сообщения пользователя"""
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        chat = update.effective_chat

        try:
            # Проверяем, есть ли у пользователя приватный чат с ботом
            user_chat_id = user_data_manager.get_user_chat_id(user.id)

            if user_chat_id is None:
                # Пользователь не инициализирован, просим отправить /start в ЛС
                if chat.type == "private":
                    # Это уже приватный чат, добавляем пользователя
                    user_data_manager.add_user(user.id, chat.id)
                    user_chat_id = chat.id
                else:
                    # Просим отправить /start в личные сообщения
                    await update.message.reply_text(
                        f"👋 <b>Привет, "
                        f"{html_cleaner.escape_html(user.first_name)}!</b>\n\n"
                        f"Чтобы использовать команды бота, сначала "
                        f"нужно добавить меня в личные сообщения.\n\n"
                        f"<b>Что сделать:</b>\n"
                        f"1. Перейдите в диалог со мной: @{
                            context.bot.username}\n"
                        f"2. Отправьте команду "
                        f"<code>/start</code>\n"
                        f"3. После этого вы сможете "
                        f"использовать команды в этом чате\n\n"
                        f"<i>Я буду отправлять результаты "
                        f"выполнения команд в наши личные сообщения.</i>",
                        parse_mode=ParseMode.HTML
                    )
                    return

            # Сохраняем оригинальный chat_id для использования в команде
            original_chat_id = chat.id

            try:
                # Выполняем команду
                result = await func(update, context)

                # Если команда вернула результат для отправки в ЛС
                if isinstance(result, dict) and 'private_message' in result:
                    try:
                        # Отправляем результат в личные сообщения
                        await context.bot.send_message(
                            chat_id=user_chat_id,
                            text=result['private_message'],
                            parse_mode=ParseMode.HTML if result.get(
                                'html', False) else None
                        )

                        # Уведомляем в групповом чате, что результат отправлен
                        # в ЛС
                        if chat.type != "private" and result.get(
                                'notify_group', True):
                            await update.message.reply_text(
                                f"✅ <b>Результат отправлен"
                                " в личные сообщения</b>\n\n"
                                f"<i>Проверьте диалог со мной: @{
                                    context.bot.username}</i>",
                                parse_mode=ParseMode.HTML
                            )

                        logger.info(
                            f"Результат команды отправлен в ЛС пользователю {
                                user.id} (chat_id: {user_chat_id})")

                    except Exception as e:
                        logger.error(
                            f"Ошибка при отправке в ЛС пользователю {
                                user.id}: {e}")
                        await update.message.reply_text(
                            f"🤔 <b>Попробовал отправить"
                            " результат вам в личные сообщения</b>\n\n"
                            f"<i>Убедитесь, что вы начали диалог"
                            f" со мной (@{context.bot.username}) и не"
                            " заблокировали меня.</i>",
                            parse_mode=ParseMode.HTML
                        )

                return result

            except Exception as e:
                logger.error(f"Ошибка при выполнении команды: {e}")
                # В случае ошибки пробуем отправить уведомление в ЛС
                try:
                    error_msg = (f"❌ <b>Ошибка при "
                                 f"выполнении команды</b>\n\n{str(e)[:200]}")
                    await context.bot.send_message(
                        chat_id=user_chat_id,
                        text=error_msg,
                        parse_mode=ParseMode.HTML
                    )
                except BaseException:
                    pass
                raise

        except Exception as e:
            logger.error(f"Ошибка в декораторе send_to_private_chat: {e}")
            raise

    return wrapper


async def get_recent_messages_from_storage(
        chat_id: int, limit: int = 15) -> list:
    """
    Получение последних сообщений из файлового хранилища
    в правильном порядке (от новых к старым)

    Args:
        chat_id: ID чата
        limit: Максимальное количество сообщений

    Returns:
        Список сообщений в формате для AI обработки (от новых к старым)
    """
    try:
        # Получаем сообщения из хранилища в обратном порядке
        stored_messages = message_storage.get_recent_messages_reversed(
            chat_id, limit
        )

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

        logger.debug(
            f"Получено {len(messages)} сообщений "
            f"в обратном порядке для чата {chat_id}"
        )
        return messages

    except Exception as e:
        logger.error(f"Ошибка при получении сообщений из хранилища: {e}")
        return []


@command_handler
@send_to_private_chat
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /help с отправкой в личные сообщения"""
    user = update.effective_user
    chat = update.effective_chat

    # Проверяем, зарегистрирован ли пользователь
    user_chat_id = user_data_manager.get_user_chat_id(user.id)
    is_registered = user_chat_id is not None

    if is_registered:
        help_text = (
            f"<b>📘 Справка по командам</b>\n\n"
            f"<b>Доступные команды:</b>\n\n"
            f"• <code>/summarize [количество]</code>\n"
            f"  <i>Получить краткое резюме последних сообщений.</i>\n"
            f"  Пример: <code>/summarize 30</code>\n\n"
            f"• <code>/topics [количество]</code>\n"
            f"  <i>Анализ основных тем обсуждения.</i>\n"
            f"  Пример: <code>/topics 20</code>\n\n"
            f"• <code>/export &lt;формат&gt; [количество]</code>\n"
            f"  <i>Экспорт истории чата в файл.</i>\n"
            f"  Форматы: <code>text</code>, "
            f"<code>json</code>, <code>summary</code>\n"
            f"  Примеры: <code>/export text 50</code>,"
            f" <code>/export summary</code>\n\n"
            f"• <code>/my_info</code>\n"
            f"  <i>Показать информацию о "
            f"вашем аккаунте и статусе регистрации.</i>\n\n"
            f"• <code>/help</code>\n"
            f"  <i>Показать это справочное сообщение.</i>\n\n"
            f"• <code>/web</code>\n"
            f"  <i>Подробнее о команде можно "
            f"узнать <a href='https://clck.ru/3RYtbn'>здесь</a>.</i>\n\n"
            f"<b>📌 Важно:</b>\n"
            f"Результаты команд приходят в <b>личные сообщения</b>.\n"
            f"Если не приходят — убедитесь, "
            f"что вы начали диалог с ботом: @{context.bot.username}"
        )
    else:
        help_text = (
            f"<b>📘 Справка по командам</b>\n\n"
            f"<b>Доступные команды:</b>\n\n"
            f"• <code>/start</code>\n"
            f"  <i>Зарегистрироваться и начать работу с ботом.</i>\n\n"
            f"• <code>/help</code>\n"
            f"  <i>Показать это справочное сообщение.</i>\n\n"
            f"<b>📌 Чтобы использовать остальные команды:</b>\n"
            f"1. Перейдите в личные сообщения: @{context.bot.username}\n"
            f"2. Отправьте <code>/start</code>\n"
            f"3. Вернитесь в этот чат и используйте команды\n\n"
            f"После регистрации вы получите доступ к:\n"
            f"• <code>/summarize</code>\n"
            f"• <code>/topics</code>\n"
            f"• <code>/export</code>\n"
            f"• <code>/my_info</code>\n\n"
            f"Результаты будут приходить в личные сообщения."
        )

    return {
        'private_message': help_text,
        'html': True,
        'notify_group': True
    }


@command_handler
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start с регистрацией пользователя"""
    user = update.effective_user
    chat = update.effective_chat

    # Регистрируем пользователя
    if chat.type == "private":
        user_data_manager.add_user(user.id, chat.id)
        logger.info(
            f"Зарегистрирован пользователь {
                user.id} (chat_id: {
                chat.id})")

        html_welcome = (
            f"<b>Привет, "
            f"{html_cleaner.escape_html(user.first_name)}!</b> 🎉\n\n"
            f"<b>✅ Вы успешно зарегистрированы!</b>\n"
            f"Теперь я буду отправлять результаты команд в этот диалог.\n\n"
            f"<b>Доступные команды:</b>\n"
            "• <code>/summarize [количество]</code> "
            "- Получить резюме последних сообщений\n"
            "• <code>/topics [количество]</code> "
            "- Анализ основных тем обсуждения\n"
            "• <code>/export &lt;формат&gt; "
            "[количество]</code> - Экспорт данных чата\n"
            # "• <code>/stats</code> - Статистика сохраненных сообщений\n"
            # "• <code>/clear_history</code> - Очистить историю сообщений\n"
            "• <code>/my_info</code> - Информация о вашем аккаунте\n\n"
            f"<b>📢 Используйте команды в групповых чатах!</b>\n"
            f"Результаты будут приходить сюда, в личные сообщения.\n\n"
            f"<i>Ваш ID: <code>{user.id}</code></i>"
        )
    else:
        # В групповом чате показываем урезанное сообщение
        user_chat_id = user_data_manager.get_user_chat_id(user.id)

        if user_chat_id:
            html_welcome = (
                f"<b>Привет, "
                f"{html_cleaner.escape_html(user.first_name)}!</b> 👋\n\n"
                f"<b>✅ Вы уже зарегистрированы!</b>\n"
                f"Результаты команд"
                " будут отправляться в ваши личные сообщения.\n\n"
                f"<i>Используйте команды бота в этом чате.</i>"
            )
        else:
            html_welcome = (
                f"<b>Привет, "
                f"{html_cleaner.escape_html(user.first_name)}!</b>\n\n"
                f"<b>📝 Для использования команд бота:</b>\n"
                f"1. Перейдите в диалог со мной: @{context.bot.username}\n"
                f"2. Отправьте <code>/start</code>\n"
                f"3. Вернитесь сюда и используйте команды\n\n"
                f"<i>Результаты будут приходить в личные сообщения.</i>"
            )

    await update.message.reply_text(
        html_welcome,
        parse_mode=ParseMode.HTML
    )


@command_handler
@send_to_private_chat
async def summarize(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /summarize с отправкой в личные сообщения"""
    user = update.effective_user
    chat_id = update.effective_chat.id

    logger.info(
        f"Команда /summarize от пользователя {user.id} в чате {chat_id}")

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
        messages = await get_recent_messages_from_storage(chat_id,
                                                          messages_count)

        if not messages:
            logger.warning(
                f"Не найдено сообщений в хранилище для чата {chat_id}")
            return {
                'private_message': (
                    "<b>⚠️ Не найдено сохраненных сообщений</b>\n\n"
                    "<i>Возможные причины:</i>\n"
                    "• В чате нет сохраненных сообщений\n"
                    "• Бот был добавлен недавно\n"
                    "• Сообщения были удалены\n\n"
                    "<i>Решение: отправьте"
                    " несколько текстовых сообщений в чат</i>"
                ),
                'html': True,
                'notify_group': False
            }

        logger.info(f"Получено {len(messages)} сообщений для суммаризации")

        await processing_message.edit_text(
            f"⏳ <b>Анализирую и очищаю {len(messages)} сообщений...</b>",
            parse_mode=ParseMode.HTML
        )

        # Получение резюме от AI
        ai_service = context.application.bot_data.get('ai_service')
        if ai_service is None:
            ai_service = AIService()
            await ai_service.initialize()
            context.application.bot_data['ai_service'] = ai_service

        summary = await ai_service.summarize_text(messages)

        # Дополнительная очистка HTML перед отправкой
        cleaned_summary = html_cleaner.clean_html_response(summary)

        # Удаляем сообщение о обработке
        await processing_message.delete()

        logger.info(f"Суммаризация завершена успешно для чата {chat_id}")

        # Возвращаем результат для отправки в ЛС
        return {
            'private_message': (
                f"<b>💬 Резюме обсуждения</b>\n"
                f"<i>Чат ID: <code>{chat_id}</code></i>\n"
                f"<i>Сообщений: {len(messages)}</i>\n\n"
                f"{cleaned_summary}"
            ),
            'html': True,
            'notify_group': True
        }

    except Exception as e:
        logger.error(
            f"Ошибка при выполнении команды /summarize: {e}",
            exc_info=True)

        try:
            await processing_message.delete()
        except BaseException:
            pass

        error_msg = html_cleaner.escape_html(
            f"Произошла ошибка при создании резюме: {str(e)[:100]}")
        return {
            'private_message': (
                f"<b>❌ Ошибка при суммаризации</b>\n\n"
                f"{error_msg}\n\n"
                f"<i>Чат ID: <code>{chat_id}</code></i>"
            ),
            'html': True,
            'notify_group': True
        }


@command_handler
@send_to_private_chat
async def topics(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /topics с отправкой в личные сообщения"""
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
        messages = await get_recent_messages_from_storage(chat_id,
                                                          messages_count)

        if not messages:
            return {
                'private_message': (
                    "<b>⚠️ Нет сохраненных сообщений</b>\n\n"
                    "<i>В чате нет текстовых "
                    "сообщений для анализа тем.</i>\n\n"
                    f"<i>Чат ID: <code>{chat_id}</code></i>"
                ),
                'html': True,
                'notify_group': False
            }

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

        # Удаляем сообщение о обработке
        await processing_message.delete()

        # Возвращаем результат для отправки в ЛС
        return {
            'private_message': (
                f"<b>📊 Анализ тем обсуждения</b>\n"
                f"<i>Чат ID: <code>{chat_id}</code></i>\n"
                f"<i>Сообщений: {len(messages)}</i>\n\n"
                f"{topics_analysis}"
            ),
            'html': True,
            'notify_group': True
        }

    except Exception as e:
        logger.error(f"Ошибка при выполнении команды /topics: {e}")

        try:
            await processing_message.delete()
        except BaseException:
            pass

        error_msg = html_cleaner.escape_html(
            f"Произошла ошибка при анализе тем: {str(e)[:100]}")
        return {
            'private_message': (
                f"<b>❌ Ошибка при анализе тем</b>\n\n"
                f"{error_msg}\n\n"
                f"<i>Чат ID: <code>{chat_id}</code></i>"
            ),
            'html': True,
            'notify_group': True
        }


@command_handler
@send_to_private_chat
async def export_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /export с отправкой файлов в личные сообщения"""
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
            await processing_message.delete()
            return {
                'private_message': (
                    "<b>📁 Экспорт данных чата</b>\n\n"
                    "<b>Использование:</b>\n"
                    "<code>/export text [количество]</code> "
                    "- экспорт в текстовый файл (.txt)\n"
                    "<code>/export json [количество]</code> "
                    "- экспорт в JSON файл (.json)\n"
                    "<code>/export summary [количество]</code> "
                    "- экспорт резюме в текстовый файл\n\n"
                    "<b>Примеры:</b>\n"
                    "<code>/export text 50</code> - 50 сообщений в txt\n"
                    "<code>/export json</code> - все сообщения в json\n"
                    "<code>/export summary 30</code>"
                    " - резюме 30 сообщений в txt\n\n"
                    f"<i>Чат ID: <code>{chat_id}</code></i>"
                ),
                'html': True,
                'notify_group': False
            }

        # Получение формата экспорта
        format_type = context.args[0].lower()
        if format_type not in ["text", "json", "summary"]:
            await processing_message.delete()
            return {
                'private_message': (
                    "<b>⚠️ Неподдерживаемый формат</b>\n\n"
                    "<b>Доступные форматы:</b>\n"
                    "• <code>text</code> - экспорт в текстовый файл (.txt)\n"
                    "• <code>json</code> - экспорт в JSON файл (.json)\n"
                    "• <code>summary</code> "
                    "- экспорт резюме в текстовый файл\n\n"
                    "<b>Примеры:</b>\n"
                    "<code>/export text 50</code>\n"
                    "<code>/export json</code>\n"
                    "<code>/export summary 30</code>\n\n"
                    f"<i>Чат ID: <code>{chat_id}</code></i>"
                ),
                'html': True,
                'notify_group': False
            }

        # Получение количества сообщений
        messages_count = DEFAULT_MESSAGES_COUNT
        if len(context.args) > 1 and context.args[1].isdigit():
            messages_count = min(int(context.args[1]), MAX_MESSAGES_COUNT)

        # Получаем сообщения из файлового хранилища
        messages = await get_recent_messages_from_storage(chat_id,
                                                          messages_count)

        if not messages:
            await processing_message.delete()
            return {
                'private_message': (
                    "<b>⚠️ Нет сообщений для экспорта</b>\n\n"
                    "<i>В чате нет сохраненных текстовых сообщений.</i>\n\n"
                    f"<i>Чат ID: <code>{chat_id}</code></i>"
                ),
                'html': True,
                'notify_group': False
            }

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
            data = await ai_service.export_chat_data(messages,
                                                     "json",
                                                     return_raw=True)
            file_extension = ".json"
            filename = f"chat_{chat_id}_export_{timestamp}.json"
            mime_type = "application/json"
        elif format_type == "summary":
            # Получаем резюме
            data = await ai_service.export_chat_data(messages,
                                                     "summary",
                                                     return_raw=True)
            file_extension = ".txt"
            filename = f"chat_{chat_id}_summary_{timestamp}.txt"
            mime_type = "text/plain"
        else:  # text
            # Получаем текстовый экспорт
            data = await ai_service.export_chat_data(messages,
                                                     "text",
                                                     return_raw=True)
            file_extension = ".txt"
            filename = f"chat_{chat_id}_messages_{timestamp}.txt"
            mime_type = "text/plain"

        # Сохраняем во временный файл
        with tempfile.NamedTemporaryFile(mode="w", suffix=file_extension,
                                         encoding="utf-8",
                                         delete=False) as temp_file:
            temp_file.write(data)
            temp_file_path = temp_file.name

        try:
            # Получаем chat_id пользователя для отправки в ЛС
            user_chat_id = user_data_manager.get_user_chat_id(user.id)

            if not user_chat_id:
                raise Exception("Пользователь не зарегистрирован в ЛС")

            # Отправляем файл в личные сообщения
            with open(temp_file_path, "rb") as file:
                if format_type == "json":
                    caption = (
                        f"📁 <b>Экспорт JSON</b>\n\n"
                        f"• Чат ID: <code>{chat_id}</code>\n"
                        f"• Сообщений: <code>{len(messages)}</code>\n"
                        f"• Размер: <code>{len(data) / 1024:.1f} KB</code>\n\n"
                        f"<i>Файл содержит полные "
                        "данные с метаданными очистки.</i>"
                    )
                elif format_type == "summary":
                    caption = (
                        f"📋 <b>Резюме чата</b>\n\n"
                        f"• Чат ID: <code>{chat_id}</code>\n"
                        f"• Сообщений: <code>{len(messages)}</code>\n"
                        f"• Размер: <code>{len(data) / 1024:.1f} KB</code>\n\n"
                        f"<i>Файл содержит краткое резюме обсуждения.</i>"
                    )
                else:  # text
                    caption = (
                        f"📝 <b>Текстовый экспорт</b>\n\n"
                        f"• Чат ID: <code>{chat_id}</code>\n"
                        f"• Сообщений: <code>{len(messages)}</code>\n"
                        f"• Размер: <code>{len(data) / 1024:.1f} KB</code>\n\n"
                        f"<i>Файл содержит полный текст сообщений.</i>"
                    )

                # Отправляем файл в личные сообщения
                await context.bot.send_document(
                    chat_id=user_chat_id,
                    document=file,
                    filename=filename,
                    caption=caption,
                    parse_mode=ParseMode.HTML
                )

            # Удаляем сообщение о обработке
            await processing_message.delete()

            # Логируем успешный экспорт
            logger.info(
                f"Экспорт {format_type} выполнен для пользователя {
                    user.id}, чат {chat_id}")

            # Возвращаем результат для уведомления в группе
            return {
                'private_message': None,  # Уже отправили файл
                'html': True,
                'notify_group': True
            }

        finally:
            # Удаляем временный файл
            try:
                os.remove(temp_file_path)
            except Exception as e:
                logger.warning(
                    f"Не удалось удалить временный файл {temp_file_path}: {e}")

    except Exception as e:
        logger.error(
            f"Ошибка при выполнении команды /export: {e}",
            exc_info=True)

        try:
            await processing_message.delete()
        except BaseException:
            pass

        error_msg = html_cleaner.escape_html(
            f"Произошла ошибка при экспорте: {str(e)[:200]}")
        return {
            'private_message': (
                f"<b>❌ Ошибка экспорта</b>\n\n"
                f"{error_msg}\n\n"
                f"<i>Чат ID: <code>{chat_id}</code></i>"
            ),
            'html': True,
            'notify_group': True
        }


@command_handler
async def my_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда для получения информации о своем аккаунте"""
    user = update.effective_user
    chat = update.effective_chat

    # Получаем данные пользователя
    user_chat_id = user_data_manager.get_user_chat_id(user.id)

    if user_chat_id:
        html_message = (
            f"<b>👤 Информация о вашем аккаунте</b>\n\n"
            f"<b>Основные данные:</b>\n"
            f"• ID пользователя: <code>{user.id}</code>\n"
            f"• Имя: <code>"
            f"{html_cleaner.escape_html(user.first_name)}</code>\n"
            f"• Фамилия: <code>{
                html_cleaner.escape_html(
                    user.last_name) if user.last_name else '—'}</code>\n"
            f"• Username: <code>@{user.username if user.username else '—'}"
            "</code>\n\n"
            f"<b>Настройки бота:</b>\n"
            f"• Чат с ботом: <code>{user_chat_id}</code>\n"
            f"• Зарегистрирован: ✅ Да\n"
            f"• Команды в ЛС: ✅ Активны\n\n"
            f"<i>Результаты команд будут"
            " отправляться в ваши личные сообщения.</i>"
        )
    else:
        html_message = (
            f"<b>👤 Информация о вашем аккаунте</b>\n\n"
            f"<b>Основные данные:</b>\n"
            f"• ID пользователя: <code>{user.id}</code>\n"
            f"• Имя: <code>"
            f"{html_cleaner.escape_html(user.first_name)}</code>\n"
            f"• Фамилия: <code>{
                html_cleaner.escape_html(
                    user.last_name) if user.last_name else '—'}</code>\n"
            f"• Username: <code>@{user.username if user.username else '—'}"
            "</code>\n\n"
            f"<b>Настройки бота:</b>\n"
            f"• Чат с ботом: ❌ Не настроен\n"
            f"• Зарегистрирован: ❌ Нет\n"
            f"• Команды в ЛС: ❌ Недоступны\n\n"
            f"<b>Для активации:</b>\n"
            f"1. Перейдите в диалог со мной: @{context.bot.username}\n"
            f"2. Отправьте команду <code>/start</code>\n"
            f"3. После этого вы сможете использовать команды\n\n"
            f"<i>Результаты будут приходить в личные сообщения.</i>"
        )

    await update.message.reply_text(
        html_message,
        parse_mode=ParseMode.HTML
    )


@command_handler
@send_to_private_chat
async def web_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /web"""
    user = update.effective_user
    bot_username = context.bot.username or BOT_USERNAME_FALLBACK

    # Формируем команды в формате /command@bot
    commands = [
        f"/summarize@{bot_username}",
        f"/topics@{bot_username}",
        f"/export@{bot_username}",
        f"/my_info@{bot_username}",
        f"/help@{bot_username}",
        f"/start@{bot_username}"
    ]

    # Объединяем в одну строку, по одной команде на строку
    commands_text = "\n".join(commands)

    return {
        'private_message': f"<b>📋 Скопируйте команды:</b>\n\n"
                           f"<code>/summarize@SecureSumBot</code>\n"
                           f"<code>/topics@SecureSumBot</code>\n"
                           f"<code>/export@SecureSumBot</code>\n"
                           f"<code>/my_info@SecureSumBot</code>\n"
                           f"<code>/start@SecureSumBot</code>\n"
                           f"<code>/help@SecureSumBot</code>\n\n"
                           f"<i>💡 Теперь вы можете вставить их "
                           f"в интерфейс бота или "
                           f"использовать в других чатах.</i>",
        'html': True,
        'notify_group': True
    }


@command_handler
async def test_notification(
        update: Update, context: ContextTypes.DEFAULT_TYPE):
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
    test_message = (f"Это тестовое уведомление от "
                    f"AI Summary Bot.\nОтправлено "
                    f"пользователем: {user.full_name}")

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
    tb_string = ''.join(
        traceback.format_exception(
            None, error, error.__traceback__))

    # Логирование ошибки
    logger.error(f"Произошла ошибка: {error}\n{tb_string}")

    # Подготовка информации о контексте ошибки
    update_str = update.to_dict() if update else "Нет данных"

    # Формирование сообщения об ошибке
    error_message = (f"Произошла ошибка при обработке "
                     f"запроса:\n{error}\n\nКонтекст:\n{update_str}")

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


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Обработчик всех входящих сообщений.
    Сохраняет текстовые сообщения в файловое хранилище.
    """
    try:
        if update.message:
            user = update.effective_user
            chat = update.effective_chat

            # Если это приватный чат и пользователь отправляет любое сообщение,
            # проверяем, зарегистрирован ли он
            if chat.type == "private" and not update.message.text.startswith(
                    '/'):
                if not user_data_manager.user_exists(user.id):
                    # Регистрируем пользователя при первом сообщении в ЛС
                    user_data_manager.add_user(user.id, chat.id)
                    logger.info(
                        f"Авторегистрация пользователя {
                            user.id} (chat_id: {
                            chat.id})")

                    await update.message.reply_text(
                        f"✅ <b>Вы автоматически зарегистрированы!</b>\n\n"
                        f"Теперь вы можете использовать "
                        "команды бота в групповых чатах.\n"
                        f"Результаты будут приходить в этот диалог.\n\n"
                        f"<i>Ваш ID: <code>{user.id}</code></i>",
                        parse_mode=ParseMode.HTML
                    )

            # Сохраняем текстовые сообщения в групповых чатах
            if update.message.text and not update.message.text.startswith(
                    '/') and chat.type != "private":
                message_data = {
                    'message_id': update.message.message_id,
                    'user_id': user.id,
                    'username': user.username,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'text': update.message.text,
                    'date': update.message.date,
                    'timestamp': (update.message.date.timestamp()
                                  if update.message.date
                                  else datetime.now().timestamp()),
                    'chat_id': chat.id
                }

                # Сохраняем в хранилище
                success = message_storage.add_message(chat.id, message_data)

                if success:
                    logger.debug(
                        f"Сообщение сохранено: chat_id={
                            chat.id}, user={
                            user.first_name}")
                else:
                    logger.error(
                        f"Ошибка сохранения сообщения: chat_id={
                            chat.id}")

    except Exception as e:
        logger.error(f"Ошибка при обработке сообщения: {e}")


async def main_async():
    """Асинхронная основная функция"""
    try:
        # Проверка конфигурации
        if not TELEGRAM_TOKEN:
            print("❌ Ошибка: TELEGRAM_TOKEN не задан в файле sumBot.conf")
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
        application.add_handler(CommandHandler("topics", topics))
        application.add_handler(CommandHandler("export", export_chat))
        application.add_handler(CommandHandler("help", help_command))
        application.add_handler(CommandHandler("web", web_command))
        application.add_handler(
            CommandHandler(
                "test_notification",
                test_notification))
        application.add_handler(
            CommandHandler(
                "my_info",
                my_info))

        # Добавляем обработчик всех сообщений для сохранения
        application.add_handler(
            MessageHandler(
                filters.ALL & ~filters.COMMAND,
                handle_message))

        # Добавление обработчика ошибок
        application.add_error_handler(error_handler)

        # Логирование запуска бота
        logger.info("AI Summary Bot запущен с поддержкой ЛС")
        print("✅ AI Summary Bot запущен успешно!")

        # Выводим информацию о хранилищах
        storage_stats = message_storage.get_statistics()
        user_stats = user_data_manager.get_statistics()

        print(f"📁 Хранилище сообщений: {storage_stats['storage_dir']}")
        print(f"📊 Сохранено чатов: {storage_stats['total_chats']}")
        print(f"💾 Сохранено сообщений: {storage_stats['total_messages']}")
        print(f"👤 Зарегистрировано пользователей: {user_stats['total_users']}")
        print(f"📄 Файл данных пользователей: {user_stats['data_file']}")

        print(f"📝 Логирование в: {LOG_PATH}")
        print(f"💾 Сообщения сохраняются в: chats_data/")
        print(f"👤 Данные пользователей в: data/users_data.json")
        print(f"🚀 Результаты команд отправляются в личные сообщения")

        # Уведомление администратора
        if ADMIN_CHAT_ID:
            try:
                await NotificationManager.notify_admin(
                    message=f"AI Summary Bot был запущен\n"
                    f"Пользователей: {user_stats['total_users']}\n"
                    f"Чатов: {storage_stats['total_chats']}",
                    subject="Запуск бота",
                    level="INFO",
                    include_traceback=False
                )
                print(
                    f"👤 Уведомления администратора "
                    f"включены (Chat ID: {ADMIN_CHAT_ID})")
            except Exception as e:
                print(f"⚠️  Не удалось отправить уведомление о запуске: {e}")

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
    try:
        if not TELEGRAM_TOKEN:
            print("❌ Ошибка: TELEGRAM_TOKEN не задан")
            return

        # Инициализируем ai_service
        ai_service = AIService()
        asyncio.run(ai_service.initialize())

        # Создаем приложение
        application = Application.builder().token(TELEGRAM_TOKEN).build()
        application.bot_data['ai_service'] = ai_service

        # Добавляем все обработчики команд
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("summarize", summarize))
        application.add_handler(CommandHandler("topics", topics))
        application.add_handler(CommandHandler("export", export_chat))
        application.add_handler(CommandHandler("web", web_command))
        application.add_handler(CommandHandler("help", help_command))
        application.add_handler(
            CommandHandler(
                "test_notification",
                test_notification))
        application.add_handler(CommandHandler("my_info", my_info))

        # Добавляем обработчик всех сообщений для сохранения
        application.add_handler(
            MessageHandler(
                filters.ALL & ~filters.COMMAND,
                handle_message))

        print("✅ Бот запускается с поддержкой личных сообщений...")
        application.run_polling()

    except KeyboardInterrupt:
        print("\n🛑 Бот остановлен")
    except Exception as e:
        print(f"❌ Ошибка: {e}")


if __name__ == "__main__":
    main()
