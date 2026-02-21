# KEDA Celery Autoscaling Demo

A FastAPI + Celery + Redis application demonstrating event-driven autoscaling on Kubernetes using [KEDA](https://keda.sh) (Kubernetes Event-Driven Autoscaling).

## What it does

- **FastAPI** exposes an endpoint to enqueue background tasks and a metrics endpoint for KEDA
- **Celery** workers process long-running tasks (5–10 minute sleeps simulating real work)
- **Redis** acts as both the message broker and result backend
- **Flower** provides a real-time Celery monitoring dashboard
- **KEDA** watches the metrics endpoint and scales worker pods up/down based on actual workload

---

## Architecture

```
Client
  │
  ▼
FastAPI (api)
  ├── POST /tasks          → enqueues task to Redis via Celery
  ├── GET  /metrics/celery-scaling  → reports workload to KEDA
  └── GET  /health

Redis
  ├── Celery broker (task queue)
  └── Celery result backend

Celery Worker(s)           ← scaled by KEDA
  └── tasks.run_task

Flower                     ← monitors workers and tasks

KEDA ScaledObject
  └── polls /metrics/celery-scaling every 15s
      └── scales worker Deployment (1–10 replicas)
```

### Scaling rationale

KEDA's `metrics-api` trigger polls `GET /metrics/celery-scaling`, which returns:

```json
{ "value": 5, "pending": 3, "active": 2 }
```

- **`pending`** — tasks waiting in the Redis queue (`LLEN celery`)
- **`active`** — tasks currently being executed by a worker (`HLEN unacked`)
- **`value`** — the sum, used by KEDA as the scaling metric

Using only queue depth (`pending`) would miss tasks already picked up by workers but not yet finished. Combining both gives KEDA full visibility into workload and prevents premature scale-down while tasks are still running.

With `targetValue: 1`, KEDA maintains one worker pod per unit of total workload. 3 pending + 2 active → 5 worker pods.

---

## Project structure

```
.
├── main.py                  # FastAPI app
├── tasks.py                 # Celery task definition
├── celery_app.py            # Celery app configuration
├── Dockerfile               # Single image for api, worker, and flower
├── docker-compose.yml       # Local dev (Redis + worker + flower)
├── load_test.py             # Script to test autoscaling
├── pyproject.toml
└── k8s/
    ├── configmap.yaml       # Shared env vars (broker URL, timezone)
    ├── redis.yaml           # Redis Deployment + ClusterIP Service
    ├── api.yaml             # FastAPI Deployment + NodePort Service
    ├── worker.yaml          # Celery worker Deployment
    ├── flower.yaml          # Flower Deployment + NodePort Service
    └── keda-scaled-object.yaml  # KEDA ScaledObject
```

---

## Running locally with Docker Compose

**Prerequisites:** Docker, [uv](https://docs.astral.sh/uv/)

```sh
# Start Redis, worker, and Flower
docker compose up --build

# In a separate terminal — start the FastAPI server
uv run uvicorn main:app --reload
```

| Service | URL |
|---------|-----|
| API | http://localhost:8000 |
| API docs | http://localhost:8000/docs |
| Flower | http://localhost:5555 |

Enqueue a task:
```sh
curl -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{"task_name": "my-task", "task_body": "hello world"}'
```

---

## Deploying to Kubernetes (Minikube)

### Prerequisites

- [minikube](https://minikube.sigs.k8s.io/docs/start/)
- [kubectl](https://kubernetes.io/docs/tasks/tools/)
- [helm](https://helm.sh/docs/intro/install/)
- Docker

### 1. Start Minikube

```sh
minikube start
```

### 2. Build the image inside Minikube

> This must be done in every new terminal session before building.

```sh
eval $(minikube docker-env)
docker build -t keda:latest .
```

### 3. Install KEDA

```sh
helm repo add kedacore https://kedacore.github.io/charts
helm repo update
helm install keda kedacore/keda --namespace keda --create-namespace
```

### 4. Create the namespace and deploy

```sh
kubectl create namespace celery

kubectl apply -f k8s/configmap.yaml -n celery
kubectl apply -f k8s/redis.yaml -n celery
kubectl apply -f k8s/api.yaml -n celery
kubectl apply -f k8s/worker.yaml -n celery
kubectl apply -f k8s/flower.yaml -n celery
kubectl apply -f k8s/keda-scaled-object.yaml -n celery
```

Watch everything come up:
```sh
kubectl get pods -n celery -w
```

### 5. Access the services

```sh
minikube service api -n celery --url
minikube service flower-svc -n celery --url
```

---

## Testing autoscaling

Get the API URL first:
```sh
minikube service api -n celery --url
```

Run the load test script (sends random tasks for 120 seconds and reports pod count):
```sh
uv run load_test.py http://127.0.0.1:<port>
```

Example output:
```
      Time   Workers    Pending    Active    Total    Sent   Failed
----------------------------------------------------------------------
  14:01:00         1          0         0        0       3        0
  14:01:05         2          4         1        5       9        0
  14:01:10         5          6         3        9      15        0
```

Watch KEDA scaling decisions in real time:
```sh
kubectl describe scaledobject celery-worker-scaler -n celery
kubectl get hpa keda-hpa-celery-worker-scaler -n celery -w
```

---

## Configuration

All shared configuration lives in `k8s/configmap.yaml`:

| Key | Default | Description |
|-----|---------|-------------|
| `CELERY_BROKER_URL` | `redis://redis:6379/0` | Redis broker URL |
| `CELERY_RESULT_BACKEND` | `redis://redis:6379/0` | Redis result backend URL |
| `TZ` | `Asia/Kolkata` | Timezone for all pods |

KEDA scaling parameters in `k8s/keda-scaled-object.yaml`:

| Parameter | Value | Description |
|-----------|-------|-------------|
| `minReplicaCount` | 1 | Always keep at least one worker running |
| `maxReplicaCount` | 10 | Hard cap on worker pods |
| `pollingInterval` | 15s | How often KEDA checks the metric |
| `cooldownPeriod` | 30s | Wait time before scaling down |
| `targetValue` | 1 | One worker pod per unit of workload |
