# kube-microservice (API)

FastAPI services for a local-first order and inventory platform. Local Minikube uses PostgreSQL/Kafka/Redis charts; the AWS deployment uses three databases on the existing private RDS MySQL instance, Kafka and Redis in EKS for this development environment, and AWS Secrets Manager through the Secrets Store CSI driver.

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
    Catalog --> CatalogDB[(RDS MySQL<br/>kube_microservice_catalog)]
    Catalog --> Redis[(Redis cache)]
    Orders --> OrdersDB[(RDS MySQL<br/>kube_microservice_orders)]
    Orders -->|orders.created| Kafka[(Kafka)]
    Kafka --> Inventory[Inventory API + consumer<br/>FastAPI]
    Inventory --> InventoryDB[(RDS MySQL<br/>kube_microservice_inventory)]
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
  local-dependencies/      # Local PostgreSQL/Kafka/Redis; disable PostgreSQL for EKS
  backend-secrets/         # ServiceAccount and Secrets Manager CSI SecretProviderClass
  backend-ingress/         # AWS ALB path routing for APIs and frontend
Dockerfile
requirements.txt
```

## Run on local Minikube

Prerequisites for local mode: Docker Desktop using Linux containers, Minikube with the Docker driver, `kubectl`, and Helm 3. AWS mode uses the Terraform-managed EKS cluster and existing RDS MySQL instance.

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

## Redeploy on AWS EKS

The AWS runtime is currently torn down. First recreate the foundation with [Terraform](terraform/README.md), then use the AWS profile and region configured there. Terraform creates four private ECR repositories. The application secret is retained and selected with `existing_application_secret_arn` in the ignored dev `terraform.tfvars`.

Build one backend image and push it to each service repository:

```powershell
$region = "ap-southeast-2"
$registry = "201820368612.dkr.ecr.$region.amazonaws.com"
$tag = "dev-$(Get-Date -Format yyyyMMddHHmmss)"
aws ecr get-login-password --region $region --profile cloudops-todo | docker login --username AWS --password-stdin $registry
docker build --platform linux/amd64 -t "kube-microservice/api:$tag" .
foreach ($service in @("catalog", "orders", "inventory")) {
  $image = "$registry/kube-microservice-dev/$service`:$tag"
  docker tag "kube-microservice/api:$tag" $image
  docker push $image
}
```

Configure the EKS context and install secrets, Kafka/Redis, and the APIs:

```powershell
aws eks update-kubeconfig --name kube-microservice-dev-eks --region ap-southeast-2 --profile cloudops-todo
$secretArn = terraform -chdir=terraform/envs/dev output -raw application_secret_arn
helm upgrade --install backend-secrets .\charts\backend-secrets -n backend --create-namespace --set-string secretArn=$secretArn --set region=ap-southeast-2
helm upgrade --install backend-dependencies .\charts\local-dependencies -n backend --set postgres.enabled=false --wait --timeout 10m
foreach ($service in @("catalog", "orders", "inventory")) {
  helm upgrade --install $service ".\charts\$service" -n backend --set image.repository="$registry/kube-microservice-dev/$service" --set image.tag=$tag --set serviceAccountName=backend-secrets --set databaseSecretProviderClass="$service-database" --wait --timeout 5m
}
```

Build and push the frontend image from the separate `kube-frontend` repository, then install its `charts/frontend` release. Install `backend-ingress` last with `--set frontend.enabled=true`; it routes `/` to the frontend and `/products`, `/orders`, and `/inventory` to the APIs. The load balancer DNS name is new each time and is available from `kubectl get ingress backend-api -n backend`.

Before applying Terraform in another account or with a different database, set the existing database VPC and security group variables to that database's real network details. Terraform deliberately does not create or destroy the database server or its data.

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

There is a small failure window between saving an order and publishing its Kafka event. A transactional outbox, database migrations, and authentication remain future work. AWS resources and the RDS MySQL project databases are managed through `terraform/`.


