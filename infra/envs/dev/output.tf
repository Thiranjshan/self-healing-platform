output "vpc_id" {
  value = module.network.vpc_id
}

output "api_repository_url" {
  value = module.api_repo.repository_url
}

output "alb_dns_name" {
  value = module.alb.dns_name
}