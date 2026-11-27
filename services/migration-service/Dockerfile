FROM python:3.12-slim

# python:3.12-slim: significantly smaller than full image, avoids alpine musl-libc issues
# with psycopg2 and pika binary wheels. Provides all standard library modules needed.
# grpcio-tools is included to compile the .proto schema into Python stubs at build time.

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Generate gRPC stubs from proto definition into /app/generated/
RUN mkdir -p generated && \
    python -m grpc_tools.protoc \
        -I proto \
        --python_out=generated \
        --grpc_python_out=generated \
        proto/code_fetch.proto

EXPOSE 8003

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003"]
