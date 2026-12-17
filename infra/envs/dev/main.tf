module "network" {
  source = "../../modules/network"
  name   = "shp-dev"
}

module "api_repo" {
  source = "../../modules/ecr"
  name   = "shp-dev-api"
}

module "alb" {
  source            = "../../modules/alb"
  name              = "shp-dev"
  vpc_id            = module.network.vpc_id
  subnet_ids        = module.network.public_subnet_ids
  security_group_id = module.network.alb_sg_id
}

module "ecs" {
  source            = "../../modules/ecs"
  name              = "shp-dev"
  image             = "${module.api_repo.repository_url}:v4"
  subnet_ids        = module.network.public_subnet_ids
  security_group_id = module.network.app_sg_id
  target_group_arn  = module.alb.target_group_arn
  db_host           = module.rds.address
  db_name           = var.db_name
  db_secret_arn     = module.rds.secret_arn
  queue_url         = module.orders_queue.url
  queue_arn         = module.orders_queue.arn

  depends_on = [module.alb] # listener must exist first
}

module "rds" {
  source            = "../../modules/rds"
  name              = "shp-dev"
  subnet_ids        = module.network.private_subnet_ids
  security_group_id = module.network.db_sg_id
  db_name           = var.db_name
  db_username       = var.db_username
}

module "orders_queue" {
  source = "../../modules/sqs"
  name   = "shp-dev-orders"
}

module "observability" {
  source         = "../../modules/observability"
  name           = "shp-dev"
  alert_email    = var.alert_email
  queue_name     = module.orders_queue.name
  dlq_name       = module.orders_queue.dlq_name
  alb_arn_suffix = module.alb.arn_suffix
  cluster_name   = "shp-dev"
  depends_on     = [module.ecs]
}

module "workflow" {
  investigator = var.investigator
  source       = "../../modules/workflow"
  name         = "shp-dev"
  topic_arn    = module.observability.topic_arn
  queue_url    = module.orders_queue.url
  queue_arn    = module.orders_queue.arn
  dlq_url      = module.orders_queue.dlq_url
  dlq_arn      = module.orders_queue.dlq_arn
}
