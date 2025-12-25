#!/bin/bash

# Проверка наличия .env файла
if [ ! -f .env ]; then
    echo "Файл .env не найден. Создаю из примера..."
    cp .env.example .env
    echo "Пожалуйста, отредактируйте файл .env и запустите скрипт снова."
    exit 1
fi

# Создание необходимых директорий
mkdir -p data logs backups

# Запуск Docker Compose
docker-compose up -d

echo "Бот запущен в фоновом режиме."
echo "Для просмотра логов используйте: docker-compose logs -f"
