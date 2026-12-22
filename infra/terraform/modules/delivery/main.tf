# Archives longue durée et authentification de GitLab CI sans clé de compte de service.
resource "google_storage_bucket" "backups" {
  name                        = "${var.project_id}-${var.name}-backups"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning { enabled = true }
  # Verrou de rétention : même un administrateur compromis ne peut pas effacer les sauvegardes.
  retention_policy { retention_period = 30 * 24 * 3600 }
  lifecycle_rule {
    condition { age = 30 }
    action {
      type          = "SetStorageClass"
      storage_class = "COLDLINE"
    }
  }
  lifecycle_rule {
    condition { age = 365 }
    action { type = "Delete" }
  }
}

resource "google_iam_workload_identity_pool" "gitlab" {
  workload_identity_pool_id = "${var.name}-gitlab"
}

resource "google_iam_workload_identity_pool_provider" "gitlab" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.gitlab.workload_identity_pool_id
  workload_identity_pool_provider_id = "gitlab"
  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.project"    = "assertion.project_path"
    "attribute.ref_locked" = "assertion.ref_protected"
  }
  # Seules les branches protégées de ce projet précis peuvent déployer.
  attribute_condition = "assertion.project_path == '${var.gitlab_project}' && assertion.ref_protected == 'true'"
  oidc { issuer_uri = var.gitlab_url }
}

resource "google_service_account" "deployer" {
  account_id   = "${var.name}-deployer"
  display_name = "Déploiement ${var.name}"
}

resource "google_project_iam_member" "deployer" {
  project = var.project_id
  role    = "roles/container.developer"
  member  = google_service_account.deployer.member
}

resource "google_service_account_iam_member" "gitlab" {
  service_account_id = google_service_account.deployer.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.gitlab.name}/attribute.project/${var.gitlab_project}"
}
