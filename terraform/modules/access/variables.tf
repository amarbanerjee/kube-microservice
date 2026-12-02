variable "eks_cluster_security_group_id" {
  type = string
}

variable "bastion_security_group_id" {
  type = string
}

variable "tags" {
  type    = map(string)
  default = {}
}
