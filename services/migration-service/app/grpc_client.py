import os
import sys
import grpc
import logging

sys.path.insert(0, '/app/generated')
import code_fetch_pb2
import code_fetch_pb2_grpc

CODE_FETCH_GRPC_HOST = os.getenv("CODE_FETCH_GRPC_HOST", "code-fetch-service:50051")
logger = logging.getLogger(__name__)


def fetch_abap_object_via_grpc(object_id: int) -> dict:
    with grpc.insecure_channel(CODE_FETCH_GRPC_HOST) as channel:
        stub = code_fetch_pb2_grpc.CodeFetchServiceStub(channel)
        request = code_fetch_pb2.ObjectRequest(object_id=object_id)
        response = stub.GetObject(request, timeout=10.0)
    return {
        "id": response.id,
        "object_name": response.object_name,
        "object_type": response.object_type,
        "source_code": response.source_code,
        "status": response.status,
    }
