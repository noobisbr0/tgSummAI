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