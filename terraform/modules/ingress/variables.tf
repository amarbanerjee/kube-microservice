variable "name" { type = string }
variable "cluster_name" { type = string }
variable "cluster_endpoint" { type = string }
variable "cluster_ca_data" { type = string }
variable "cluster_version" { type = string }
variable "vpc_id" { type = string }
variable "region" {
  type    = string
  default = "ap-southeast-2"
}
variable "account_id" { type = string }
variable "partition" { type = string }
variable "tags" {
  type    = map(string)
  default = {}
}
