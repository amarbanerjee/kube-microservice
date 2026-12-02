resource "aws_vpc_security_group_ingress_rule" "bastion_to_eks_api" {
  security_group_id            = var.eks_cluster_security_group_id
  referenced_security_group_id = var.bastion_security_group_id
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
  description                  = "HTTPS from the bastion to the private EKS API endpoint"
  tags                         = var.tags
}
