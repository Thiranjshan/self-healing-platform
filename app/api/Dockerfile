FROM python:3.13-slim-bookworm
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py worker.py ./
USER nobody
EXPOSE 8080
CMD ["python", "server.py"]