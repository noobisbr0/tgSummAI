FROM python:3.10-slim

WORKDIR /app

# Установка системных зависимостей
RUN apt-get update && apt-get install -y \
    curl \
    build-essential \
    cmake \
    libhyperscan-dev \
    ffmpeg \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Сначала копируем requirements.txt
COPY requirements.txt .

# Установка зависимостей Python
RUN pip install --no-cache-dir -r requirements.txt

# Копируем весь проект
COPY . .

# Создание необходимых директорий
RUN mkdir -p data logs chats_data

# Компиляция C++ модуля (если есть)
RUN if [ -d "cpp_module" ]; then \
    cd cpp_module && python build.py || echo "Hyperscan build may need manual setup"; \
    fi

# Создание не-root пользователя
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Запуск бота
CMD ["python", "bot.py"]

