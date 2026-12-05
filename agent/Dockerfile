FROM python:3.12-slim
WORKDIR /workspace
COPY . .
RUN pip install fastapi uvicorn
CMD ["uvicorn", "agent.app.main:app", "--host", "0.0.0.0", "--port", "8001"]
