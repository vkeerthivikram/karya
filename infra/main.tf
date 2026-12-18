terraform {
  required_version = ">= 1.9"
  required_providers {
    google = { source = "hashicorp/google", version = "~> 6.0" }
  }
}
variable "project" { type = string }
variable "image" { type = string }
variable "admin_uid" { type = string }
variable "web_key" { type = string }
variable "compatible_base" { default = "" }
provider "google" {
  project = var.project
  region  = "us-central1"
}
data "google_project" "current" { project_id = var.project }
locals {
  region  = "us-central1"
  url     = "https://karya-${data.google_project.current.number}.us-central1.run.app"
  worker  = google_service_account.worker.email
  runtime = "serviceAccount:${google_service_account.api.email}"
}
resource "google_service_account" "api" { account_id = "karya-api" }
resource "google_service_account" "worker" { account_id = "karya-worker" }
resource "google_service_account_iam_member" "sign" {
  service_account_id = google_service_account.worker.name
  role               = "roles/iam.serviceAccountUser"
  member             = local.runtime
}
resource "google_project_iam_member" "access" {
  for_each = toset(["roles/firebaseauth.viewer", "roles/cloudtasks.enqueuer"])
  role     = each.key
  project  = var.project
  member   = local.runtime
}
resource "google_secret_manager_secret" "ai" {
  secret_id = "karya-ai"
  replication {
    auto {}
  }
}
resource "google_secret_manager_secret_iam_member" "ai_add" {
  secret_id = google_secret_manager_secret.ai.secret_id
  role      = "roles/secretmanager.secretVersionAdder"
  member    = local.runtime
}
resource "google_secret_manager_secret_iam_member" "read" {
  for_each   = toset(["karya-db", "karya-mail", "karya-ai"])
  secret_id  = each.key
  role       = "roles/secretmanager.secretAccessor"
  member     = local.runtime
  depends_on = [google_secret_manager_secret.ai]
}
resource "google_cloud_tasks_queue" "mail" {
  name     = "karya-mail"
  location = local.region
  rate_limits {
    max_concurrent_dispatches = 1
    max_dispatches_per_second = 1
  }
}
resource "google_cloud_run_v2_service" "api" {
  name                = "karya"
  location            = local.region
  deletion_protection = true
  depends_on          = [google_secret_manager_secret_iam_member.read]
  template {
    service_account = google_service_account.api.email
    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }
    max_instance_request_concurrency = 8
    containers {
      image = var.image
      resources {
        limits   = { cpu = "1", memory = "512Mi" }
        cpu_idle = true
      }
      dynamic "env" {
        for_each = { SSL_CERT_FILE = "/etc/ssl/certs/ca-certificates.crt", SERVICE_URL = local.url, QUEUE = google_cloud_tasks_queue.mail.id, WORKER = local.worker, GOOGLE_CLOUD_PROJECT = var.project, WEB_KEY = var.web_key, AUTH_DOMAIN = "${var.project}.firebaseapp.com", ADMIN_UID = var.admin_uid, AI_SECRET = google_secret_manager_secret.ai.id, APPROVED_AI_BASE = var.compatible_base }
        content {
          name  = env.key
          value = env.value
        }
      }
      dynamic "env" {
        for_each = { DATABASE_URL = "karya-db", RESEND_KEY = "karya-mail" }
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value
              version = "latest"
            }
          }
        }
      }
    }
  }
}
resource "google_cloud_run_v2_service_iam_member" "public" {
  location = local.region
  name     = google_cloud_run_v2_service.api.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}
resource "google_cloud_scheduler_job" "recover" {
  name     = "karya-recover"
  region   = local.region
  schedule = "17 * * * *"
  http_target {
    uri         = "${local.url}/internal/tick"
    http_method = "POST"
    oidc_token {
      service_account_email = local.worker
      audience              = local.url
    }
  }
  depends_on = [google_cloud_run_v2_service_iam_member.public]
}
output "service_url" { value = google_cloud_run_v2_service.api.uri }
