output "cluster_name" { value = module.eks.cluster_name }
output "cluster_region" { value = var.aws_region }
output "cluster_endpoint" { value = module.eks.cluster_endpoint }
output "bastion_instance_id" { value = module.bastion.instance_id }
output "bastion_ssm_command" { value = "aws ssm start-session --target ${module.bastion.instance_id} --region ${var.aws_region}" }
output "bastion_ssh_command" { value = "ssh -i <path-to-private-key.pem> ec2-user@${module.bastion.public_dns}" }
output "bastion_public_ip" { value = module.bastion.public_ip }
output "bastion_public_dns" { value = module.bastion.public_dns }
output "kubectl_update_command" { value = "aws eks update-kubeconfig --name ${module.eks.cluster_name} --region ${var.aws_region}" }
output "ecr_repository_urls" {
  description = "Private ECR image repositories for each backend service."
  value       = module.ecr.repository_urls
}

output "application_secret_arn" {
  description = "Dedicated Secrets Manager secret for backend application credentials."
  value       = module.secrets.secret_arn
}
