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