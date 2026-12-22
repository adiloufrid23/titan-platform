output "cluster_name" { value = google_container_cluster.main.name }
output "workload_pool" { value = google_container_cluster.main.workload_identity_config[0].workload_pool }
