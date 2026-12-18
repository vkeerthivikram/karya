variable "project" {
  type = string
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,24}[a-z0-9]$", var.project))
    error_message = "Use a globally unique 6–26 character Google project ID."
  }
}
variable "billing_account" {
  type      = string
  sensitive = true
}
variable "org_id" {
  type    = string
  default = null
}
variable "budget_currency" {
  type    = string
  default = "USD"
}
variable "budget_units" {
  type    = number
  default = 2
  validation {
    condition     = var.budget_units > 0 && floor(var.budget_units) == var.budget_units
    error_message = "Enter a positive whole number in the billing currency."
  }
}
provider "google-beta" {
  user_project_override = true
}
provider "google-beta" {
  alias                 = "initial"
  user_project_override = false
}
provider "google" {}
resource "google_project" "karya" {
  provider            = google-beta.initial
  name                = "Karya"
  project_id          = var.project
  billing_account     = var.billing_account
  org_id              = var.org_id
  auto_create_network = false
  deletion_policy     = "PREVENT"
  labels              = { firebase = "enabled" }
  lifecycle { prevent_destroy = true }
}
resource "google_project_service" "apis" {
  provider           = google-beta.initial
  for_each           = toset(["serviceusage", "cloudresourcemanager", "cloudbilling", "billingbudgets", "firebase", "firebasehosting", "identitytoolkit", "iam", "iamcredentials", "sts", "artifactregistry", "run", "cloudtasks", "cloudscheduler", "secretmanager", "logging", "monitoring"])
  project            = google_project.karya.project_id
  service            = "${each.key}.googleapis.com"
  disable_on_destroy = false
}
resource "google_billing_budget" "monthly" {
  billing_account = var.billing_account
  display_name    = "Karya monthly usage"
  budget_filter { projects = ["projects/${google_project.karya.number}"] }
  amount {
    specified_amount {
      currency_code = var.budget_currency
      units         = tostring(var.budget_units)
    }
  }
  dynamic "threshold_rules" {
    for_each = [0.5, 0.8, 1]
    content { threshold_percent = threshold_rules.value }
  }
  depends_on = [google_project_service.apis]
}
resource "google_firebase_project" "karya" {
  provider   = google-beta
  project    = google_project.karya.project_id
  depends_on = [google_project_service.apis]
}
resource "google_firebase_web_app" "karya" {
  provider        = google-beta
  project         = google_firebase_project.karya.project
  display_name    = "Karya web"
  deletion_policy = "ABANDON"
}
data "google_firebase_web_app_config" "web" {
  provider   = google-beta
  project    = google_firebase_project.karya.project
  web_app_id = google_firebase_web_app.karya.app_id
}
resource "google_firebase_hosting_site" "web" {
  provider = google-beta
  project  = google_firebase_project.karya.project
  site_id  = "${var.project}-web"
  app_id   = google_firebase_web_app.karya.app_id
}
resource "google_firebase_hosting_custom_domain" "karya" {
  provider              = google-beta
  project               = google_firebase_project.karya.project
  site_id               = google_firebase_hosting_site.web.site_id
  custom_domain         = "karya.vkvikram.com"
  wait_dns_verification = false
}
resource "google_identity_platform_config" "auth" {
  provider           = google-beta
  project            = google_firebase_project.karya.project
  authorized_domains = ["karya.vkvikram.com", "${var.project}.firebaseapp.com", "${var.project}-web.web.app", "${var.project}-web.firebaseapp.com"]
  sign_in {
    email {
      enabled           = true
      password_required = true
    }
  }
  mfa {
    state = "ENABLED"
    provider_configs {
      state = "ENABLED"
      totp_provider_config { adjacent_intervals = 1 }
    }
  }
}
resource "google_artifact_registry_repository" "api" {
  project       = google_project.karya.project_id
  location      = "us-central1"
  repository_id = "karya"
  format        = "DOCKER"
  depends_on    = [google_project_service.apis]
}
resource "google_secret_manager_secret" "runtime" {
  for_each  = toset(["karya-db", "karya-mail"])
  project   = google_project.karya.project_id
  secret_id = each.key
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}
output "project" { value = google_project.karya.project_id }
output "web_key" {
  value     = data.google_firebase_web_app_config.web.api_key
  sensitive = true
}
output "site" { value = google_firebase_hosting_site.web.site_id }
output "dns" { value = google_firebase_hosting_custom_domain.karya.required_dns_updates }
