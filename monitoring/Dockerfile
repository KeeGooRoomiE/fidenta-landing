FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN install -d -o 10001 -g 10001 -m 0700 /data
COPY checks.py monitor.py ./
USER 10001:10001
ENTRYPOINT ["python", "monitor.py"]
