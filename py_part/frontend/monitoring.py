import time
import logging
from functools import wraps
from typing import Callable, Any

logger = logging.getLogger(__name__)


def measure_time(func: Callable) -> Callable:
    """Декоратор для измерения времени выполнения функций"""
    @wraps(func)
    async def wrapper(*args, **kwargs) -> Any:
        start_time = time.time()
        result = await func(*args, **kwargs)
        execution_time = time.time() - start_time
        logger.info(
            f"Функция {
                func.__name__} выполнена за {
                execution_time:.2f} сек.")
        return result
    return wrapper


class PerformanceMonitor:
    """Класс для мониторинга производительности бота"""

    def __init__(self):
        self.api_calls = 0
        self.successful_calls = 0
        self.failed_calls = 0
        self.total_execution_time = 0
        self.start_time = time.time()

    def log_api_call(self, method_name: str,
                     success: bool, execution_time: float) -> None:
        """Логирование вызова API для конкретного метода"""
        self.api_calls += 1
        if success:
            self.successful_calls += 1
        else:
            self.failed_calls += 1
        self.total_execution_time += execution_time
        logger.debug((f"API Call to '{method_name}': success="
                      f"{success}, time={execution_time:.2f}s"))

    def get_statistics(self) -> dict:
        """Получение статистики производительности"""
        uptime = time.time() - self.start_time
        avg_execution_time = self.total_execution_time / \
            self.api_calls if self.api_calls > 0 else 0
        success_rate = (
            self.successful_calls /
            self.api_calls *
            100) if self.api_calls > 0 else 0

        return {
            "uptime": uptime,
            "api_calls": self.api_calls,
            "successful_calls": self.successful_calls,
            "failed_calls": self.failed_calls,
            "success_rate": success_rate,
            "avg_execution_time": avg_execution_time
        }

    def reset_statistics(self) -> None:
        """Сброс статистики"""
        self.api_calls = 0
        self.successful_calls = 0
        self.failed_calls = 0
        self.total_execution_time = 0
        self.start_time = time.time()
