import logging
import traceback
from telegram import Bot
from config import (
    TELEGRAM_TOKEN, ADMIN_CHAT_ID,
    NOTIFICATION_LEVEL
)


class NotificationManager:
    # Словарь уровней уведомлений и их числовых значений
    LEVELS = {
        "DEBUG": 10,
        "INFO": 20,
        "WARNING": 30,
        "ERROR": 40,
        "CRITICAL": 50
    }

    @staticmethod
    async def notify_admin(
            message, subject="Уведомление от AI Summary Bot",
            level="ERROR",
            include_traceback=True):
        """
        Отправка уведомления администратору через Telegram

        Args:
            message (str): Текст уведомления
            subject (str): Тема уведомления
            level (str): Уровень важности
            (DEBUG, INFO, WARNING, ERROR, CRITICAL)
            include_traceback (bool):
            Включать ли трассировку стека в уведомление

        Returns:
            bool: Успешность отправки уведомления
        """
        # Проверка наличия настроек администратора
        if not ADMIN_CHAT_ID:
            # Если настройки администратора отсутствуют, просто логируем
            # сообщение
            log_level = getattr(logging, level.upper(), logging.ERROR)
            logging.log(log_level, f"{subject}: {message}")
            return False

        # Проверка уровня уведомления
        config_level = NOTIFICATION_LEVEL.upper() \
            if NOTIFICATION_LEVEL else "ERROR"
        if NotificationManager.LEVELS.get(
                level.upper(), 0) < \
                NotificationManager.LEVELS.get(config_level, 0):
            return True  # Уровень уведомления ниже настроенного, не отправляем

        # Добавление трассировки стека, если требуется
        full_message = message
        if include_traceback:
            stack_trace = traceback.format_exc()
            if stack_trace and stack_trace != "NoneType: None\n":
                full_message += f"\n\nТрассировка стека:\n{stack_trace}"

        # Отправка уведомления через Telegram
        telegram_sent = \
            await NotificationManager._send_telegram_notification
        (full_message, level, subject)

        return telegram_sent

    @staticmethod
    def notify_admin_sync(message, subject="Уведомление от AI Summary Bot",
                          level="ERROR", include_traceback=True):
        """
        Синхронная версия метода отправки уведомлений администратору
        Используется для отправки уведомлений
          из планировщика и других синхронных контекстов
        """
        # Проверка наличия настроек администратора
        if not ADMIN_CHAT_ID:
            # Если настройки администратора отсутствуют, просто логируем
            # сообщение
            log_level = getattr(logging, level.upper(), logging.ERROR)
            logging.log(log_level, f"{subject}: {message}")
            return False

        # Проверка уровня уведомления
        config_level = NOTIFICATION_LEVEL.upper() \
            if NOTIFICATION_LEVEL else "ERROR"
        if NotificationManager.LEVELS.get(
                level.upper(), 0) < \
                NotificationManager.LEVELS.get(config_level, 0):
            return True  # Уровень уведомления ниже настроенного, не отправляем

        # Добавление трассировки стека, если требуется
        full_message = message
        if include_traceback:
            stack_trace = traceback.format_exc()
            if stack_trace and stack_trace != "NoneType: None\n":
                full_message += f"\n\nТрассировка стека:\n{stack_trace}"

        # Логирование уведомления
        log_level = getattr(logging, level.upper(), logging.ERROR)
        logging.log(log_level, f"{subject}: {message}")

        # Для синхронного вызова используем asyncio.run для отправки Telegram
        # уведомления
        try:
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            telegram_sent = loop.run_until_complete(
                NotificationManager._send_telegram_notification(
                    full_message, level, subject)
            )
            loop.close()
            return telegram_sent
        except Exception as e:
            logging.error(
                f"Ошибка при синхронной отправке Telegram уведомления: {e}")
            return False

    @staticmethod
    async def _send_telegram_notification(message, level, subject):
        """Отправка уведомления через Telegram"""
        if not ADMIN_CHAT_ID:
            return False

        try:
            # Форматирование сообщения с уровнем важности
            level_emoji = {
                "DEBUG": "🔍",
                "INFO": "ℹ️",
                "WARNING": "⚠️",
                "ERROR": "❌",
                "CRITICAL": "🔥"
            }

            emoji = level_emoji.get(level.upper(), "ℹ️")
            formatted_message = f"{emoji} *{
                level.upper()}: {subject}*\n\n{message}"

            # Ограничение длины сообщения
            if len(formatted_message) > 4000:
                formatted_message = formatted_message[:3997] + "..."

            # Экранирование специальных символов Markdown
            formatted_message = formatted_message.replace("_", "\\_").replace(
                "*", "\\*").replace("[", "\\[").replace("`", "\\`")

            # Отправка сообщения
            bot = Bot(token=TELEGRAM_TOKEN)
            await bot.send_message(
                chat_id=ADMIN_CHAT_ID,
                text=formatted_message,
                parse_mode=None
            )

            return True

        except Exception as e:
            logging.error(
                f"Ошибка при отправке уведомления через Telegram: {e}")
            return False
