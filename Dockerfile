FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/home/app/.cache/huggingface
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip if [ "$(uname -m)" = x86_64 ]; then pip install torch==2.13.0 --index-url https://download.pytorch.org/whl/cpu; fi && pip install -r requirements.txt
RUN useradd -m app && mkdir -p "$HF_HOME" && chown -R app /home/app
COPY . .
USER app
