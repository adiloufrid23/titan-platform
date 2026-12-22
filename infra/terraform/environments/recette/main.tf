terraform {
  required_version = ">= 1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.12"
    }
  }
  # Bucket fourni à l'initialisation : terraform init -backend-config="bucket=..."
  backend "gcs" { prefix = "titan/recette" }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

locals { name = "titan-recette" }

module "network" {
  source        = "../../modules/network"
  name          = local.name
  region        = var.region
  nodes_cidr    = "10.10.0.0/20"
  pods_cidr     = "10.20.0.0/16"
  services_cidr = "10.10.16.0/20"
}

module "gke" {
  source              = "../../modules/gke"
  project_id          = var.project_id
  name                = local.name
  region              = var.region
  network_id          = module.network.network_id
  subnetwork_id       = module.network.subnetwork_id
  master_cidr         = "172.16.0.0/28"
  admin_cidrs         = var.admin_cidrs
  machine_type        = "e2-standard-2"
  min_nodes_per_zone  = 1
  max_nodes_per_zone  = 2
  deletion_protection = false
}

module "database" {
  source                 = "../../modules/database"
  name                   = local.name
  region                 = var.region
  network_id             = module.network.network_id
  private_services_ready = module.network.private_services_ready
  workload_pool          = module.gke.workload_pool
  tier                   = "db-custom-1-3840"
  high_availability      = false
  retained_backups       = 7
  deletion_protection    = false
}

module "delivery" {
  source         = "../../modules/delivery"
  project_id     = var.project_id
  name           = local.name
  region         = var.region
  gitlab_url     = var.gitlab_url
  gitlab_project = var.gitlab_project
}
