FROM python:3.12-slim
WORKDIR /workspace
COPY . .
RUN pip install uv && uv sync --package optirun-worker --no-dev
ENV PYTHONPATH=/workspace/api
CMD ["uv", "run", "--package", "optirun-worker", "python", "-m", "worker.main"]
