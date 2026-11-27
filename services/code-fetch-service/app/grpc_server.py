import sys
import grpc
import logging
import threading
from concurrent import futures

sys.path.insert(0, '/app/generated')
import code_fetch_pb2
import code_fetch_pb2_grpc

from app.database import SessionLocal
from app.models import ABAPObject

logger = logging.getLogger(__name__)


class CodeFetchServicer(code_fetch_pb2_grpc.CodeFetchServiceServicer):
    def GetObject(self, request, context):
        db = SessionLocal()
        try:
            obj = db.query(ABAPObject).filter(ABAPObject.id == request.object_id).first()
            if not obj:
                context.set_code(grpc.StatusCode.NOT_FOUND)
                context.set_details(f"Object {request.object_id} not found")
                return code_fetch_pb2.ABAPObject()
            return code_fetch_pb2.ABAPObject(
                id=obj.id,
                object_name=obj.object_name,
                object_type=obj.object_type,
                source_code=obj.source_code,
                status=obj.status
            )
        except Exception as e:
            logger.error(f"gRPC GetObject error: {e}")
            context.set_code(grpc.StatusCode.INTERNAL)
            context.set_details(str(e))
            return code_fetch_pb2.ABAPObject()
        finally:
            db.close()


def _run_server():
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    code_fetch_pb2_grpc.add_CodeFetchServiceServicer_to_server(CodeFetchServicer(), server)
    server.add_insecure_port('[::]:50051')
    server.start()
    logger.info("gRPC server listening on port 50051")
    server.wait_for_termination()


def start_grpc_server_thread():
    thread = threading.Thread(target=_run_server, daemon=True)
    thread.start()
