FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 DATA_DIR=/data PORT=8080
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
VOLUME /data
EXPOSE 8080
# 1 worker + threads: SQLite-friendly and plenty for a personal app
CMD gunicorn -b 0.0.0.0:$PORT --workers 1 --threads 4 app:app
