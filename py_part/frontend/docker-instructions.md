Отредактирую Docker-файлы для проекта без БД, аудио и SMTP:

## 1. **`Dockerfile`** (упрощенный):

```dockerfile
FROM python:3.10-slim

WORKDIR /app

# Установка системных зависимостей
RUN apt-get update && apt-get install -y \
    curl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Копирование файлов проекта
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Создание необходимых директорий
RUN mkdir -p data logs

# Создание не-root пользователя для безопасности
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Запуск бота
CMD ["python", "bot.py"]
```

## 2. **`docker-compose.yml`** (упрощенный):

```yaml
version: '3.8'

services:
  bot:
    build: .
    container_name: ai-summary-bot
    restart: unless-stopped
    volumes:
      - ./data:/app/data
      - ./logs:/app/logs
    env_file:
      - .env
    environment:
      - TZ=UTC
      - PYTHONUNBUFFERED=1
    healthcheck:
      test: ["CMD", "python", "-c", "import requests; requests.get('https://api.telegram.org')"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 40s
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
```

## 3. **`.dockerignore`** (обновленный):

```
# Виртуальное окружение
venv/
env/
ENV/

# Кэш Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python

# Файлы окружения (копируем только через env_file)
.env
.env.*

# Системные файлы
.DS_Store
Thumbs.db

# Файлы редакторов
.idea/
.vscode/
*.swp
*.swo
*~

# Логи и данные (томы монтируются)
logs/*.log
data/*

# Git
.git/
.gitignore
.gitattributes

# Документация
docs/
*.md
LICENSE

# Временные файлы
tmp/
temp/

# Файлы Docker (кроме Dockerfile и docker-compose.yml)
.dockerignore

# Тесты
tests/
test_*.py

# Docker внутренние файлы
.docker/

# Ненужные файлы
docker-compose.override.yml
docker-compose.prod.yml
start.sh
stop.sh
```

## 4. **`requirements.txt`** (для Docker):

```txt
# Основные библиотеки
python-telegram-bot==20.4
openai==0.28.0
python-dotenv==1.0.0
aiohttp==3.8.5

# Утилиты
requests==2.31.0
async-timeout==4.0.3

# Дополнительные утилиты для Docker
pytz==2023.3  # Для работы с временными зонами
```

## 5. **Обновленный `README.md`** с инструкциями по Docker:

```markdown
# AI Summary Bot для Telegram

Telegram-бот для создания кратких резюме текстовых обсуждений.

## Запуск с помощью Docker

### Быстрый старт

1. **Клонируйте репозиторий и перейдите в директорию:**
```bash
git clone <repository-url>
cd ai-summary-bot
```

2. **Создайте файл `.env` с настройками:**
```bash
cp .env.example .env
nano .env  # отредактируйте файл
```

3. **Запустите бота:**
```bash
docker-compose up -d
```

4. **Проверьте логи:**
```bash
docker-compose logs -f
```

### Построение образа вручную

Если вы хотите собрать образ самостоятельно:

```bash
# Построить образ
docker build -t ai-summary-bot .

# Запустить контейнер
docker run -d \
  --name ai-summary-bot \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/logs:/app/logs \
  --env-file .env \
  ai-summary-bot
```

### Docker Compose команды

```bash
# Запуск в фоновом режиме
docker-compose up -d

# Остановка
docker-compose down

# Перезапуск
docker-compose restart

# Просмотр логов
docker-compose logs -f

# Проверка статуса
docker-compose ps

# Обновление образа после изменений в коде
docker-compose build --no-cache
docker-compose up -d
```

### Настройка переменных окружения

Создайте файл `.env` в корневой директории:

```env
# Обязательные настройки
TELEGRAM_TOKEN=ваш_токен_телеграм_бота
OPENROUTER_API_KEY=ваш_ключ_api_openrouter

# Опциональные настройки
OPENROUTER_DEFAULT_MODEL=openai/gpt-4-turbo
DEFAULT_MESSAGES_COUNT=15
MAX_MESSAGES_COUNT=50
ADMIN_CHAT_ID=123456789
NOTIFICATION_LEVEL=ERROR
```

### Структура томов Docker

При использовании Docker Compose создаются следующие тома:

- `./data` → `/app/data` - директория для данных (логи состояний и временные файлы)
- `./logs` → `/app/logs` - директория для логов приложения

### Мониторинг и логи

```bash
# Просмотр логов в реальном времени
docker-compose logs -f bot

# Просмотр последних 100 строк логов
docker-compose logs --tail=100 bot

# Проверка состояния контейнера
docker-compose ps

# Проверка использования ресурсов
docker stats ai-summary-bot
```

### Обновление бота

```bash
# Остановить текущую версию
docker-compose down

# Получить последние изменения кода
git pull

# Пересобрать образ
docker-compose build --no-cache

# Запустить новую версию
docker-compose up -d
```

### Решение проблем

1. **Контейнер не запускается:**
```bash
docker-compose logs bot
```

2. **Проверка переменных окружения:**
```bash
docker-compose exec bot env | grep TELEGRAM
```

3. **Вход в контейнер для отладки:**
```bash
docker-compose exec bot bash
```

4. **Перезапуск контейнера:**
```bash
docker-compose restart bot
```

### Настройки Docker Compose

Основные настройки в `docker-compose.yml`:

- `restart: unless-stopped` - автоматический перезапуск при падении
- `healthcheck` - проверка доступности сети
- `volumes` - монтирование директорий для сохранения данных
- `env_file` - загрузка переменных из `.env`
- `logging` - ограничение размера логов

## Без Docker (альтернативный способ)

См. раздел "Установка и запуск" выше для инструкций по установке без Docker.
```

## 6. **Создайте скрипты для удобства:**

### `docker-start.sh`:

```bash
#!/bin/bash

# Скрипт запуска бота через Docker Compose

echo "🚀 Запуск AI Summary Bot..."

# Проверка наличия .env файла
if [ ! -f .env ]; then
    echo "⚠️  Файл .env не найден"
    echo "Создаю из примера..."
    if [ -f .env.example ]; then
        cp .env.example .env
        echo "✅ Файл .env создан из .env.example"
        echo "📝 Пожалуйста, отредактируйте файл .env и запустите скрипт снова"
        exit 1
    else
        echo "❌ Файл .env.example не найден"
        exit 1
    fi
fi

# Создание необходимых директорий
mkdir -p data logs

# Проверка наличия Docker Compose
if ! command -v docker-compose &> /dev/null; then
    echo "❌ docker-compose не установлен"
    echo "Установите Docker Compose: https://docs.docker.com/compose/install/"
    exit 1
fi

# Проверка запущен ли Docker
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker не запущен"
    echo "Запустите Docker Desktop или демон Docker"
    exit 1
fi

# Сборка и запуск
echo "🔨 Сборка Docker образа..."
docker-compose build --no-cache

echo "🚀 Запуск контейнера..."
docker-compose up -d

if [ $? -eq 0 ]; then
    echo "✅ Бот успешно запущен!"
    echo ""
    echo "📊 Команды для управления:"
    echo "  docker-compose logs -f    - просмотр логов"
    echo "  docker-compose down       - остановка бота"
    echo "  docker-compose restart    - перезапуск бота"
    echo ""
    echo "🔍 Проверка статуса:"
    docker-compose ps
else
    echo "❌ Ошибка при запуске бота"
    exit 1
fi
```

### `docker-stop.sh`:

```bash
#!/bin/bash

# Скрипт остановки бота

echo "🛑 Остановка AI Summary Bot..."

if ! command -v docker-compose &> /dev/null; then
    echo "❌ docker-compose не установлен"
    exit 1
fi

if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker не запущен"
    exit 1
fi

# Остановка контейнера
docker-compose down

if [ $? -eq 0 ]; then
    echo "✅ Бот успешно остановлен"
else
    echo "⚠️  Возникли проблемы при остановке бота"
    exit 1
fi
```

### `docker-logs.sh`:

```bash
#!/bin/bash

# Скрипт просмотра логов

echo "📋 Логи AI Summary Bot..."

if ! command -v docker-compose &> /dev/null; then
    echo "❌ docker-compose не установлен"
    exit 1
fi

if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker не запущен"
    exit 1
fi

# Просмотр логов
docker-compose logs -f --tail=100
```

## 7. **Добавьте права на выполнение скриптов:**

```bash
chmod +x docker-start.sh docker-stop.sh docker-logs.sh
```

## 8. **Создайте `Makefile` для удобства (опционально):**

```makefile
.PHONY: build up down logs restart clean test

# Сборка образа
build:
	docker-compose build --no-cache

# Запуск в фоновом режиме
up:
	docker-compose up -d

# Остановка
down:
	docker-compose down

# Просмотр логов
logs:
	docker-compose logs -f

# Перезапуск
restart: down up

# Очистка (удаление образов и томов)
clean:
	docker-compose down -v
	docker system prune -f

# Проверка статуса
status:
	docker-compose ps

# Вход в контейнер
shell:
	docker-compose exec bot bash

# Тестирование соединения
test:
	docker-compose exec bot python -c "import requests; print('Internet connection:', requests.get('https://api.telegram.org').status_code)"

# Помощь
help:
	@echo "Доступные команды:"
	@echo "  make build    - сборка Docker образа"
	@echo "  make up       - запуск бота"
	@echo "  make down     - остановка бота"
	@echo "  make logs     - просмотр логов"
	@echo "  make restart  - перезапуск бота"
	@echo "  make clean    - очистка Docker"
	@echo "  make status   - статус контейнеров"
	@echo "  make shell    - вход в контейнер"
	@echo "  make test     - тестирование соединения"
```

## 9. **Обновите `.gitignore` для Docker:**

Добавьте в конец `.gitignore`:

```gitignore
# Docker
docker-compose.override.yml
*.dockerfile
docker-compose.prod.yml

# Локальные данные Docker
data/
logs/
```

## 10. **Создайте `.env.example` для Docker:**

```env
# ============================================
# AI SUMMARY BOT - Docker Configuration
# ============================================

# ОБЯЗАТЕЛЬНЫЕ НАСТРОЙКИ
# ======================

# Токен вашего Telegram бота (получить у @BotFather)
TELEGRAM_TOKEN=your_telegram_bot_token_here

# Ключ API OpenRouter (зарегистрироваться на openrouter.ai)
OPENROUTER_API_KEY=your_openrouter_api_key_here


# ОПЦИОНАЛЬНЫЕ НАСТРОЙКИ
# ======================

# Модель AI по умолчанию (OpenRouter)
OPENROUTER_DEFAULT_MODEL=openai/gpt-4-turbo

# Количество сообщений для суммаризации по умолчанию
DEFAULT_MESSAGES_COUNT=15

# Максимальное количество сообщений для суммаризации
MAX_MESSAGES_COUNT=50

# ID чата администратора для уведомлений (узнать у @userinfobot)
ADMIN_CHAT_ID=123456789

# Уровень уведомлений (DEBUG, INFO, WARNING, ERROR, CRITICAL)
NOTIFICATION_LEVEL=ERROR

# Безопасность: разрешенные пользователи (через запятую)
ALLOWED_USERS=

# Безопасность: разрешенные чаты (через запятую)
ALLOWED_CHATS=


# НАСТРОЙКИ ЛОГИРОВАНИЯ
# =====================

# Путь к файлу логов
LOG_PATH=/app/logs/bot.log

# Уровень логирования
LOG_LEVEL=INFO


# ДОПОЛНИТЕЛЬНЫЕ НАСТРОЙКИ
# ========================

# Часовой пояс контейнера
TZ=UTC

# Отключение буферизации вывода Python
PYTHONUNBUFFERED=1
```

## Инструкция по сборке и запуску:

### Сборка образа:

```bash
# Вариант 1: Используя Docker Compose
docker-compose build

# Вариант 2: Используя Docker напрямую
docker build -t ai-summary-bot .

# Вариант 3: Используя скрипт
./docker-start.sh
```

### Проверка образа:

```bash
# Посмотреть список образов
docker images | grep ai-summary-bot

# Проверить размер образа
docker images --format "table {{.Repository}}\t{{.Tag}}\t{{.Size}}" | grep ai-summary-bot
```

### Запуск контейнера:

```bash
# Вариант 1: Используя Docker Compose
docker-compose up -d

# Вариант 2: Используя Docker напрямую
docker run -d \
  --name ai-summary-bot \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/logs:/app/logs \
  --env-file .env \
  -p 8080:8080 \
  ai-summary-bot

# Вариант 3: Используя Makefile
make up
```

### Проверка работы:

```bash
# Проверить статус контейнера
docker-compose ps

# Посмотреть логи
docker-compose logs -f

# Проверить здоровье контейнера
docker-compose exec bot python -c "import requests; print('Internet:', requests.get('https://api.telegram.org').status_code)"
```

## Особенности Docker-реализации:

1. **Безопасность**: Используется не-root пользователь
2. **Надежность**: Автоматический перезапуск при сбоях
3. **Мониторинг**: Healthcheck для проверки доступности
4. **Логирование**: Ограничение размера логов
5. **Простота**: Минимальные зависимости и настройки
6. **Переносимость**: Легко развернуть на любом сервере с Docker

Образ будет занимать примерно 150-200 МБ и содержать только необходимые для работы бота компоненты.