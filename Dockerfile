FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY stepwise ./stepwise
COPY data ./data
COPY evals ./evals
ENV STEPWISE_BASE_URL=http://llm:8080/v1
EXPOSE 8000
CMD ["python", "-m", "stepwise", "serve", "--host", "0.0.0.0", "--port", "8000"]
