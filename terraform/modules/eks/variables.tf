variable "name" { type = string }
variable "kubernetes_version" { type = string }
variable "private_subnet_ids" { type = list(string) }
variable "cluster_role_arn" { type = string }
variable "node_role_arn" { type = string }
variable "cni_role_arn" { type = string }
variable "bastion_role_arn" { type = string }
variable "endpoint_public_access_cidrs" { type = list(string) }
variable "node_instance_type" {
  type    = string
  default = "t3.small"
}
variable "tags" {
  type    = map(string)
  default = {}
}
