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