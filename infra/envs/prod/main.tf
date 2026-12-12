module "network" {
  source           = "../../modules/network"
  name             = "shp-prod"
  enable_endpoints = true
}

module "api_repo" {
  source = "../../modules/ecr"
  name   = "shp-prod-api"
}

module "alb" {
  source            = "../../modules/alb"
  name              = "shp-prod"
  certificate_arn   = var.certificate_arn
  vpc_id            = module.network.vpc_id
  subnet_ids        = module.network.public_subnet_ids
  security_group_id = module.network.alb_sg_id
}

module "ecs" {
  source            = "../../modules/ecs"
  name              = "shp-prod"
  image             = var.image
  subnet_ids        = module.network.private_subnet_ids
  assign_public_ip  = false
  security_group_id = module.network.app_sg_id
  target_group_arn  = module.alb.target_group_arn
  db_host           = module.rds.address
  db_name           = var.db_name
  db_secret_arn     = module.rds.secret_arn
  queue_url         = module.orders_queue.url
  queue_arn         = module.orders_queue.arn

  depends_on = [module.alb, module.network] # listener must exist first
}

module "rds" {
  source                = "../../modules/rds"
  name                  = "shp-prod"
  subnet_ids            = module.network.private_subnet_ids
  security_group_id     = module.network.db_sg_id
  db_name               = var.db_name
  db_username           = var.db_username
  backup_retention_days = 7
  protect_data          = true
}

module "orders_queue" {
  source = "../../modules/sqs"
  name   = "shp-prod-orders"
}

module "observability" {
  source         = "../../modules/observability"
  name           = "shp-prod"
  alert_email    = var.alert_email
  queue_name     = module.orders_queue.name
  dlq_name       = module.orders_queue.dlq_name
  alb_arn_suffix = module.alb.arn_suffix
  cluster_name   = "shp-prod"
  depends_on     = [module.ecs]
}

module "workflow" {
  source    = "../../modules/workflow"
  name      = "shp-prod"
  topic_arn = module.observability.topic_arn
  queue_url = module.orders_queue.url
  queue_arn = module.orders_queue.arn
  dlq_url   = module.orders_queue.dlq_url
  dlq_arn   = module.orders_queue.dlq_arn
}