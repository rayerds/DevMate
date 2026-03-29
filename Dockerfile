FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

WORKDIR /app

COPY pyproject.toml README.md config.toml ./
COPY src ./src
COPY docs ./docs

RUN uv pip install --system .

CMD ["devmate", "--config", "config.toml", "--message", "我想构建一个展示附近徒步路线的网站项目。"]
