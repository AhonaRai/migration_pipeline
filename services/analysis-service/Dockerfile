FROM python:3.12-slim

# python:3.12-slim: lighter than the full image (~700MB smaller), no musl-libc issues
# unlike alpine, which breaks psycopg2 binary wheels. Slim retains pip and stdlib.

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8002

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002"]
