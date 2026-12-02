output "eks_cluster_role_arn" { value = aws_iam_role.eks_cluster.arn }
output "eks_node_role_arn" { value = aws_iam_role.eks_node.arn }
output "cni_role_arn" { value = aws_iam_role.cni.arn }
output "bastion_role_arn" { value = aws_iam_role.bastion.arn }
output "bastion_role_name" { value = aws_iam_role.bastion.name }
output "bastion_instance_profile_name" { value = aws_iam_instance_profile.bastion.name }
