FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY watcher ./watcher
COPY tests ./tests
RUN python -m unittest discover -s tests -v
VOLUME ["/data"]
EXPOSE 8080
CMD ["python", "-m", "watcher"]

