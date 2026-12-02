resource "aws_vpc_peering_connection" "this" {
  vpc_id      = var.eks_vpc_id
  peer_vpc_id = var.database_vpc_id
  auto_accept = true
  tags        = var.tags
}

resource "aws_route" "eks_to_database" {
  for_each                  = toset(var.eks_route_table_ids)
  route_table_id            = each.value
  destination_cidr_block    = var.database_vpc_cidr
  vpc_peering_connection_id = aws_vpc_peering_connection.this.id
}

resource "aws_route" "database_to_eks" {
  for_each                  = toset(var.database_route_table_ids)
  route_table_id            = each.value
  destination_cidr_block    = var.eks_vpc_cidr
  vpc_peering_connection_id = aws_vpc_peering_connection.this.id
}

resource "aws_vpc_security_group_ingress_rule" "mysql_from_eks" {
  for_each          = toset(var.eks_private_subnet_cidrs)
  security_group_id = var.database_security_group_id
  cidr_ipv4         = each.value
  description       = "MySQL from kube-microservice EKS private subnet over VPC peering"
  ip_protocol       = "tcp"
  from_port         = 3306
  to_port           = 3306
  tags              = var.tags
}

