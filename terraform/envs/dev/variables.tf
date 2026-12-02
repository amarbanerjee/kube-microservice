variable "project_name" {
  type    = string
  default = "kube-microservice"
}
variable "environment" {
  type    = string
  default = "dev"
}
variable "aws_region" {
  type    = string
  default = "ap-southeast-2"
}
variable "kubernetes_version" {
  type        = string
  default     = "1.37"
  description = "Confirm this version is offered in the selected AWS region before deployment."
}
variable "cluster_endpoint_public_access_cidrs" {
  type        = list(string)
  description = "Restrict public Kubernetes API access to trusted client IP/CIDR ranges. Replace the documentation CIDR in terraform.tfvars.example."
  default     = ["203.0.113.10/32"]
}
variable "db_name" {
  type    = string
  default = "catalog_db"
}
variable "db_username" {
  type    = string
  default = "appadmin"
}
variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}
variable "bastion_instance_type" {
  type    = string
  default = "t3.micro"
}
variable "ssh_key_name" {
  type        = string
  default     = "kube-micro"
  description = "Existing EC2 key pair name in ap-southeast-2."
}
variable "bastion_ssh_allowed_cidrs" {
  type        = list(string)
  description = "Public IP/CIDR ranges allowed to SSH to the bastion. Use your own IP with /32."
}
variable "node_instance_type" {
  type    = string
  default = "t3.small"
}
variable "single_nat_gateway" {
  type        = bool
  default     = true
  description = "Cost-saving dev default. Set false for one NAT gateway per AZ."
}

variable "existing_mysql_vpc_id" {
  type        = string
  description = "VPC ID containing the existing private MySQL RDS instance."
  default     = "vpc-0275fa3831dc0385d"
}
variable "enable_existing_mysql_connectivity" {
  type        = bool
  default     = false
  description = "Enable VPC peering and the scoped MySQL security-group rule after providing the current external database VPC and security group values."
}
variable "existing_mysql_vpc_cidr" {
  type        = string
  description = "CIDR of the existing MySQL RDS VPC."
  default     = "10.0.0.0/16"
}
variable "existing_mysql_security_group_id" {
  type        = string
  description = "Security group attached to the existing MySQL RDS instance."
  default     = "sg-093ffaa7b7b938914"
}
variable "temporary_mysql_master_secret_arn" {
  type        = string
  default     = ""
  description = "Set only for a brief database maintenance session; leave empty normally."
}
variable "existing_application_secret_arn" {
  type        = string
  default     = ""
  description = "Reuse an existing project application secret by ARN, or leave empty to create one."
}
