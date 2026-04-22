#!/bin/bash
WHITE='\033[0;37m'
BOLD_WHITE='\033[1;37m'
BOLD_GREEN='\033[1;32m'
BOLD_YELLOW='\033[1;33m'

# Выключаем текущие контейнеры
cd docker && docker compose down && cd ..