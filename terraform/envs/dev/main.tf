locals {
  name = "${var.project_name}-${var.environment}"
  tags = { Project = var.project_name, Environment = var.environment, ManagedBy = "Terraform" }
}

module "network" {
  source             = "../../modules/network"
  name               = local.name
  vpc_cidr           = "10.20.0.0/16"
  cluster_name       = "${local.name}-eks"
  single_nat_gateway = var.single_nat_gateway
  tags               = local.tags
}

module "iam" {
  source       = "../../modules/iam"
  name         = local.name
  cluster_name = "${local.name}-eks"
  account_id   = data.aws_caller_identity.current.account_id
  partition    = data.aws_partition.current.partition
  tags         = local.tags
}

module "eks" {
  source                       = "../../modules/eks"
  name                         = "${local.name}-eks"
  kubernetes_version           = var.kubernetes_version
  private_subnet_ids           = module.network.private_subnet_ids
  cluster_role_arn             = module.iam.eks_cluster_role_arn
  node_role_arn                = module.iam.eks_node_role_arn
  cni_role_arn                 = module.iam.cni_role_arn
  bastion_role_arn             = module.iam.bastion_role_arn
  endpoint_public_access_cidrs = var.cluster_endpoint_public_access_cidrs
  node_instance_type           = var.node_instance_type
  tags                         = local.tags
  depends_on                   = [module.iam]
}

module "bastion" {
  source                = "../../modules/bastion"
  name                  = "${local.name}-bastion"
  public_subnet_id      = module.network.public_subnet_ids[0]
  vpc_id                = module.network.vpc_id
  instance_type         = var.bastion_instance_type
  instance_profile_name = module.iam.bastion_instance_profile_name
  ssh_key_name          = var.ssh_key_name
  ssh_allowed_cidrs     = var.bastion_ssh_allowed_cidrs
  cluster_name          = module.eks.cluster_name
  aws_region            = var.aws_region
  kubernetes_version    = var.kubernetes_version
  tags                  = local.tags
  depends_on            = [module.eks]
}

module "access" {
  source                        = "../../modules/access"
  eks_cluster_security_group_id = module.eks.cluster_security_group_id
  bastion_security_group_id     = module.bastion.security_group_id
  tags                          = local.tags
  depends_on                    = [module.eks, module.bastion]
}

module "ingress" {
  source           = "../../modules/ingress"
  name             = local.name
  cluster_name     = module.eks.cluster_name
  cluster_endpoint = module.eks.cluster_endpoint
  cluster_ca_data  = module.eks.cluster_certificate_authority_data
  cluster_version  = var.kubernetes_version
  vpc_id           = module.network.vpc_id
  account_id       = data.aws_caller_identity.current.account_id
  partition        = data.aws_partition.current.partition
  region           = var.aws_region
  tags             = local.tags
  depends_on       = [module.eks]
}

data "aws_route_tables" "existing_mysql" {
  count  = var.enable_existing_mysql_connectivity ? 1 : 0
  vpc_id = var.existing_mysql_vpc_id
}

module "db_connectivity" {
  count                      = var.enable_existing_mysql_connectivity ? 1 : 0
  source                     = "../../modules/db-connectivity"
  eks_vpc_id                 = module.network.vpc_id
  eks_vpc_cidr               = "10.20.0.0/16"
  eks_route_table_ids        = module.network.private_route_table_ids
  eks_private_subnet_cidrs   = module.network.private_subnet_cidrs
  database_vpc_id            = var.existing_mysql_vpc_id
  database_vpc_cidr          = var.existing_mysql_vpc_cidr
  database_route_table_ids   = data.aws_route_tables.existing_mysql[0].ids
  database_security_group_id = var.existing_mysql_security_group_id
  tags                       = local.tags
  depends_on                 = [module.eks]
}

module "ecr" {
  source = "../../modules/ecr"
  name   = local.name
  tags   = local.tags
}

module "secrets" {
  source                            = "../../modules/secrets"
  name                              = local.name
  cluster_name                      = module.eks.cluster_name
  account_id                        = data.aws_caller_identity.current.account_id
  partition                         = data.aws_partition.current.partition
  tags                              = local.tags
  temporary_mysql_master_secret_arn = var.temporary_mysql_master_secret_arn
  existing_secret_arn               = var.existing_application_secret_arn
  depends_on                        = [module.eks]
}
