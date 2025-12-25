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

