# Cloud SQL PostgreSQL : IP privée, TLS obligatoire, restauration à la seconde près.
resource "google_sql_database_instance" "main" {
  name                = "${var.name}-pg"
  region              = var.region
  database_version    = "POSTGRES_16"
  deletion_protection = var.deletion_protection

  settings {
    tier              = var.tier
    edition           = "ENTERPRISE"
    availability_type = var.high_availability ? "REGIONAL" : "ZONAL"
    disk_autoresize   = true

    ip_configuration {
      ipv4_enabled    = false
      private_network = var.network_id
      ssl_mode        = "ENCRYPTED_ONLY"
    }
    backup_configuration {
      enabled                        = true
      start_time                     = "02:30"
      point_in_time_recovery_enabled = true
      transaction_log_retention_days = 7
      backup_retention_settings { retained_backups = var.retained_backups }
    }
    insights_config {
      query_insights_enabled  = true
      record_application_tags = true
    }
    dynamic "database_flags" {
      for_each = {
        log_min_duration_statement          = "500"
        log_lock_waits                      = "on"
        log_connections                     = "on"
        log_disconnections                  = "on"
        log_checkpoints                     = "on"
        log_statement                       = "ddl"
        log_error_verbosity                 = "default"
        "cloudsql.enable_pgaudit"           = "on"
        "pgaudit.log"                       = "ddl,role"
        idle_in_transaction_session_timeout = "60000"
      }
      content {
        name  = database_flags.key
        value = database_flags.value
      }
    }
  }
  depends_on = [var.private_services_ready]
}

resource "google_sql_database" "titan" {
  name     = "titan"
  instance = google_sql_database_instance.main.name
}

# Les secrets sont créés vides : leur valeur est posée hors Terraform pour ne pas finir dans l'état.
resource "google_secret_manager_secret" "app" {
  for_each  = toset(["titan-database-url", "titan-api-key", "titan-db-admin"])
  secret_id = each.value
  replication {
    auto {}
  }
}

resource "google_service_account" "external_secrets" {
  account_id   = "${var.name}-eso"
  display_name = "External Secrets ${var.name}"
}

resource "google_secret_manager_secret_iam_member" "read" {
  for_each  = google_secret_manager_secret.app
  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.external_secrets.member
}

resource "google_service_account_iam_member" "external_secrets" {
  service_account_id = google_service_account.external_secrets.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${var.workload_pool}[external-secrets/external-secrets]"
}
