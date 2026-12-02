output "bastion_to_eks_api_rule_id" {
  value = aws_vpc_security_group_ingress_rule.bastion_to_eks_api.id
}
