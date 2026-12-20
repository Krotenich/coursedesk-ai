FROM python:3.14.3-slim

WORKDIR /app

COPY requirements-api.txt ./
RUN python -m pip install --no-cache-dir -r requirements-api.txt

COPY scripts/api.py scripts/agent.py scripts/llm.py scripts/catalog.py scripts/database.py scripts/tools.py ./scripts/
COPY data/courses.md data/rules.md data/shop.sql ./data/

ENV API_HOST=0.0.0.0
ENV OLLAMA_CHAT_URL=http://host.docker.internal:11434/api/chat

CMD ["python", "scripts/api.py"]
