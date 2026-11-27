import os
import json
import time
import pika
import logging
import threading
from app.database import SessionLocal
from app.models import Notification

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
QUEUE_NAME = "migration_events"

logger = logging.getLogger(__name__)


def save_notification(event: dict):
    db = SessionLocal()
    try:
        status = event.get("status", "UNKNOWN")
        findings_count = event.get("findings_count", 0)

        if status == "COMPLETED":
            message = (
                f"Migration of '{event['object_name']}' completed successfully. "
                f"{findings_count} ATC finding(s) flagged for review."
            )
        else:
            message = f"Migration of '{event['object_name']}' FAILED. Manual intervention required."

        notif = Notification(
            job_id=event["job_id"],
            object_name=event["object_name"],
            event_type=event["event_type"],
            status=status,
            message=message,
            findings_count=findings_count
        )
        db.add(notif)
        db.commit()
        logger.info(f"Saved notification for job {event['job_id']} — {event['event_type']}")
    except Exception as e:
        logger.error(f"Failed to save notification: {e}")
        db.rollback()
    finally:
        db.close()


def consume():
    # Retry connection until RabbitMQ is ready
    while True:
        try:
            connection = pika.BlockingConnection(
                pika.ConnectionParameters(host=RABBITMQ_HOST, heartbeat=600)
            )
            channel = connection.channel()
            channel.queue_declare(queue=QUEUE_NAME, durable=True)
            channel.basic_qos(prefetch_count=1)

            def callback(ch, method, properties, body):
                try:
                    event = json.loads(body)
                    save_notification(event)
                    ch.basic_ack(delivery_tag=method.delivery_tag)
                except Exception as e:
                    logger.error(f"Error processing message: {e}")
                    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

            channel.basic_consume(queue=QUEUE_NAME, on_message_callback=callback)
            logger.info("Notification consumer started. Waiting for messages...")
            channel.start_consuming()
        except Exception as e:
            logger.warning(f"RabbitMQ connection failed: {e}. Retrying in 5s...")
            time.sleep(5)


def start_consumer_thread():
    thread = threading.Thread(target=consume, daemon=True)
    thread.start()
    logger.info("RabbitMQ consumer thread started")
