variable "name" { type = string }
variable "cluster_name" { type = string }
variable "account_id" { type = string }
variable "partition" { type = string }
variable "tags" {
  type    = map(string)
  default = {}
}
