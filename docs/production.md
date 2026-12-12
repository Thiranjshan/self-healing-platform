# Production configuration (not deployed)

`infra/envs/prod` has separate state at `prod/terraform.tfstate`, distinct resource
names/tags, private ECS tasks without public IPs, ECR/logs/SQS/Secrets Manager
interface endpoints, an S3 gateway endpoint, mandatory HTTPS certificate, seven-day
RDS backups and deletion protection. CloudTrail management events go to an
encrypted, versioned private S3 bucket with log-file validation enabled.

Prerequisites: an issued ACM certificate for a domain you control in Sydney, an
existing image digest compatible with both services, deployment permissions and a
cost review. Interface endpoints are billed per AZ; RDS/ECS/ALB and audit storage
also cost money. This configuration has not been applied or fault-tested. Current
GitHub workflows deploy dev only. No production environment has been created.

Provide db_name, db_username, alert_email, certificate_arn and image as input
variables. Initialize the backend only after confirming the account and state key.
Review a production plan independently. Final RDS snapshots use `shp-prod-final`;
before a later teardown, choose a unique final snapshot name if that name already
exists. Disable deletion protection only as a deliberate teardown step.

Before claiming production readiness: configure protected release approval,
validate HTTPS/DNS, test restore from backup, verify CloudTrail delivery and retention,
review endpoint/IAM policies, enable the deferred image vulnerability gate, use an
application DB user instead of the current master credentials, and load-test the API.
The current simple Python HTTP server is a demonstration service.
