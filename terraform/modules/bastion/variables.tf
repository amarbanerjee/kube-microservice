variable "name" { type = string }
variable "public_subnet_id" { type = string }
variable "vpc_id" { type = string }
variable "instance_type" { type = string }
variable "instance_profile_name" { type = string }
variable "ssh_key_name" { type = string }
variable "ssh_allowed_cidrs" { type = list(string) }
variable "cluster_name" { type = string }
variable "aws_region" { type = string }
variable "kubernetes_version" { type = string }
variable "tags" {
  type    = map(string)
  default = {}
}
