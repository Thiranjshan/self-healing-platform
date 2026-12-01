FROM python:3.13-slim
WORKDIR /app
COPY server.py .
USER nobody
EXPOSE 8080
CMD ["python", "server.py"]