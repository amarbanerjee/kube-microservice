# AWS infrastructure (Terraform)

This directory contains a modular, development-sized AWS foundation for the backend repository. The dev environment uses an S3 remote backend with object versioning, server-side encryption, public access blocked, TLS-only bucket policy, and S3-native state locking.

## Architecture

```mermaid
flowchart TB
    Internet((Internet)) --> IGW[Internet Gateway]
    Internet --> ALB[Public ALB<br/>Kubernetes Ingress]
    subgraph VPC[Two-AZ VPC]
      subgraph AZ1[Availability Zone 1]
        Pub1[Public subnet<br/>bastion + ALB subnet]
        Priv1[Private subnet<br/>EKS node]
      end
      subgraph AZ2[Availability Zone 2]
        Pub2[Public subnet<br/>ALB subnet]
        Priv2[Private subnet<br/>EKS node]
      end
      NAT[NAT Gateway<br/>one for dev cost]
      EKS[EKS control plane<br/>private subnets]
      N1[Managed node 1]
      N2[Managed node 2]
      RDS[(Existing shared RDS<br/>outside this Terraform state)]
      Bastion[Bastion EC2<br/>SSH allowlisted + SSM]
      LBC[AWS Load Balancer Controller<br/>Helm + Pod Identity]
      ALB --> N1
      ALB --> N2
      EKS --> N1
      EKS --> N2
      N1 --> RDS
      N2 --> RDS
      Bastion --> RDS
      Priv1 --> NAT
      Priv2 --> NAT
    end
    Pub1 --> IGW
    Pub2 --> IGW
    NAT --> IGW
    LBC -. creates ALB for the app Ingress .-> ALB
```

The control plane and worker nodes use private subnets. The Kubernetes API has private access plus CIDR-restricted public access for developer `kubectl` use. Replace the documentation-only IP in `envs/dev/terraform.tfvars.example` with your current public IP/CIDR before planning or applying. Kubernetes Ingress creates the public ALB after the app charts are installed. Public and private subnet role tags support controller subnet discovery.

## Modules

| Module | Responsibility |
| --- | --- |
| `modules/network` | Two AZs, public/private subnets, IGW, NAT gateway(s), route tables, EKS/ELB subnet tags |
| `modules/iam` | EKS cluster and node roles, CNI Pod Identity role, bastion SSM role/profile |
| `modules/eks` | EKS control plane, exactly two managed nodes, EKS add-ons, CNI Pod Identity |
| `modules/access` | Private HTTPS access from the CIDR-restricted bastion security group to the EKS API |
| `modules/db-connectivity` | VPC peering routes and restricted MySQL access from the EKS private subnets to the existing `cloudops-todo-db` RDS instance |
| `modules/ecr` | Private, immutable ECR repositories for Catalog, Orders, Inventory, and the frontend |
| `modules/secrets` | Dedicated application secret (created or reused by ARN), EKS Pod Identity access, and AWS Secrets Store CSI provider add-on |
| `modules/bastion` | Small Amazon Linux 2023 instance in a public subnet, IMDSv2, SSH from your allowlisted CIDR, SSM access, preconfigured `kubectl` |
| `modules/ingress` | AWS Load Balancer Controller IAM policy/role, Pod Identity association, pinned Helm release |

The AWS Load Balancer Controller IAM policy is vendored from the official [`v3.6.3` release](https://github.com/kubernetes-sigs/aws-load-balancer-controller/blob/v3.6.3/docs/install/iam_policy.json), matching the AWS EKS installation guide as of this configuration.

## Development defaults

- Region: `ap-southeast-2`.
- EKS Kubernetes version: `1.37`; confirm regional availability before deployment.
- Two `t3.small` On-Demand worker nodes (`min = desired = max = 2`). This is a small learning cluster, not a production sizing recommendation.
- One NAT gateway to reduce hourly network cost. This makes private subnet egress dependent on one AZ; set `single_nat_gateway = false` for a NAT gateway in each AZ.
- The existing shared RDS database is outside this Terraform state and is never deleted by this stack. Database names, connection URLs, and credentials are project configuration stored in the dedicated Secrets Manager secret.
- `enable_existing_mysql_connectivity` defaults to `false`. Enable it only after the live MySQL database VPC, route tables, CIDR, and security group are confirmed and set in `terraform.tfvars`.
- The bastion accepts SSH only from `bastion_ssh_allowed_cidrs`, and uses the existing regional EC2 key pair named by `ssh_key_name`. Keep the private PEM file outside this repository. SSM Session Manager remains available as an alternative.
- The bastion instance role has an EKS access entry with cluster-admin privileges. On first boot, user data installs a checksum-verified `kubectl` matching the cluster minor version and creates the `ec2-user` kubeconfig with `aws eks update-kubeconfig`.
- MySQL port 3306 is allowed from the EKS private subnet CIDRs only. Temporary bastion bootstrap access and its exact-secret IAM policy were removed after database setup.

EKS control-plane, NAT gateway, EC2, EBS, load balancers and data transfer incur AWS charges. This configuration is small, but it is **not free**. RDS is not part of this Terraform state and is left untouched during teardown.

Kafka and Redis run from the development Helm chart inside EKS. This single-node learning setup is not suitable for durable or production workloads. The existing RDS MySQL instance remains outside this Terraform state; Terraform manages only its peering routes and security-group rule.

## Prepare locally (no AWS resource creation)

Run from `backend/terraform/envs/dev` in PowerShell:

```powershell
# This AWS CLI profile uses `aws login`; export its short-lived credentials to
# environment variables so Terraform's S3 backend can use the same session.
$awsCredentials = aws configure export-credentials --profile cloudops-todo --format process | ConvertFrom-Json
$env:AWS_ACCESS_KEY_ID = $awsCredentials.AccessKeyId
$env:AWS_SECRET_ACCESS_KEY = $awsCredentials.SecretAccessKey
$env:AWS_SESSION_TOKEN = $awsCredentials.SessionToken
$env:AWS_DEFAULT_REGION = "ap-southeast-2"

Copy-Item terraform.tfvars.example terraform.tfvars
# Enter your existing EC2 key-pair name in ap-southeast-2 and your public IP/32 for SSH.
# Also replace the EKS API allowlist CIDR with your current public IP/32.
terraform init
terraform fmt -recursive
terraform validate
terraform plan
```

`init`, `validate`, and `plan` do not create application infrastructure; `plan` does contact AWS to refresh account data and requires valid AWS credentials and permissions. The remote state bucket is a separately bootstrapped resource because a backend bucket cannot be created by the state configuration that depends on it. Terraform state contains infrastructure metadata and must not be committed. `.gitignore` excludes local state, plans, provider cache, and non-example `*.tfvars` files.

The backend bucket is `kube-microservice-tfstate-201820368612-ap-southeast-2`, in `ap-southeast-2`; the state key is `kube-microservice/dev/terraform.tfstate`. The bucket is deliberately outside the stack so it survives `terraform destroy` and continues to support redeployment. S3 storage and requests can incur small charges. Keep bucket deletion protection operationally strict: deleting the state bucket or its versions can make infrastructure unmanageable.

## Redeploy after teardown

1. Keep the versioned S3 state bucket and the external RDS data. The project's application secret was retained; its ARN is in the ignored local `terraform.tfvars` as `existing_application_secret_arn`. For another account, leave that value blank to create a new secret.
2. **Verify the database before deploying APIs.** Current AWS inventory no longer contains the previously configured `cloudops-todo-db` MySQL instance or its VPC/security-group IDs; it currently lists an available `database-1` Aurora PostgreSQL cluster. No database was modified or deleted during this teardown. This application is currently configured for MySQL, so restore/select a compatible MySQL database and refresh the secret if the retained URL no longer works. Set `enable_existing_mysql_connectivity = true` only after filling in live database networking values.
3. Refresh the AWS CLI profile and run `terraform init -reconfigure`, `terraform plan`, then `terraform apply` from `envs/dev`.
4. Rebuild and push backend images into the four ECR repositories that Terraform creates. Rebuild the frontend from the separate `kube-frontend` repository and push it to the frontend ECR repository.
5. Install the `backend-secrets` and `backend-dependencies` charts, then the Catalog, Orders, Inventory, and frontend releases. Install `backend-ingress` last so the controller creates the public ALB after all services exist.
6. Read the new application URL with `kubectl get ingress backend-api -n backend -o jsonpath='{.status.loadBalancer.ingress[0].hostname}'`. The ALB DNS name changes when it is recreated.
7. Reconnect with `aws eks update-kubeconfig --name kube-microservice-dev-eks --region ap-southeast-2 --profile cloudops-todo`. The bastion instance ID and SSM command are recreated by Terraform; use `terraform output -raw bastion_ssm_command` to retrieve the new command.

## Destroy the project runtime

Remove the Ingress first so the ALB is deleted, uninstall the application Helm releases, empty the ECR repositories, then run `terraform destroy` from `envs/dev`. The shared RDS database, project application secret, and versioned Terraform state bucket are retained. ECR image artifacts are removed, so rebuild them from the repositories when redeploying.

The application secret is detached from Terraform state before destroy and read through `existing_application_secret_arn` on redeploy. Do not delete that secret if you want to reuse the existing database credentials.

## References

- [Amazon EKS Kubernetes versions](https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html)
- [AWS Load Balancer Controller on EKS](https://docs.aws.amazon.com/eks/latest/userguide/lbc-helm.html)
- [EKS subnet requirements and recommendations](https://docs.aws.amazon.com/eks/latest/best-practices/subnets.html)
- [Terraform AWS provider: EKS cluster](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/eks_cluster)
- [Terraform AWS provider: EKS managed node group](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/eks_node_group)
- [Terraform AWS provider: RDS DB instance](https://registry.terraform.io/providers/hashicorp/aws/latest/docs/resources/db_instance)
