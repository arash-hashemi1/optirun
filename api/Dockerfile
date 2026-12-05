FROM python:3.12-slim
WORKDIR /app
RUN pip install uv
COPY . /workspace
WORKDIR /workspace
RUN uv sync --package optirun-api --no-dev
EXPOSE 8000
CMD ["sh", "-c", "uv run --package optirun-api python -m alembic -c api/alembic.ini upgrade head && uv run --package optirun-api uvicorn app.main:app --host 0.0.0.0 --port 8000 --app-dir api"]
