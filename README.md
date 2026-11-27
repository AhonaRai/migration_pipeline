# ABAP Migration Pipeline — Microservices Assignment

BITS Pilani WILP | Scalable Services | Assignment 2

## Architecture

**Core Principle:** Single Responsibility Principle — each service owns exactly one bounded context of the ABAP migration lifecycle.

```
                           ┌──────────────────────┐
   External Clients        │     API Gateway       │
   ──────────────────────► │  NGINX (port 80)      │
                           └──────────┬────────────┘
              /fetch/*    /analysis/*   /migration/*   /notification/*
                 │              │             │               │
              REST           REST          REST            REST
                 │              │             │               │
      ┌──────────▼──┐  ┌────────▼──┐  ┌──────▼──────┐  ┌───▼───────────┐
      │ Code Fetch  │  │ Analysis  │  │  Migration  │  │ Notification  │
      │  Service    │  │  Service  │  │   Service   │  │   Service     │
      │ :8001/:50051│  │   :8002   │  │    :8003    │  │    :8004      │
      └──────────┬──┘  └────────┬──┘  └──────┬──────┘  └───┬───────────┘
                 │              │             │              │
              Postgres       Postgres    ┌────┴─────┐     Postgres
           code_fetch_db   analysis_db   │          │  notification_db
                                         │          │
                             Step 1: gRPC (port 50051)
                             ◄────────────┘
                             (fetches ABAP source code)
                                         │
                             Step 2: REST + Circuit Breaker
                             ────────────► analysis-service
                             (ATC compliance check)
                                         │
                             Step 3: AMQP async publish
                             ────────────► RabbitMQ
                                          └──► notification-service
                                         │
                                      Postgres
                                    migration_db
```

**Three communication forms used:**

| Interaction | Protocol | Why |
|---|---|---|
| migration → code-fetch | gRPC (port 50051) | Binary protocol, strongly-typed `.proto` contract, efficient for internal structured data |
| migration → analysis | REST + circuit breaker | Synchronous; needs result immediately; circuit breaker provides fallback if analysis is down |
| migration → notification | AMQP (RabbitMQ) | Async; notification delivery must not block the migration response |

## Services

| Service | Ports | Responsibility | Data Store |
|---|---|---|---|
| code-fetch-service | 8001 (REST), 50051 (gRPC) | Stores and serves ABAP source objects | PostgreSQL: code_fetch_db |
| analysis-service | 8002 | Runs ATC compatibility checks on ABAP code | PostgreSQL: analysis_db |
| migration-service | 8003 | Orchestrates migration: gRPC fetch → REST analysis → AMQP publish | PostgreSQL: migration_db |
| notification-service | 8004 | Consumes migration events from RabbitMQ, persists notifications | PostgreSQL: notification_db |

## Quick Start (Docker Compose)

```bash
# 1. Clone and enter the project
cd abap-migration-pipeline

# 2. Copy environment file
cp .env.example .env

# 3. Start everything with one command
docker compose up --build

# 4. Verify all services are healthy
curl http://localhost/health                        # API Gateway
curl http://localhost/fetch/health                  # Code Fetch Service
curl http://localhost/analysis/health               # Analysis Service
curl http://localhost/migration/health              # Migration Service
curl http://localhost/notification/health           # Notification Service
```

## Demo Walkthrough

### 1. List available ABAP objects
```bash
curl http://localhost/fetch/objects
```

### 2. Trigger a migration (object_id 1 = Z_LEGACY_REPORT)
```bash
curl -X POST http://localhost/migration/migrate \
  -H "Content-Type: application/json" \
  -d '{"object_id": 1}'
```

### 3. Check migration job result
```bash
curl http://localhost/migration/jobs/1
```

### 4. Check notifications (async — may take 1-2 seconds)
```bash
curl http://localhost/notification/notifications
```

### 5. Check circuit breaker status
```bash
curl http://localhost/migration/circuit-breaker/status
```

## Failure Demonstrations

### (a) Circuit Breaker Demo

```bash
# Terminal 1 — poll circuit breaker state (macOS compatible)
while true; do clear; curl -s http://localhost/migration/circuit-breaker/status | python3 -m json.tool; sleep 2; done

# Terminal 2 — stop the analysis service (simulates failure)
docker compose stop analysis-service

# Terminal 3 — send 3+ migration requests (breaker opens after 3 failures)
for i in 1 2 3 4; do
  curl -s -X POST http://localhost/migration/migrate \
    -H "Content-Type: application/json" \
    -d '{"object_id": 1}' | python3 -m json.tool
  sleep 1
done

# After 3 failures: "analysis_fallback": true, circuit breaker state: open
# Restart to show recovery (wait 30s after starting for reset_timeout)
docker compose start analysis-service
```

**Config:** fail_max=3 | reset_timeout=30s | fallback="Manual review required"

### (b) Kubernetes Self-Healing Demo

```bash
# Terminal 1 — watch pods
kubectl get pods -n abap-migration -w

# Terminal 2 — kill one migration-service pod
kubectl delete pod -n abap-migration \
  $(kubectl get pods -n abap-migration -l app=migration-service -o jsonpath='{.items[0].metadata.name}')

# Observe: Kubernetes ReplicaSet immediately schedules a replacement pod.
# The Deployment's desired replica count (2) is maintained automatically.
# Requests continue being served by the surviving replica during restart.
```

## Kubernetes Deployment

```bash
# Prerequisites: minikube running, images pushed to Docker Hub

# Update image tags in k8s manifests to your Docker Hub username
# then apply all manifests:
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/secret.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/rabbitmq/
kubectl apply -f k8s/code-fetch/
kubectl apply -f k8s/analysis/
kubectl apply -f k8s/migration/
kubectl apply -f k8s/notification/
kubectl apply -f k8s/nginx/

# Access via minikube
minikube service nginx-gateway -n abap-migration
```

## Pushing Images to Docker Hub

```bash
# Replace 'yourusername' with your Docker Hub username
export DOCKER_USERNAME=yourusername

docker build -t $DOCKER_USERNAME/code-fetch-service:1.0.0 ./services/code-fetch-service
docker build -t $DOCKER_USERNAME/analysis-service:1.0.0   ./services/analysis-service
docker build -t $DOCKER_USERNAME/migration-service:1.0.0  ./services/migration-service
docker build -t $DOCKER_USERNAME/notification-service:1.0.0 ./services/notification-service

docker push $DOCKER_USERNAME/code-fetch-service:1.0.0
docker push $DOCKER_USERNAME/analysis-service:1.0.0
docker push $DOCKER_USERNAME/migration-service:1.0.0
docker push $DOCKER_USERNAME/notification-service:1.0.0
```

## RabbitMQ Management UI

Access at: http://localhost:15672 (guest/guest)
Queue to watch: `migration_events`
