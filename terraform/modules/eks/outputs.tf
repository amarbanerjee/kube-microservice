output "cluster_name" { value = aws_eks_cluster.this.name }
output "cluster_endpoint" { value = data.aws_eks_cluster.this.endpoint }
output "cluster_certificate_authority_data" { value = data.aws_eks_cluster.this.certificate_authority[0].data }
output "node_security_group_id" { value = aws_eks_cluster.this.vpc_config[0].cluster_security_group_id }
output "cluster_security_group_id" { value = aws_eks_cluster.this.vpc_config[0].cluster_security_group_id }
