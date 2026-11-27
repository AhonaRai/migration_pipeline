# Presentation Outline — ABAP Migration Pipeline
## Scalable Services Assignment 2 | BITS Pilani WILP
### Total time: 10–12 minutes

---

## Slide 1 — Title (30 sec)
**ABAP S/4HANA Migration Pipeline**
*A Microservices-Based Automated Code Migration System*

- Student: I578405
- BITS Pilani WILP | Scalable Services | Assignment 2
- Deadline: 5 December 2026

---

## Slide 2 — Domain & Problem (1 min)
**What problem does this solve?**

- Enterprises running SAP ECC have thousands of ABAP programs
- SAP S/4HANA Cloud enforces strict compatibility rules — `SELECT *`, `MOVE`, classic `WRITE` are deprecated
- Manually reviewing and fixing each program is error-prone and slow
- This pipeline **automates** the scan → fix → notify cycle

**Why microservices?**
Each phase (fetch, analyse, migrate, notify) has different failure modes and scaling needs. SRP at the service boundary.

---

## Slide 3 — Architecture Diagram (1.5 min)
*(Show the architecture diagram from README)*

**Key points to explain:**
- NGINX API Gateway — single entry point, routes by path prefix
- 4 services, each with its own PostgreSQL database
- **Three communication forms** (the unique part):
  - Migration → Code Fetch: **gRPC** (port 50051, binary protocol, .proto contract)
  - Migration → Analysis: **REST** (httpx, with circuit breaker)
  - Migration → Notification: **AMQP** (RabbitMQ, async publish/consume)

---

## Slide 4 — Single Responsibility Principle (1 min)
**Core principle: SRP at the service boundary**

| Service | Owns exactly |
|---|---|
| Code Fetch | ABAP object storage and retrieval |
| Analysis | ATC compatibility rule evaluation |
| Migration | Job orchestration + code transformation |
| Notification | Event consumption + notification persistence |

- Each has its own DB — no shared schema
- Stopping any one service does not crash the others
- Circuit breaker ensures migration completes even when analysis is down

---

## Slide 5 — Communication Forms (1.5 min)
**Why three different protocols?**

**gRPC (migration → code-fetch)**
- Fetching source code is a fixed-schema internal call
- Protocol Buffers: binary, smaller than JSON
- `.proto` file compiled into Python stubs at Docker build time — contract mismatch caught at build, not runtime

**REST + Circuit Breaker (migration → analysis)**
- Analysis result needed immediately (synchronous)
- pybreaker: fail_max=3, reset_timeout=30s
- After 3 failures: breaker opens, fallback activates, job still completes

**AMQP — RabbitMQ (migration → notification)**
- Notification delivery must not block the migration response
- Durable queue — no message lost if notification-service restarts
- Consumer processes events at its own pace

---

## Slide 6 — Docker (1 min)
**Before Docker vs After Docker**

| Aspect | Without Docker | With Docker |
|---|---|---|
| Setup | Install Python × 4, PostgreSQL × 4, RabbitMQ, NGINX manually | `docker compose up --build` |
| Time | ~38 minutes of manual steps | ~3 minutes |
| Consistency | "Works on my machine" | Same image on laptop and Kubernetes |

**Key Dockerfile decisions:**
- `python:3.12-slim` — not Alpine (musl breaks psycopg2/pika wheels), not full (700MB larger)
- `requirements.txt` copied before app code — Docker layer cache means no reinstall unless deps change
- Proto compilation in Dockerfile: `grpc_tools.protoc` generates Python stubs at build time

---

## Slide 7 — Kubernetes Deployment (1 min)
**What's deployed:**
- Namespace: `abap-migration`
- 1 Deployment + Service per application service (4 app + 4 DB + RabbitMQ + NGINX)
- migration-service: **replicas: 2** (self-healing demo)
- ConfigMap for URLs; Secret for DB credentials
- Liveness + readiness probes on `/health` for all services
- PersistentVolumeClaims for all 4 databases
- Images from Docker Hub: `ahona2003/[service]:1.0.0`

**Service Registry:** Kubernetes CoreDNS — services find each other by name (`analysis-service:8002`), not IP

---

## Slide 8 — Live Demo: Circuit Breaker (2 min)
*(Run commands live or show screenshots)*

**Step 1:** Show healthy state
```bash
curl http://localhost/migration/circuit-breaker/status
# → state: closed, fail_count: 0
```

**Step 2:** Kill analysis-service, send 3 requests
```bash
docker stop analysis-service
# send 3 migrations → analysis_fallback: true, findings_count: 0
curl http://localhost/migration/circuit-breaker/status
# → state: open
```

**Step 3:** Recovery
```bash
docker start analysis-service
# wait 32 seconds, send one migration
# → state: closed, analysis_fallback: false, findings_count: 3
```

**Key message:** Service degraded gracefully — migrations kept completing with a fallback. No crash.

---

## Slide 9 — Live Demo: Kubernetes Self-Healing (1 min)
*(Run commands live or show screenshots)*

```bash
# Terminal 1 — watch
kubectl get pods -n abap-migration -w

# Terminal 2 — delete both migration pods
kubectl delete pod -n abap-migration -l app=migration-service --wait=false
```

Watch Terminal 1: `Terminating → ContainerCreating → Running`

Then prove service still works:
```bash
curl -X POST http://127.0.0.1:PORT/migration/migrate -d '{"object_id": 1}'
# → status: COMPLETED
```

**Key message:** Kubernetes ReplicaSet detected desired=2, actual=0 and immediately scheduled 2 new pods. Zero downtime.

---

## Slide 10 — Summary & Q&A (30 sec)

**What was demonstrated:**
- SRP across 4 services with isolated data stores
- All 3 communication forms: gRPC + REST + AMQP
- All 4 architectural components: API Gateway + Service Registry + Message Queue + Circuit Breaker
- Docker one-command deployment
- Kubernetes self-healing with 2 replicas

**Questions?**

---

## Speaker Notes — Likely Questions

**Q: Why gRPC instead of REST for code-fetch?**
A: The call has a fixed schema — object ID in, source code out. gRPC enforces that schema at build time via the .proto file. Protocol Buffers is also more efficient for text-heavy payloads. And it lets us demonstrate all three communication forms the faculty required.

**Q: Why RabbitMQ over Kafka?**
A: Pipeline throughput is bounded by ABAP objects (thousands, not millions/second). RabbitMQ's acknowledgement model gives exactly-once delivery with less operational overhead than Kafka (no ZooKeeper, no topic replication config). Kafka would be justified only if we needed event replay or massive fan-out.

**Q: What happens if RabbitMQ goes down during migration?**
A: The pika publish call catches the exception and logs it. The migration job status is unaffected — it still saves as COMPLETED. The notification is lost in this case. In production, we'd add publisher confirms and a dead-letter queue.

**Q: Why is pybreaker per-process instead of distributed?**
A: For this assignment, each migration-service replica has its own breaker counter. A distributed counter (Redis) would coordinate state across replicas. Per-process is demonstrably sufficient here and keeps the dependency footprint minimal.

**Q: What does the .proto file do?**
A: It defines the contract — `GetObject` takes an `ObjectRequest(object_id)` and returns an `ABAPObject` with id, name, type, source_code, status. At Docker build time, `grpc_tools.protoc` compiles this into two Python files — message classes and client/server stubs. Neither service can compile if the proto is invalid.
