variable "project_id" { type = string }
variable "admin_cidrs" { type = map(string) }
variable "gitlab_project" { type = string }
variable "region" {
  type    = string
  default = "europe-west9" # Paris
}
variable "gitlab_url" {
  type    = string
  default = "https://gitlab.com"
}
