FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/home/app/.cache/huggingface
WORKDIR /app
COPY requirements.txt .
RUN if [ "$(uname -m)" = x86_64 ]; then pip install --no-cache-dir torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu; fi && pip install --no-cache-dir -r requirements.txt
RUN useradd -m app && mkdir -p "$HF_HOME" && chown -R app /home/app
COPY . .
USER app
