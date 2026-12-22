output "deployer_email" { value = google_service_account.deployer.email }
output "identity_provider" { value = google_iam_workload_identity_pool_provider.gitlab.name }
