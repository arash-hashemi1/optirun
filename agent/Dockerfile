FROM python:3.12-slim
WORKDIR /workspace
COPY . .
RUN pip install uv && uv sync --package optirun-agent --no-dev
CMD ["uv", "run", "--package", "optirun-agent", "uvicorn", "agent.app.main:app", "--host", "0.0.0.0", "--port", "8001", "--app-dir", "/workspace"]
