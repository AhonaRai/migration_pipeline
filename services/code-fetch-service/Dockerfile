FROM python:3.12-slim

# python:3.12-slim is chosen over the full python:3.12 image (reduces image size by ~700MB)
# and over alpine (avoids musl-libc incompatibility with psycopg2 binary wheels).
# The slim variant includes pip and the standard library but strips docs and test suites.
# grpcio-tools is included to compile the .proto schema into Python stubs at build time.

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Generate gRPC stubs from proto definition into /app/generated/
# The generated files are not committed to source — they are built fresh in every image.
RUN mkdir -p generated && \
    python -m grpc_tools.protoc \
        -I proto \
        --python_out=generated \
        --grpc_python_out=generated \
        proto/code_fetch.proto

EXPOSE 8001 50051

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
