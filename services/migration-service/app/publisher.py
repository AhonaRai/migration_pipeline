import os
import json
import pika
import logging

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
QUEUE_NAME = "migration_events"

logger = logging.getLogger(__name__)


def publish_migration_event(job_id: int, object_name: str, status: str, findings_count: int = 0):
    try:
        connection = pika.BlockingConnection(
            pika.ConnectionParameters(host=RABBITMQ_HOST, heartbeat=600)
        )
        channel = connection.channel()
        channel.queue_declare(queue=QUEUE_NAME, durable=True)

        message = {
            "job_id": job_id,
            "object_name": object_name,
            "status": status,
            "event_type": f"MIGRATION_{status.upper()}",
            "findings_count": findings_count
        }

        channel.basic_publish(
            exchange="",
            routing_key=QUEUE_NAME,
            body=json.dumps(message),
            properties=pika.BasicProperties(delivery_mode=2)
        )
        connection.close()
        logger.info(f"Published {message['event_type']} event for job {job_id}")
    except Exception as e:
        logger.error(f"Failed to publish RabbitMQ event: {e}")
