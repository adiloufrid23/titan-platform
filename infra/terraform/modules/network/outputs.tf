output "network_id" { value = google_compute_network.main.id }
output "subnetwork_id" { value = google_compute_subnetwork.gke.id }

# Force l'ordre : Cloud SQL en IP privée exige que le peering existe déjà.
output "private_services_ready" { value = google_service_networking_connection.services.id }
