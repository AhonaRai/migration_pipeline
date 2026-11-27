FROM python:3.12-slim

# python:3.12-slim: lighter than full image, no musl-libc issues with pika binary wheels.
# Preferred over alpine for reliability in production-grade container builds.

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8004

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8004"]
