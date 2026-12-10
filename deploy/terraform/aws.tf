# PostgreSQL (RDS)
resource "aws_db_instance" "postgres" {
  identifier                  = "booking"
  engine                      = "postgres"
  engine_version              = "17"
  instance_class              = "db.t4g.micro"
  allocated_storage           = 20
  db_name                     = "booking"
  username                    = "app"
  manage_master_user_password = true # пароль генерирует AWS и кладёт в Secrets Manager
  storage_encrypted           = true
  backup_retention_period     = 7
  deletion_protection         = true
  skip_final_snapshot         = false
  final_snapshot_identifier   = "booking-final"
}

# Redis (ElastiCache)
resource "aws_elasticache_cluster" "redis" {
  cluster_id      = "booking"
  engine          = "redis"
  node_type       = "cache.t4g.micro"
  num_cache_nodes = 1
}

resource "aws_s3_bucket" "media" {
  bucket_prefix = "booking-media-"
}

resource "aws_s3_bucket_public_access_block" "media" {
  bucket                  = aws_s3_bucket.media.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_sqs_queue" "dead_letters" {
  name = "notifications-dlq"
}

resource "aws_sqs_queue" "notifications" {
  name = "notifications"
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dead_letters.arn
    maxReceiveCount     = 3
  })
}

resource "aws_ses_domain_identity" "mail" {
  domain = var.domain
}

resource "aws_secretsmanager_secret" "app" {
  name = "booking/app" # значения заносятся отдельно, не через Terraform
}

resource "aws_ecr_repository" "app" {
  name = "booking"
  image_scanning_configuration {
    scan_on_push = true
  }
}
