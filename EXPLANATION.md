# ABAP Migration Pipeline — Complete End-to-End Explanation

**BITS Pilani WILP | Scalable Services | Assignment 2**
**Student: i578405**

---

# PART 1: UNDERSTANDING THE PROBLEM

## What is ABAP?

ABAP stands for **Advanced Business Application Programming**. It is a programming language created by SAP — the company that makes the software that runs the backend of most large companies (banks, airlines, manufacturers, etc.). Things like payroll, inventory, finance, and procurement all run on SAP systems.

Companies have been writing ABAP code for 20–30 years on SAP's old platform called **SAP ECC**. Now SAP has built a new, modern cloud platform called **SAP S/4HANA Cloud**, and they want everyone to migrate their old code to it.

The problem: **old ABAP code uses patterns and commands that are no longer allowed on the new platform.** You cannot just copy-paste the code — it will break.

---

## What patterns are banned on the new platform?

Here are real examples of old ABAP code that will not work on S/4HANA Cloud:

| Old Pattern (ECC) | Why it is banned | What to use instead |
|---|---|---|
| `SELECT * FROM mara` | Fetches ALL columns — wastes memory on large tables | `SELECT matnr, mbrsh FROM mara` (explicit columns) |
| `MOVE lv_x TO lv_y.` | Old-style assignment statement | `lv_y = lv_x.` (modern syntax) |
| `ADD 1 TO lv_count.` | Old arithmetic statement | `lv_count = lv_count + 1.` |
| `CALL FUNCTION 'X' IN BACKGROUND TASK` | Deprecated background processing API | Use BGMC or aRFC instead |
| `WRITE: / lv_text.` | Classic report output — does not work in cloud UI | Use ALV Grid framework |
| `MESSAGE 'Error' TYPE 'E'.` | Old error handling | Use exception classes (CX_*) |

SAP has a tool called **ABAP Test Cockpit (ATC)** that scans code and flags these violations. Our project **automates this scanning and applies fixes wherever possible**.

---

## What is the project doing?

The project is an automated pipeline that:

1. **Stores** ABAP source code objects (like a library)
2. **Scans** each object for compatibility issues using ATC-style rules
3. **Fixes** what can be fixed automatically, and flags what needs manual review
4. **Notifies** stakeholders when a migration job is done

Think of it like a **code review factory** — you drop ABAP code in one end, and you get back a report of issues plus a cleaned-up version of the code on the other end.

---

# PART 2: THE ASSIGNMENT REQUIREMENTS

The assignment has two main parts:

## Part 1 Requirements — Microservices Architecture

| Requirement | What it means |
|---|---|
| 4 services, each with one job | No service does more than one thing |
| Each service has its own database | Services do not share data storage |
| Services communicate with each other | Use all three forms: gRPC, REST, and async message queue — justify each choice |
| Use at least 2 architectural components | From: API Gateway, Service Registry, Message Queue, Circuit Breaker |
| Deploy on Kubernetes | Use a container orchestration platform |
| Demonstrate circuit breaker tripping | Show it failing gracefully |
| Demonstrate Kubernetes self-healing | Show pods restarting automatically |

## Part 2 Requirements — Docker

| Requirement | What it means |
|---|---|
| Each service has a Dockerfile | A recipe for building the container image |
| One command starts everything | `docker compose up --build` |
| Images pushed to Docker Hub | Published to a public registry |
| Show before vs after Docker | Explain what deployment looked like without it |

---

# PART 3: THE FOUR SERVICES — WHAT EACH ONE DOES

## Why split into 4 services?

This is the **core principle of the assignment: Single Responsibility Principle (SRP)**.

Imagine if one giant program did everything — scan code, store it, transform it, and send emails. If the email system breaks, the whole program crashes and no code gets scanned. If the scanning logic needs an update, you have to redeploy the entire thing.

By splitting into 4 services, each one can:
- **Fail independently** — one crashing does not take down the others
- **Scale independently** — if many migrations are happening, only scale the migration service
- **Be updated independently** — change the ATC rules without touching the notification logic

---

## Service 1: Code Fetch Service (Port 8001)

**One job:** Be the library of ABAP source code.

Think of it like a **filing cabinet**. It stores ABAP programs and lets other services retrieve them by ID.

**What it stores (pre-loaded with 4 real programs):**

| ID | Object Name | Type | What it contains |
|---|---|---|---|
| 1 | Z_LEGACY_REPORT | Report | SELECT *, WRITE statements, nested queries |
| 2 | ZCL_LEGACY_PROCESSOR | Class | MOVE statements, background function calls |
| 3 | Z_UTILITY_FM | Function Module | FIELD-SYMBOLS, ADD statements |
| 4 | Z_DATA_MIGRATOR | Report | SELECT *, ADD, WRITE, MESSAGE |

**Its API endpoints (REST over HTTP on port 8001):**
- `GET /objects` — list all stored ABAP objects
- `GET /objects/1` — get one object by ID (returns source code text)
- `POST /objects` — store a new ABAP object
- `GET /health` — health check (also reports `grpc_port: 50051`)

**Its gRPC interface (port 50051):**
In addition to the REST API, this service runs a gRPC server on port 50051. The contract is defined in `proto/code_fetch.proto` and compiled into Python stubs during the Docker image build. Migration-service calls this gRPC interface instead of the REST API when fetching source code — the binary protocol is more efficient for internal structured data transfer than JSON over HTTP.

**Its own database:** PostgreSQL database named `code_fetch_db`, table `abap_objects`

---

## Service 2: Analysis Service (Port 8002)

**One job:** Scan ABAP source code and return a list of compatibility problems.

Think of it like a **linter or spell-checker**, but for S/4HANA compatibility rules.

**How it works:**
You send it ABAP source code text. It runs 7 regular expression rules against it. It returns a findings report.

**The 7 rules it checks:**

| Rule ID | What it looks for | Severity | Can auto-fix? |
|---|---|---|---|
| S4H_001 | `SELECT *` | HIGH | No — developer must choose columns |
| S4H_002 | `CALL FUNCTION ... IN BACKGROUND TASK` | HIGH | No — different API needed |
| S4H_003 | `MOVE x TO y.` | MEDIUM | Yes — convert to `y = x.` |
| S4H_004 | `MESSAGE '...' TYPE 'E'` | MEDIUM | No — exception class needed |
| S4H_005 | `ADD x TO y.` | LOW | Yes — convert to `y = y + x.` |
| S4H_006 | `WRITE :` | HIGH | No — ALV framework needed |
| S4H_007 | `FIELD-SYMBOLS :` | LOW | No — needs compatibility review |

**What it returns:**
```
{
  findings: [ list of rule violations found ],
  severity: "HIGH",           ← worst severity found
  s4hana_compatible: false,   ← false if any HIGH findings
  findings_count: 3
}
```

**Its own database:** PostgreSQL database named `analysis_db`, table `analysis_results`

---

## Service 3: Migration Service (Port 8003)

**One job:** Orchestrate the full migration workflow. This is the brain.

Think of it like a **project manager** that calls the right people in the right order to get the job done.

**What happens when you trigger a migration (step by step):**

```
You send: POST /migrate { "object_id": 1 }

Step 1 → Calls Code Fetch Service to get the ABAP source code
         *** via gRPC (binary protocol, port 50051) ***
         gRPC is used here because: (a) it is more efficient than REST for
         internal structured data, (b) the schema is strongly typed via .proto,
         (c) it demonstrates the third communication form alongside REST and AMQP

Step 2 → Creates a job record in its database (status = IN_PROGRESS)

Step 3 → Calls Analysis Service to scan the code
         *** via REST (HTTP POST, port 8002) ***
         ⚠ This call goes through the CIRCUIT BREAKER
         If analysis is down: use fallback instead of crashing

Step 4 → Runs the transformer to auto-fix what it can:
         • MOVE x TO y.  →  y = x.
         • ADD x TO y.   →  y = y + x.
         • SELECT *      →  adds a TODO comment above the line
         • WRITE :       →  adds a TODO comment above the line

Step 5 → Updates the job record (status = COMPLETED, saves migrated code)

Step 6 → Publishes a message to RabbitMQ queue
         *** via AMQP (asynchronous, port 5672) ***
         Does not wait — returns the result to the caller immediately

Returns the result to you immediately.
```

**Its own database:** PostgreSQL database named `migration_db`, table `migration_jobs`

---

## Service 4: Notification Service (Port 8004)

**One job:** Listen to RabbitMQ and save human-readable notifications.

Think of it like an **answering machine** — it runs in the background, picks up messages as they arrive, and records them.

**How it works:**
- On startup, it launches a background thread that connects to RabbitMQ
- It listens to the queue called `migration_events`
- Every time migration-service publishes an event, this thread wakes up
- It writes a readable notification to its database
- If a migration completed: "Migration of 'Z_LEGACY_REPORT' completed successfully. 3 ATC finding(s) flagged for review."
- If a migration failed: "Migration of '...' FAILED. Manual intervention required."

**Its own database:** PostgreSQL database named `notification_db`, table `notifications`

---

# PART 4: THE FOUR ARCHITECTURAL COMPONENTS

## Component 1: API Gateway (NGINX)

**What problem it solves:**
Without a gateway, a client needs to know the port of every service: 8001, 8002, 8003, 8004. That is messy and exposes internals.

**What the gateway does:**
NGINX sits at port 80 (the standard web port) and routes traffic based on the URL path:

```
Client hits port 80 → NGINX reads the path:
  /fetch/*         →  forwards to code-fetch-service:8001
  /analysis/*      →  forwards to analysis-service:8002
  /migration/*     →  forwards to migration-service:8003
  /notification/*  →  forwards to notification-service:8004
```

The client never sees the internal ports. One entry point for everything.

---

## Component 2: gRPC (migration → code-fetch-service)

**What gRPC is:**
gRPC (Google Remote Procedure Call) is a modern communication protocol that uses:
- **Protocol Buffers (.proto files)** — a schema language that defines exactly what data is sent and received, with types enforced at compile time
- **HTTP/2** underneath — multiplexed, binary, more efficient than the text-based HTTP/1.1 used by REST
- **Code generation** — from the `.proto` file, Python client and server stubs are automatically generated at Docker build time

**Why gRPC here and not REST?**

| Aspect | REST (HTTP/1.1 + JSON) | gRPC (HTTP/2 + Protobuf) |
|---|---|---|
| Data format | JSON — human-readable text, larger payload | Binary — compact, faster to encode/decode |
| Schema | No enforced contract — client and server can drift | Strict `.proto` contract — mismatch caught at compile time |
| Best for | Public APIs, browser clients, debugging | Internal service-to-service calls with known data shapes |

Fetching ABAP source code is a pure internal call with a fixed schema (object ID in, source code text out). gRPC is the right tool — the `.proto` file makes the contract explicit and unambiguous.

**How it works in our project:**
1. `proto/code_fetch.proto` defines the service contract — one RPC method `GetObject` that takes an object ID and returns an ABAP object
2. At Docker build time, `python -m grpc_tools.protoc` compiles this into Python stub files
3. code-fetch-service runs a gRPC server on port 50051 in a background thread (alongside its REST server on 8001)
4. migration-service uses the generated stub to call `GetObject(object_id=1)` — it looks like a regular function call in Python, but the data travels as compact binary over the network

---

## Component 4: Message Queue (RabbitMQ)

**What problem it solves:**
When a migration completes, we need to notify someone. If we called the notification service directly (synchronously), and the notification service was slow or down, the migration would be delayed or fail — even though the migration itself succeeded. That is unfair coupling.

**What RabbitMQ does:**
Migration service publishes a message to a queue called `migration_events` and immediately returns its result to the client. It does not wait. The notification service picks up the message from the queue in its own time.

```
Migration Service  →  publishes to queue  →  returns result to client
                                          ↘
                              (1-2 seconds later)
                                          ↘
Notification Service  ←  picks up message  ←  saves notification
```

**Why this is called asynchronous:** The two services do not talk directly. They communicate through the queue. The notification service could be restarted, slow, or temporarily down — the message waits in the queue and is delivered when it comes back.

---

## Component 5: Circuit Breaker (pybreaker)

**What problem it solves:**
Migration service calls analysis service synchronously. If analysis service crashes, every migration request will hang for 10 seconds waiting for a timeout, then fail. If 100 requests come in simultaneously, that is 100 threads all blocked for 10 seconds. The migration service itself will run out of resources and crash too. This is called a **cascading failure**.

**What the circuit breaker does:**
It is an automatic switch that monitors the analysis service calls:

```
Normal operation:
Migration → [CLOSED breaker] → Analysis Service → result back

After 3 consecutive failures:
Migration → [OPEN breaker]  → instant fallback (no network call)
            Returns: { findings: [], severity: "UNKNOWN", fallback: true }

After 30 seconds (reset timeout):
Migration → [HALF-OPEN] → one probe attempt → success → back to CLOSED
```

**The key insight:** When the breaker is OPEN, migrations still complete — they just don't have analysis results. The job is marked `analysis_fallback: true` so developers know to review it manually later. The service **degrades gracefully** instead of crashing.

**Configuration:** `fail_max = 3` (opens after 3 failures), `reset_timeout = 30` seconds

---

## Component 6: Service Registry (Kubernetes DNS)

**What problem it solves:**
Services need to find each other. If migration-service calls analysis-service, it needs an address. That address cannot be a fixed IP — in Kubernetes, pods get new IPs every time they restart.

**What Kubernetes DNS does:**
Every time you create a Kubernetes `Service` object, Kubernetes automatically registers it in its internal DNS. So `analysis-service` resolves to the right IP address automatically, even after pods restart.

```
Migration Service says: "connect to http://analysis-service:8002"
Kubernetes DNS resolves: analysis-service → 10.96.x.x (current pod IP)
```

You never hardcode IPs. Services find each other by name. That is the service registry.

---

# PART 5: DOCKER — WHAT IT IS AND WHY IT MATTERS

## What is Docker?

A container is like a **shipping container** for software. Just like a shipping container can hold any cargo and fits on any ship or truck, a Docker container can hold any application and runs on any machine that has Docker installed.

Before Docker, deploying an application meant:
- Install the right version of Python on every machine
- Install the right version of PostgreSQL on every machine
- Configure environment variables on every machine
- Hope nothing conflicts with other software already installed

With Docker, you write a `Dockerfile` — a recipe — that describes exactly what the container needs. Then you build an image from that recipe. The image runs the same way everywhere.

---

## The Dockerfile — What it says

Every service has the same structure (example: code-fetch-service):

```dockerfile
FROM python:3.12-slim
```
**Why `python:3.12-slim` and not something else?**
- `python:3.12-slim` = Python 3.12 with only essentials. About 150MB.
- `python:3.12` (full) = Includes documentation, test suites, etc. About 850MB. Unnecessary for a server.
- `python:3.12-alpine` = Uses musl libc instead of glibc. The libraries we use (psycopg2 for PostgreSQL, pika for RabbitMQ) are pre-compiled for glibc. They would fail to load on Alpine.

```dockerfile
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# For services with gRPC: compile .proto into Python stubs at build time
RUN mkdir -p generated && \
    python -m grpc_tools.protoc -I proto \
        --python_out=generated --grpc_python_out=generated \
        proto/code_fetch.proto

EXPOSE 8001 50051
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
```

**Proto compilation step:** The `grpc_tools.protoc` command reads `proto/code_fetch.proto` and generates two Python files: `code_fetch_pb2.py` (message classes) and `code_fetch_pb2_grpc.py` (server and client stubs). These generated files are not committed to the repository — they are recreated fresh in every image build. This ensures the client and server always use the same contract.

**Layer caching:** We copy `requirements.txt` and install dependencies BEFORE copying application code. Docker caches each layer. If you only change application code, Docker reuses the cached dependency install layer — the rebuild takes seconds instead of minutes.

---

## Docker Compose — One Command Starts Everything

`docker-compose.yml` defines the entire application stack:

```
docker compose up --build
```

This one command:
1. Builds all 4 service images from their Dockerfiles
2. Starts 4 PostgreSQL databases (one per service)
3. Starts RabbitMQ
4. Starts all 4 application services
5. Starts NGINX gateway
6. Waits for each service to be healthy before starting services that depend on it

**Health-based start order example:**
```
PostgreSQL starts first
   ↓ (waits until pg_isready passes)
code-fetch-service starts
   ↓ (waits until /health returns 200)
migration-service starts (it depends on code-fetch-service)
```

Without this ordering, migration-service might start before its database is ready and crash on the first database connection.

---

## Before and After Docker

| Step | Without Docker | With Docker |
|---|---|---|
| Install Python | Install manually on every machine. Version conflicts possible. | Included in the image. Same version everywhere. |
| Install PostgreSQL × 4 | Create 4 databases, users, configure pg_hba.conf | `postgres:15-alpine` image, configured via environment variables |
| Install RabbitMQ | Download, install, configure | `rabbitmq:3-management` image, starts in seconds |
| Start services | Start each process manually in correct order | `docker compose up` |
| Environment variables | Set manually on each machine | Defined in `.env` file, same everywhere |
| New developer joins | 38+ manual steps, 30-45 minutes | `cp .env.example .env && docker compose up --build` → 3 minutes |
| Works on my machine? | "It works on my laptop but not on the server" | Same image everywhere. This problem cannot happen. |

---

# PART 6: KUBERNETES — WHAT IT IS AND WHY IT MATTERS

## What is Kubernetes?

If Docker is about packaging an application into a container, Kubernetes is about **running containers reliably at scale**.

Kubernetes is like an **automated operations team** that:
- Decides which machine to run each container on
- Restarts containers that crash
- Distributes traffic across multiple copies of a service
- Rolls out updates without downtime
- Keeps secrets (passwords) separate from application code

---

## The Kubernetes Objects in Our Project

### Namespace
```yaml
kind: Namespace
name: abap-migration
```
A namespace is like a folder for all your Kubernetes objects. All our services, databases, and config live in the `abap-migration` namespace, isolated from anything else running on the cluster.

### Secret
```yaml
kind: Secret
name: db-secret
data:
  DB_USER: admin
  DB_PASSWORD: secret
  RABBITMQ_USER: guest
  RABBITMQ_PASS: guest
```
Passwords are stored in Secrets, not hardcoded in the application code or Deployment specs. Services read them as environment variables. This is a security best practice.

### ConfigMap
```yaml
kind: ConfigMap
name: app-config
data:
  ANALYSIS_SERVICE_URL: http://analysis-service:8002
  CODE_FETCH_SERVICE_URL: http://code-fetch-service:8001
  CODE_FETCH_GRPC_HOST: code-fetch-service:50051
  RABBITMQ_HOST: rabbitmq
```
Non-sensitive configuration stored separately. If you change the analysis service port, you update one ConfigMap, not every service's deployment.

### Deployment
A Deployment tells Kubernetes: "I want N copies of this container running, with this image, these environment variables, and these resource limits."

```yaml
kind: Deployment
name: migration-service
replicas: 2          ← Run 2 copies (for self-healing demo)
image: ahona2003/migration-service:1.0.0
```

**Liveness probe:** Kubernetes checks `/health` every 20 seconds. If it fails 3 times, the container is killed and restarted.

**Readiness probe:** Kubernetes checks `/health` before sending traffic to a new pod. A pod that is starting up but not ready yet will not receive requests.

**Resource limits:**
```yaml
requests:
  memory: "128Mi"   ← Scheduler uses this to decide which node to place it on
  cpu: "100m"       ← 100 millicores = 10% of one CPU core
limits:
  memory: "256Mi"   ← Kill container if it uses more than this (prevents memory leaks crashing the node)
  cpu: "500m"       ← Throttle if CPU usage exceeds this
```

### PersistentVolumeClaim (PVC)
```yaml
kind: PersistentVolumeClaim
name: migration-pvc
storage: 1Gi
```
PostgreSQL data must survive pod restarts. Without a PVC, all database data would be lost when a pod restarts (containers are ephemeral by default). The PVC reserves 1GB of persistent disk storage that is mounted into the PostgreSQL container.

### Service
```yaml
kind: Service
name: analysis-service
port: 8002
```
A Kubernetes Service gives a stable network name and IP to a set of pods. When the analysis-service pod restarts and gets a new IP, the Service IP stays the same. This is how Kubernetes DNS works — other services call `http://analysis-service:8002` and the Service routes to whichever pod is currently running.

---

# PART 7: THE FAILURE DEMONSTRATIONS

## Demonstration A: Circuit Breaker

**What we proved:**

1. With analysis-service running, all migrations returned `analysis_fallback: false` with real findings.

2. We stopped analysis-service with `docker compose stop analysis-service`.

3. We sent 5 migration requests:
   - Requests 1–3: each tried to reach analysis-service, failed, incremented `fail_count`
   - After request 3: `fail_count` hit `fail_max = 3` → breaker opened → `state: open`
   - Requests 4–5: breaker short-circuited instantly — **no network call was made** — returned fallback immediately

4. All 5 migrations completed with `status: COMPLETED`. The system degraded gracefully — users got results, just without ATC findings.

5. We restarted analysis-service, waited 30 seconds, sent one more request → breaker probed, succeeded → `state: closed` → full analysis resumed.

**Key takeaway:** A downstream service failure did not cause cascading failures. The migration pipeline stayed operational.

---

## Demonstration B: Kubernetes Self-Healing

**What we proved:**

We ran `kubectl get pods -n abap-migration -w` (watch mode) and deleted one of the two migration-service pods.

```
Before deletion:  2 pods Running (gl227, w7r6f)

Sequence observed:
  gl227  → Terminating         (deletion acknowledged)
  2fxsk  → Pending             (ReplicaSet detected count = 1 < desired = 2)
  2fxsk  → ContainerCreating   (Kubernetes scheduled and started new pod)
  2fxsk  → Running (0/1)       (container running, readiness probe not yet passing)
  gl227  → Completed           (old pod fully gone)
  2fxsk  → Running (1/1)       (readiness probe passed — traffic flows to new pod)

Total time: 11 seconds
```

**During those 11 seconds:** The surviving pod `w7r6f` continued serving all requests. The gateway only routes to `Ready` pods. Users experienced zero downtime.

**Key takeaway:** You do not need a human to notice and restart a crashed pod. Kubernetes does it automatically within seconds.

---

# PART 8: END-TO-END FLOW — PUTTING IT ALL TOGETHER

Here is the complete journey of a single migration request, from the moment you press Enter to the moment the notification appears:

```
You type:
  curl -X POST http://localhost/migration/migrate -d '{"object_id": 1}'
  
  ↓ HTTP request arrives at port 80

[NGINX API Gateway]
  Reads path: /migration/...
  Rewrites to: /migrate
  Forwards to: migration-service:8003
  
  ↓

[Migration Service]
  Step 1: gRPC call → code-fetch-service:50051
          GetObject(object_id=1)
          ← Returns Z_LEGACY_REPORT source code as a typed Protobuf message
          (binary protocol — faster than JSON, strongly typed schema via .proto)
  
  Step 2: INSERT INTO migration_jobs (status='IN_PROGRESS') → job_id = 1
  
  Step 3: [Circuit Breaker check]
          Breaker is CLOSED → allow through
          REST POST → http://analysis-service:8002/analyze
          ← Returns: 3 findings, severity=HIGH, s4hana_compatible=false
  
  Step 4: Run transformer on source code:
          • 2× SELECT * → inject TODO(S4H_001) comments
          • 1× WRITE:   → inject TODO(S4H_006) comment
          (No MOVE or ADD in this file → nothing else to change)
  
  Step 5: UPDATE migration_jobs SET status='COMPLETED', migrated_code='...'
  
  Step 6: AMQP publish → RabbitMQ queue 'migration_events':
          { job_id: 1, object_name: 'Z_LEGACY_REPORT',
            status: 'COMPLETED', findings_count: 3 }
          (non-blocking — does not wait)

  ↓ Returns response immediately to you ↓

You see:
  { "id": 1, "status": "COMPLETED", "findings_count": 3,
    "analysis_fallback": false, "migrated_code": "..." }

  Meanwhile, in the background (1–2 seconds later):

[RabbitMQ Queue]
  Message sitting in 'migration_events' queue

[Notification Service — background thread]
  Wakes up, picks up the message
  Writes to notification_db:
  "Migration of 'Z_LEGACY_REPORT' completed. 3 ATC finding(s) flagged."
  Sends ACK to RabbitMQ (confirms delivery)

You query:
  curl http://localhost/notification/notifications
  ← Notification is there
```

---

# PART 9: HOW TO RUN THE ENTIRE SYSTEM

## Option A: Local (Docker Compose)

```bash
# 1. Enter the project folder
cd abap-migration-pipeline

# 2. Copy environment file (first time only)
cp .env.example .env

# 3. Start everything with one command
docker compose up --build

# 4. Open the dashboard in your browser
open dashboard/index.html

# 5. Test the pipeline
curl http://localhost/health
curl http://localhost/fetch/objects
curl -X POST http://localhost/migration/migrate \
  -H "Content-Type: application/json" \
  -d '{"object_id": 1}'
```

## Option B: Kubernetes (Production-like)

```bash
# 1. Make sure minikube is running
minikube start --driver=docker

# 2. Deploy everything
bash k8s/apply-all.sh

# 3. Get the gateway URL (keep this terminal open)
minikube service nginx-gateway -n abap-migration --url

# 4. Use the printed URL instead of http://localhost
# Example: curl http://127.0.0.1:52130/health
```

---

# PART 10: MARKING SCHEME AND WHAT COVERS EACH MARK

| Area | Marks | Where it is in our project |
|---|---|---|
| Design and services | 2 | 4 services, each with one responsibility, own DB, /health endpoint |
| Core principle | 1 | Single Responsibility Principle — stated in report, demonstrated in code structure |
| Communication | 1 | All three forms covered: gRPC (migration→code-fetch), REST+circuit breaker (migration→analysis), AMQP async (migration→notification) — each justified |
| Architectural components | 1.5 | API Gateway (NGINX) + Message Queue (RabbitMQ) + Circuit Breaker (pybreaker) |
| Dockerfiles | 1.5 | 4 Dockerfiles, python:3.12-slim justified, layer caching strategy used |
| Compose + registry + before/after | 1.5 | docker-compose.yml, images on Docker Hub ahona2003/..., before/after table in report |
| Kubernetes manifests | 2 | Namespace, Secret, ConfigMap, Deployments with probes+limits, PVCs, 2 replicas |
| Circuit breaker demo | 1.5 | state: open after 3 failures, fallback activated, recovery to closed confirmed |
| Self-healing demo | 1 | Pod deleted, replacement up in 11 seconds, 2 pods confirmed restored |
| Architecture decisions | 1 | 3 decisions in report: pybreaker vs Istio, RabbitMQ vs Kafka, NGINX vs Kong |
| Report + presentation | 1 | REPORT.md covers all 8 sections |
| **Total** | **15** | |

---

*This document was written to explain the project from first principles, without assuming prior knowledge of SAP, microservices, Docker, or Kubernetes.*
