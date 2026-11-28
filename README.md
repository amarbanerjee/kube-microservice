# kube-microservice (API)

FastAPI services for a local-first order and inventory platform. This repository contains the APIs, their individual Helm charts, and a local-only PostgreSQL/Kafka/Redis Helm chart. It is intended to be tested locally before any AWS infrastructure is created.

## Services

| Service | Responsibility | Main routes |
|---|---|---|
| Catalog | Product catalog and Redis cache | `GET /healthz`, `GET /products`, `GET /products/{product_id}` |
| Orders | Creates and tracks orders; emits and consumes Kafka events | `GET /healthz`, `POST /orders`, `GET /orders`, `GET /orders/{order_id}` |
| Inventory | Owns stock and handles reservation events | `GET /healthz`, `GET /inventory` |

Each service has a separate PostgreSQL database and owns its own records. Orders publishes `orders.created`; Inventory reserves or rejects stock and publishes `inventory.reservation-results`; Orders then updates the order status.

## Architecture

```mermaid
flowchart LR
    Browser[Browser] --> Frontend[React + Vite<br/>separate kube-frontend repository]
    Frontend -->|products| Catalog[Catalog API<br/>FastAPI]
    Frontend -->|orders and status| Orders[Orders API<br/>FastAPI]
    Orders -->|read product details| Catalog
    Catalog --> CatalogDB[(PostgreSQL<br/>catalog_db)]
    Catalog --> Redis[(Redis cache)]
    Orders --> OrdersDB[(PostgreSQL<br/>orders_db)]
    Orders -->|orders.created| Kafka[(Kafka)]
    Kafka --> Inventory[Inventory API + consumer<br/>FastAPI]
    Inventory --> InventoryDB[(PostgreSQL<br/>inventory_db)]
    Inventory -->|inventory.reservation-results| Kafka
    Kafka --> Orders

    subgraph Minikube for local development
      Catalog
      Orders
      Inventory
      Kafka
      Redis
      CatalogDB
      OrdersDB
      InventoryDB
    end
```

## Layout

```text
services/
  catalog/app/main.py
  orders/app/main.py
  inventory/app/main.py
charts/
  catalog/                 # Catalog Deployment and Service
  orders/                  # Orders Deployment and Service
  inventory/               # Inventory Deployment and Service
  local-dependencies/      # Minikube-only PostgreSQL, Kafka, Redis
Dockerfile
requirements.txt
```

## Run on local Minikube

Prerequisites: Docker Desktop using Linux containers, Minikube with the Docker driver, `kubectl`, and Helm 3. No AWS account or cloud resources are needed.

From this repository directory, start a Minikube profile and select a kubeconfig. Example on Windows PowerShell:

```powershell
$env:MINIKUBE_HOME = 'D:\project\.minikube'
$env:KUBECONFIG = 'D:\project\.kube\config'
minikube start --profile=commerce-local --driver=docker --cpus=4 --memory=6144
```

Install the local data services and build the API image directly inside Minikube:

```powershell
helm upgrade --install local-dependencies .\charts\local-dependencies --kube-context commerce-local --wait --timeout 10m
minikube -p commerce-local image build --tag kube-microservice/api:dev --file .\Dockerfile .
```

Install each API chart:

```powershell
helm upgrade --install catalog .\charts\catalog --kube-context commerce-local --wait --timeout 5m
helm upgrade --install orders .\charts\orders --kube-context commerce-local --wait --timeout 5m
helm upgrade --install inventory .\charts\inventory --kube-context commerce-local --wait --timeout 5m
kubectl --context commerce-local get pods,services
```

For the complete local workspace flow, including port forwarding and the separate React frontend, see the workspace README one directory above this repository.

## Check and inspect

```powershell
helm lint .\charts\catalog
helm lint .\charts\orders
helm lint .\charts\inventory
helm lint .\charts\local-dependencies
kubectl --context commerce-local get pods --watch
kubectl --context commerce-local logs deployment/orders
kubectl --context commerce-local logs deployment/inventory
```

## Local-only configuration

The values in the local chart are demo credentials for Minikube. Do not reuse them outside this local learning environment. Before any AWS EKS deployment, replace demo credentials with managed secrets, review the network and IAM model, select managed data services or a supported operator strategy, and prepare production-grade deployment values.

There is a small failure window between saving an order and publishing its Kafka event. A transactional outbox, database migrations, authentication, automated tests, and cloud infrastructure code remain future work. No AWS resources have been created by this repository.


