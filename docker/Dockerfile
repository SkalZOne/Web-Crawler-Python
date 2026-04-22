FROM python:3.13-slim 

WORKDIR /app 

COPY src/requirements.txt ./ 

RUN apt-get update && apt-get install -y \
    wget curl unzip \
    libnss3 libatk1.0-0 libatk-bridge2.0-0 \
    libx11-xcb1 libxcomposite1 libxdamage1 libxrandr2 libgbm1 libpango-1.0-0 \
    libgtk-3-0 libasound2 fonts-liberation

RUN pip install --no-cache-dir -r requirements.txt
RUN playwright install --with-deps chromium

ENV PORT=8000 
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH = / 
ENV WATCHFILES_FORCE_POLLING=true 
ENV WATCHPACK_POLLING=true 
ENV WATCHFILES_POLLING_INTERVAL=0.5 

EXPOSE 8000 

CMD ["python", "-u", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]