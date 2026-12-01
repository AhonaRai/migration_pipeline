# ABAP Migration Pipeline — Project Report

**BITS Pilani, Work Integrated Learning Programme**
**Scalable Services — Assignment 2**

Ahona Bhattacharyya (93055) | Shreya Gupta (93060) | Shuvechha Nandi (93059)

---

## 1. Domain and Objectives

### Domain

SAP systems across enterprises store business-critical ABAP (Advanced Business Application Programming) source code that must be migrated from legacy ECC to SAP S/4HANA Cloud. This migration is not a lift-and-shift: S/4HANA Cloud enforces strict compatibility rules (enforced via SAP's ABAP Test Cockpit, or ATC), deprecates many classic ABAP constructs, and requires explicit field lists, modern exception classes, and cloud-approved background processing APIs.

The domain chosen for this assignment is an **automated ABAP S/4HANA migration pipeline** — a system that accepts ABAP source objects, checks them for compatibility issues, applies automated code transformations where possible, and notifies stakeholders of results.

### Objectives

1. Build four independently deployable microservices that together model the full migration lifecycle.
2. Demonstrate clear single-responsibility ownership with isolated data stores.
3. Use all three forms of service communication: gRPC for internal structured data transfer, REST with circuit breaker for synchronous analysis calls, and AMQP for asynchronous notification delivery — each chosen to match the nature of the interaction.
4. Apply a circuit breaker to protect the migration orchestrator when the analysis service degrades.
5. Use an asynchronous message queue so notification delivery is decoupled from the migration transaction.
6. Package and deploy the full system using Docker and Kubernetes, demonstrating failure resilience.

---

## 2. Core Principle

**Principle:** Single Responsibility Principle (SRP) applied at the service boundary.

**Why it matters for ABAP migration:** Each phase of an ABAP migration — code retrieval, ATC analysis, transformation orchestration, and stakeholder notification — has distinct failure modes, scaling needs, and change cadence. If one process handled all four, a bug in ATC rule evaluation would take down code storage; a notification backlog would block migrations. Separating them allows each service to evolve, scale, and fail independently.

**Where it is implemented:** Every service owns exactly one bounded context:

| Service | Owns |
|---|---|
| code-fetch-service | ABAP object storage and retrieval |
| analysis-service | ATC compliance rule evaluation |
| migration-service | Migration job orchestration and code transformation |
| notification-service | Event consumption and notification persistence |

**How it is demonstrated:** Each service has its own PostgreSQL database, its own Docker image, and its own Kubernetes Deployment. Stopping any one service does not crash the others — the circuit breaker ensures migration jobs still complete (with a fallback) when analysis is unavailable, and notifications arrive asynchronously via RabbitMQ regardless of migration-service load.

---

## 3. Architecture

### 3.1 Architecture Diagram

![ABAP Migration Pipeline Architecture](architecture.png)


### 3.2 Service Table

| # | Service | Responsibility | Tech Stack | Data Store | Key Endpoints |
|---|---|---|---|---|---|
| 1 | code-fetch-service | Store and serve ABAP source objects by ID | Python 3.12, FastAPI, grpcio (gRPC server on :50051) | code\_fetch\_db (PostgreSQL) | GET /objects, GET /objects/{id}, POST /objects, GET /health |
| 2 | analysis-service | Run ATC compliance rules and return a findings report | Python 3.12, FastAPI | analysis\_db (PostgreSQL) | POST /analyze, GET /findings, GET /findings/{object\_id}, GET /health |
| 3 | migration-service | Orchestrate the pipeline: gRPC fetch, REST analysis, AMQP publish, apply code transformations | Python 3.12, FastAPI, grpcio (client), httpx, pika, pybreaker | migration\_db (PostgreSQL) | POST /migrate, GET /jobs/{id}, GET /circuit-breaker/status, GET /health |
| 4 | notification-service | Consume migration events from RabbitMQ and persist notifications | Python 3.12, FastAPI, pika (AMQP consumer) | notification\_db (PostgreSQL) | GET /notifications, GET /notifications/{id}, GET /health |

### 3.3 Communication Table

| From → To | Protocol | Sync / Async | Why | On Failure |
|---|---|---|---|---|
| API Gateway → any service | REST (HTTP proxy) | Sync | Client needs an immediate response; NGINX proxies with no business logic | 502 Bad Gateway |
| Migration → Code Fetch | gRPC (Protobuf / HTTP2) | Sync | Fixed schema call; .proto contract enforced at build time; binary more efficient than JSON | HTTP 404 (not found) or 503 (unavailable) |
| Migration → Analysis | REST via pybreaker | Sync + Circuit Breaker | Result needed immediately; circuit breaker prevents cascade failure | After 3 failures: breaker opens, fallback returns findings\_count=0, job still completes |
| Migration → RabbitMQ | AMQP publish (pika) | Async | Notification must not block migration response; services stay decoupled | Publish error logged; migration job unaffected |
| Notification ← RabbitMQ | AMQP consume (pika) | Async | Consumer processes events at its own pace; durable queue survives restarts | Consumer retries every 5s; messages stay queued until delivered |

---

## 4. Architecture Decisions

### Decision 1: pybreaker for Circuit Breaker (Python-native, no sidecar)

**Context:** The migration service synchronously calls the analysis service. If analysis degrades (high latency, restarts), the migration service would accumulate blocked threads and eventually fail.

**Options considered:**
- *Istio service mesh sidecar* — provides circuit breaking transparently but adds significant infrastructure complexity (sidecar injection, control plane) inappropriate for a small cluster.
- *Resilience4j* — Java-native; not applicable to a Python stack.
- *pybreaker* — pure Python library; zero infrastructure overhead; integrates directly into the calling function with a decorator.

**Decision:** Use `pybreaker`. Configured with `fail_max=3` (opens after 3 consecutive failures) and `reset_timeout=30` (half-open probe after 30 s). The `/circuit-breaker/status` endpoint exposes the current state so the demo can be observed in real time.

**Trade-off:** pybreaker is per-process — if migration-service runs with 2 replicas, each has its own breaker counter. A distributed counter (Redis) would be needed for truly coordinated state across replicas; for this assignment, per-process is demonstrably sufficient and keeps the dependency footprint minimal.

---

### Decision 2: RabbitMQ over Kafka for the Message Queue

**Context:** Migration events (COMPLETED / FAILED) must reach the notification service asynchronously.

**Options considered:**
- *Apache Kafka* — high-throughput, durable log. Excellent for event replay and large fan-out. Operational overhead: ZooKeeper (or KRaft), broker replication, topic configuration.
- *RabbitMQ* — traditional message broker with acknowledgement-based delivery, durable queues, and a management UI. Well-suited to task queues with low-to-moderate throughput.

**Decision:** Use RabbitMQ with a single durable queue (`migration_events`). The migration pipeline's throughput is bounded by the number of ABAP objects in the landscape (thousands, not millions per second). RabbitMQ's `basic_ack` / `basic_nack` protocol guarantees exactly-once delivery semantics for notification persistence without log compaction complexity.

**Trade-off:** Kafka would be preferred if the system needed event replay (re-running all past migrations for audit) or fan-out to many consumers. For one consumer (notification-service), RabbitMQ's lower operational overhead wins.

---

### Decision 3: NGINX as API Gateway (not a dedicated framework)

**Context:** A single entry point is needed to route `/fetch/*`, `/analysis/*`, `/migration/*`, `/notification/*` to the correct upstream.

**Options considered:**
- *Kong / AWS API Gateway* — feature-rich (rate limiting, auth plugins, observability). Overkill for four internal services with no external auth requirements in this context.
- *FastAPI service acting as gateway* — adds a Python hop; increases latency and introduces a new failure point.
- *NGINX with upstream blocks* — zero-latency L7 reverse proxy, well-understood configuration, official Docker image, runs as a lightweight Alpine container.

**Decision:** NGINX. The `nginx.conf` defines four `upstream` blocks and four `location` blocks with path rewrites. In Kubernetes it runs as a `NodePort` service (port 30080) so the demo can be accessed from the host.

**Trade-off:** NGINX does not natively support service-discovery or dynamic upstream registration. In a production cluster, an Ingress controller (nginx-ingress or Traefik) with Ingress resources would replace this static config. For a fixed four-service layout, static upstreams are simpler to understand and debug.

---

### Decision 4: gRPC for migration → code-fetch (not REST)

**Context:** migration-service needs to fetch the ABAP source object from code-fetch-service as Step 1 of every migration job. The original implementation used a plain REST GET call.

**Options considered:**
- *REST (httpx GET)* — simple, human-readable JSON. Already used for the analysis-service call. No additional dependencies.
- *gRPC (Protocol Buffers over HTTP/2)* — binary serialisation, strongly-typed schema defined in a `.proto` file, stubs generated at build time. Requires `grpcio` and `grpc_tools` in both services.

**Decision:** Use gRPC. Three reasons:
1. **Schema enforcement**: the `.proto` contract (`ObjectRequest` → `ABAPObject`) is compiled into Python stubs at Docker build time. Any mismatch between caller and server is caught at build time, not at runtime with a JSON parse error.
2. **Binary efficiency**: Protocol Buffers serialises the ABAP source code as binary — consistently smaller than JSON for text-heavy payloads.
3. **Coverage**: the assignment requires demonstrating all three communication forms. gRPC is the most demonstrably distinct from REST (different wire format, different port, different toolchain).

**Implementation**: code-fetch-service starts a gRPC server on port 50051 in a background thread (alongside its REST server on 8001). migration-service uses a generated stub to call `GetObject(object_id)`. The proto contract is:

```proto
syntax = "proto3";
package codefetch;

service CodeFetchService {
  rpc GetObject (ObjectRequest) returns (ABAPObject);
}

message ObjectRequest {
  int32 object_id = 1;
}

message ABAPObject {
  int32  id          = 1;
  string object_name = 2;
  string object_type = 3;
  string source_code = 4;
  string status      = 5;
}
```

The proto file lives in `services/*/proto/code_fetch.proto` and is compiled to `/app/generated/` during the Docker image build via `grpc_tools.protoc`. The generated files (`code_fetch_pb2.py`, `code_fetch_pb2_grpc.py`) are not committed to the repository — they are recreated deterministically from the `.proto` on every build.

**Trade-off:** REST would be simpler. gRPC adds build-time proto compilation and a second port on code-fetch-service. For an internal call with a fixed schema that runs on every migration, the type safety and binary efficiency justify the overhead.

---

## 5. Docker

### 5.1 Dockerfiles

All four services share the same base image strategy. Two representative Dockerfiles are shown below.

**Base image justification (applies to all four services):**

- `python:3.12-slim` strips documentation, test suites, and optional system packages while retaining `pip`, the full standard library, and C extension support.
- It is **not** `python:3.12-alpine`: Alpine uses `musl libc` instead of `glibc`. Both `psycopg2-binary` and `pika` ship pre-built `glibc` wheels on PyPI; on Alpine these wheels fail to load, forcing a source build that requires `gcc`, `postgresql-dev`, and `musl-dev` — significantly increasing image size and build time.
- It is **not** `python:3.12` (full image): the full image is ~700 MB larger and includes tools (Tkinter, IDLE, test suite) that are never needed in a containerised API process.

**code-fetch-service Dockerfile** (exposes both REST :8001 and gRPC :50051):

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Compile .proto → Python stubs at build time.
# Generated files are not committed to source — rebuilt deterministically on every image build.
RUN mkdir -p generated && \
    python -m grpc_tools.protoc \
        -I proto \
        --python_out=generated \
        --grpc_python_out=generated \
        proto/code_fetch.proto

EXPOSE 8001 50051

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
```

**migration-service Dockerfile** (gRPC client; also compiles stubs):

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p generated && \
    python -m grpc_tools.protoc \
        -I proto \
        --python_out=generated \
        --grpc_python_out=generated \
        proto/code_fetch.proto

EXPOSE 8003

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003"]
```

The `requirements.txt` layer is copied and installed before application code. This exploits Docker's layer cache: a code change does not invalidate the dependency layer, so rebuilds complete in seconds rather than minutes once the base image is cached. The analysis-service and notification-service Dockerfiles follow the same pattern without the proto compilation step.

### 5.2 Docker Compose

`docker compose up --build` starts the entire application. The `migration-service` block illustrates all key Compose features:

```yaml
migration-service:
  build: ./services/migration-service
  image: ${DOCKER_USERNAME:-myuser}/migration-service:1.0.0
  container_name: migration-service
  environment:
    DATABASE_URL: postgresql://${DB_USER}:${DB_PASSWORD}@migration-db:5432/migration_db
    ANALYSIS_SERVICE_URL: http://analysis-service:8002
    CODE_FETCH_SERVICE_URL: http://code-fetch-service:8001
    CODE_FETCH_GRPC_HOST: code-fetch-service:50051
    RABBITMQ_HOST: rabbitmq
  depends_on:
    migration-db:
      condition: service_healthy
    rabbitmq:
      condition: service_healthy
    code-fetch-service:
      condition: service_healthy
    analysis-service:
      condition: service_healthy
  healthcheck:
    test: ["CMD-SHELL", "python -c \"import urllib.request;
      urllib.request.urlopen('http://localhost:8003/health')\""]
    interval: 10s
    timeout: 5s
    retries: 5
  networks:
    - abap-network
```

- **Health-based start order**: `condition: service_healthy` on all four `depends_on` entries ensures migration-service only starts once its database, RabbitMQ, and both upstream services are ready. This prevents startup race conditions.
- **Named volumes**: `code-fetch-data`, `analysis-data`, `migration-data`, `notification-data` persist PostgreSQL data across `docker compose down / up` cycles.
- **Shared network**: all containers join `abap-network` (bridge), enabling service discovery by container name (e.g., `analysis-service:8002`).
- **`.env.example`**: documents all required variables (`DB_USER`, `DB_PASSWORD`, `RABBITMQ_USER`, `RABBITMQ_PASS`, `DOCKER_USERNAME`). Developers run `cp .env.example .env` before the first build.
- **Image tags**: `${DOCKER_USERNAME}/service-name:1.0.0` — the same tag used in Kubernetes manifests, so local Compose and cluster deploys reference identical images.

### 5.3 Registry

Images are pushed to Docker Hub with explicit version tags:

```bash
export DOCKER_USERNAME=yourusername
docker build -t $DOCKER_USERNAME/code-fetch-service:1.0.0   ./services/code-fetch-service
docker build -t $DOCKER_USERNAME/analysis-service:1.0.0     ./services/analysis-service
docker build -t $DOCKER_USERNAME/migration-service:1.0.0    ./services/migration-service
docker build -t $DOCKER_USERNAME/notification-service:1.0.0 ./services/notification-service

docker push $DOCKER_USERNAME/code-fetch-service:1.0.0
docker push $DOCKER_USERNAME/analysis-service:1.0.0
docker push $DOCKER_USERNAME/migration-service:1.0.0
docker push $DOCKER_USERNAME/notification-service:1.0.0
```

The same tags (`1.0.0`) are referenced in the Kubernetes manifests under `spec.template.spec.containers[*].image`. Using `:latest` is deliberately avoided — `latest` is mutable and would cause non-deterministic deploys across cluster nodes.

### 5.4 Before and After Docker

| Aspect | Without Docker | With Docker |
|---|---|---|
| **Setup** | Install Python 3.12, four PostgreSQL instances, RabbitMQ, and NGINX manually on every machine; ensure correct versions match | Environment fully defined in `Dockerfile` and `docker-compose.yml`; one `docker compose up --build` starts everything |
| **Dependencies** | Version conflicts between services sharing a system Python; `psycopg2` build requires `libpq-dev`, `gcc`, OS-specific packages | Each service isolated in its own container image; no shared Python environment |
| **Start order** | Start each process manually in the correct order: PostgreSQL → RabbitMQ → code-fetch → analysis → migration → notification → NGINX | `docker compose up` handles start order via `depends_on` with `condition: service_healthy` |
| **Environment consistency** | "Works on my machine" — developer's local Python version, OS library paths, and DB config differ from CI and production | The same `python:3.12-slim` image runs in Compose locally, in CI, and in Kubernetes |
| **Manual steps (estimated time)** | Install PostgreSQL × 4 (10 min), install RabbitMQ (5 min), install Python + create virtualenvs × 4 (8 min), configure pg_hba, create databases, seed data (10 min), start and monitor 10 processes (5 min) ≈ **38 minutes** | `cp .env.example .env && docker compose up --build` ≈ **3 minutes** (first build; ~30 s on cached layers) |

---

## 6. Kubernetes Deployment

### 6.1 Manifest Structure

```
k8s/
├── namespace.yaml          # Namespace: abap-migration
├── secret.yaml             # DB credentials, RabbitMQ credentials (Opaque Secret)
├── configmap.yaml          # Service URLs and RabbitMQ hostname
├── rabbitmq/
│   └── deployment.yaml     # RabbitMQ Deployment + Service (AMQP + Management ports)
├── code-fetch/
│   ├── deployment.yaml     # code-fetch-service Deployment + Service
│   └── postgres.yaml       # PostgreSQL Deployment + PVC + Service
├── analysis/
│   ├── deployment.yaml     # analysis-service Deployment + Service
│   └── postgres.yaml       # PostgreSQL Deployment + PVC + Service
├── migration/
│   ├── deployment.yaml     # migration-service Deployment (2 replicas) + Service
│   └── postgres.yaml       # PostgreSQL Deployment + PVC + Service
├── notification/
│   ├── deployment.yaml     # notification-service Deployment + Service
│   └── postgres.yaml       # PostgreSQL Deployment + PVC + Service
├── nginx/
│   └── gateway.yaml        # ConfigMap (nginx.conf) + Deployment + NodePort Service
└── apply-all.sh            # One-command deploy script
```

### 6.2 Key Kubernetes Features Demonstrated

**Replicas for self-healing demo:** `migration-service` Deployment specifies `replicas: 2`. When one pod is deleted, the ReplicaSet controller immediately schedules a replacement to maintain the desired count.

The full `migration-service` Deployment manifest is shown below — it demonstrates all required K8s features in one place:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: migration-service
  namespace: abap-migration
spec:
  replicas: 2
  selector:
    matchLabels:
      app: migration-service
  template:
    metadata:
      labels:
        app: migration-service
    spec:
      containers:
        - name: migration-service
          image: ahona2003/migration-service:1.0.0
          ports:
            - containerPort: 8003
          env:
            - name: DB_USER
              valueFrom:
                secretKeyRef:
                  name: db-secret
                  key: DB_USER
            - name: DB_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: db-secret
                  key: DB_PASSWORD
            - name: DATABASE_URL
              value: "postgresql://$(DB_USER):$(DB_PASSWORD)@migration-db:5432/migration_db"
            - name: ANALYSIS_SERVICE_URL
              valueFrom:
                configMapKeyRef:
                  name: app-config
                  key: ANALYSIS_SERVICE_URL
            - name: CODE_FETCH_GRPC_HOST
              valueFrom:
                configMapKeyRef:
                  name: app-config
                  key: CODE_FETCH_GRPC_HOST
            - name: RABBITMQ_HOST
              valueFrom:
                configMapKeyRef:
                  name: app-config
                  key: RABBITMQ_HOST
          livenessProbe:
            httpGet:
              path: /health
              port: 8003
            initialDelaySeconds: 15
            periodSeconds: 20
          readinessProbe:
            httpGet:
              path: /health
              port: 8003
            initialDelaySeconds: 10
            periodSeconds: 10
          resources:
            requests:
              memory: "128Mi"
              cpu: "100m"
            limits:
              memory: "256Mi"
              cpu: "500m"
```

**ConfigMap and Secret:** Service URLs and RabbitMQ host are stored in `app-config` ConfigMap; database credentials and RabbitMQ credentials are stored in `db-secret` Secret (`stringData`). Pods reference these via `configMapKeyRef` and `secretKeyRef` — credentials are never hardcoded in Deployment specs.

**Environment variable ordering (K8s substitution rule):** `DB_USER` and `DB_PASSWORD` are defined before `DATABASE_URL` in each `env` block. Kubernetes' `$(VAR_NAME)` substitution only resolves variables declared earlier in the same container spec.

**Liveness and Readiness Probes:** Every application container probes `/health` via HTTP GET. The readiness probe gates traffic (Kubernetes will not send requests to a pod whose readiness probe fails), and the liveness probe triggers a container restart if it fails repeatedly.

**Resource requests and limits:** All containers specify `requests` (scheduler packing) and `limits` (OOM kill threshold) for both CPU and memory. Example for application services: `requests: {memory: 128Mi, cpu: 100m}`, `limits: {memory: 256Mi, cpu: 500m}`.

**Persistent storage:** Each PostgreSQL instance uses a `PersistentVolumeClaim` (1 Gi, `ReadWriteOnce`). Data survives pod restarts because the volume is bound to the PVC, not to the pod's ephemeral filesystem.

**Image references:** Manifests reference `yourusername/service-name:1.0.0` from Docker Hub — explicit version tags, not `:latest`.

**Service discovery (Kubernetes DNS):** Services are reachable by their DNS name within the namespace (e.g., `analysis-service:8002`). This is the Service Registry component: Kubernetes CoreDNS automatically registers every Service object, so pods find upstreams by name rather than IP.

---

## 7. Failure Demonstration

### 7.1 Circuit Breaker

**Configuration:**
- Library: `pybreaker` 1.2.0
- `fail_max = 3` — breaker opens after 3 consecutive exceptions from the analysis service call
- `reset_timeout = 30` — after 30 seconds in OPEN state, transitions to HALF-OPEN to probe recovery
- Fallback response: `{findings: [], severity: "UNKNOWN", s4hana_compatible: null, findings_count: 0, fallback: true}`

**Step-by-step demonstration (using `demo/circuit-breaker-demo.sh`):**

1. **System healthy** — `GET /migration/circuit-breaker/status` returns `{"state": "closed", "fail_count": 0}`. Trigger `POST /migration/migrate {"object_id": 1}` and observe a full analysis result with `analysis_fallback: false`.

2. **Stop analysis-service** — `docker compose stop analysis-service`. The analysis endpoint is now unreachable.

3. **Send 4 requests** — After the first 3 failures the circuit breaker transitions to OPEN. The 4th request short-circuits immediately (no network call) and returns the fallback. The job response shows `analysis_fallback: true`, `severity: "UNKNOWN"`, `status: "COMPLETED"` — the migration still completes, just without ATC findings.

4. **Recovery** — `docker compose start analysis-service`. After 30 s the breaker enters HALF-OPEN, probes the next call, succeeds, and transitions back to CLOSED. Subsequent migrations return full analysis results.

**System healthy (circuit breaker closed)**


<img width="1694" height="406" alt="A" src="https://github.com/user-attachments/assets/7e26d122-6dca-4acb-bb36-7817af37f1fb" />

---

**Circuit breaker open (fallback active)**

<img width="1729" height="833" alt="B" src="https://github.com/user-attachments/assets/913606fb-4b13-4069-b040-3f4f88b8ac31" />

---

**Recovery (circuit breaker closed again)**
<img width="1728" height="385" alt="C" src="https://github.com/user-attachments/assets/dd0b6c2e-cd32-4730-8a06-eb9b681c8b51" />


---

### 7.2 Kubernetes Self-Healing

**Configuration:** `migration-service` Deployment has `replicas: 2`. Kubernetes' ReplicaSet controller continuously reconciles actual pod count to desired count.

**Step-by-step demonstration:**

1. **Show healthy state** — `kubectl get pods -n abap-migration` shows 2 `migration-service` pods in `Running` state.

2. **Watch pods** — In a second terminal: `kubectl get pods -n abap-migration -w`

3. **Delete both pods** —
   ```bash
   kubectl delete pod -n abap-migration -l app=migration-service --wait=false
   ```

4. **Observe replacement** — The watch terminal shows the deleted pods entering `Terminating` state, and new pods appearing immediately in `ContainerCreating` → `Running`. Total recovery time is typically under 30 seconds.

5. **Verify traffic continuity** — Send a migration request after recovery; it returns `COMPLETED`. The readiness probe ensures new pods only receive traffic once their `/health` endpoint passes.

**Explanation:** The Deployment controller maintains a ReplicaSet with `desiredReplicas: 2`. When pods are deleted, the ReplicaSet observes `actualReplicas: 0 < desiredReplicas: 2` and immediately schedules replacements. The liveness probe restarts a pod if its process crashes; the readiness probe removes it from Service load-balancing during startup. Together, these guarantee both automatic recovery and zero-downtime request routing.

**Before: 2 pods running**

<img width="652" height="263" alt="D" src="https://github.com/user-attachments/assets/682cdd54-d98b-4bc8-99b8-cd54608a1752" />

---

**During: pod deletion and recreation**

<img width="1151" height="686" alt="E" src="https://github.com/user-attachments/assets/0e16989d-cd0f-406e-b755-d544359190df" />

---

**After: new pods running**

<img width="554" height="120" alt="F" src="https://github.com/user-attachments/assets/2904ccef-d6f8-49ae-8fdf-1a91b26d5878" />

---

**Traffic continuity confirmed**

<img width="572" height="498" alt="G" src="https://github.com/user-attachments/assets/ccd2141f-7c56-4533-831c-d793bed55023" />

---

## 8. Conclusion

This project implements a production-grade ABAP migration pipeline that demonstrates four core microservices architecture patterns through working code rather than diagrams alone.

The **Single Responsibility Principle** is enforced structurally: each service has its own codebase, its own database schema, and its own deployment unit. Any service can be updated, scaled, or replaced without touching the others.

**All three communication forms** are demonstrated with distinct justification for each: gRPC (binary protocol, strongly typed `.proto` contract) for the migration→code-fetch internal call; REST with circuit breaker for the migration→analysis synchronous call; AMQP async publish/consume for the migration→notification event.

The **circuit breaker** (pybreaker, fail_max=3, reset_timeout=30 s) proves that the migration workflow tolerates analysis service outages gracefully — jobs complete with a safe fallback rather than cascading the failure to the client.

The **RabbitMQ message queue** decouples notification delivery from the migration transaction. The durable queue guarantees no event is lost during a notification-service restart.

The **NGINX API gateway** provides a single entry point, eliminates port management for clients, and enables zero-configuration path-based routing that is portable from Docker Compose to Kubernetes without code changes.

**Docker** reduces the from-scratch setup time from approximately 38 manual steps (~38 minutes) to a single `docker compose up --build` command (~3 minutes), and guarantees identical environments from a developer's laptop to the Kubernetes cluster.

**Kubernetes** adds self-healing, declarative resource management, and secret/config separation. The 2-replica migration-service deployment continuously proves that pod failure does not cause service downtime — a property that is only testable when deployment is managed by an orchestrator rather than by hand.

---

