FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 TM_BACKEND=github
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py .
COPY static ./static
RUN useradd --create-home app
USER app
CMD ["python", "server.py"]
