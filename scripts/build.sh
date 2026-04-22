#!/bin/bash
WHITE='\033[0;37m'
BOLD_WHITE='\033[1;37m'
BOLD_GREEN='\033[1;32m'
BOLD_YELLOW='\033[1;33m'

# Выключаем текущие контейнеры
cd docker && docker compose down && cd ..

# Запускаем контейнеры + билд
cd docker && docker compose up -d --build && cd ..

# Устанавливаем python зависимости
docker exec -it python-monitoring pip install -r requirements.txt

# Перезапускаем контейнер
docker restart python-monitoring

echo -e "${BOLD_GREEN}Готово! ${WHITE}"
echo -e "Адрес сервера: http://localhost:8000"