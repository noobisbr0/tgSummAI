import logging
from functools import wraps
from telegram import Update
from telegram.ext import ContextTypes

from config import ALLOWED_USERS, ALLOWED_CHATS


def access_required(func):
    """
    Декоратор для проверки доступа к командам бота.
    Если настроены ALLOWED_USERS или
    ALLOWED_CHATS, проверяет доступ пользователя.
    """
    @wraps(func)
    async def wrapper(
            update: Update,
            context: ContextTypes.DEFAULT_TYPE,
            *args, **kwargs):
        user = update.effective_user
        chat = update.effective_chat

        # Если списки разрешенных пользователей/чатов пусты, разрешаем доступ
        # всем
        if not ALLOWED_USERS and not ALLOWED_CHATS:
            return await func(update, context, *args, **kwargs)

        # Проверка доступа
        user_allowed = not ALLOWED_USERS or user.id in ALLOWED_USERS
        chat_allowed = not ALLOWED_CHATS or chat.id in ALLOWED_CHATS

        if user_allowed and chat_allowed:
            return await func(update, context, *args, **kwargs)
        else:
            logging.warning(
                f"Отказано в доступе: user_id={
                    user.id}, chat_id={
                    chat.id}")
            await update.message.reply_text(
                "У вас нет доступа к этой команде."
                " Обратитесь к администратору бота."
            )
            return None

    return wrapper
