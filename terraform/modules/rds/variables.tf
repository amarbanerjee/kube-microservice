variable "name" { type = string }
variable "vpc_id" { type = string }
variable "subnet_ids" { type = list(string) }
variable "allowed_client_security_groups" { type = map(string) }
variable "db_name" { type = string }
variable "username" { type = string }
variable "instance_class" { type = string }
variable "engine_version" {
  type    = string
  default = "16"
}
variable "tags" {
  type    = map(string)
  default = {}
}
