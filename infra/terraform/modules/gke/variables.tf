variable "project_id" { type = string }
variable "name" { type = string }
variable "region" { type = string }
variable "network_id" { type = string }
variable "subnetwork_id" { type = string }
variable "master_cidr" { type = string }
variable "machine_type" { type = string }
variable "min_nodes_per_zone" { type = number }
variable "max_nodes_per_zone" { type = number }
variable "deletion_protection" { type = bool }

variable "admin_cidrs" {
  description = "Réseaux autorisés à joindre l'API Kubernetes (nom => CIDR)."
  type        = map(string)
  validation {
    condition     = !contains(values(var.admin_cidrs), "0.0.0.0/0")
    error_message = "L'API Kubernetes ne doit jamais être ouverte à Internet."
  }
}
