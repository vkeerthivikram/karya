variable "trusted_github_owner_id" {
  type        = string
  description = "Confirm the owner of the upstream deployment repository"
  validation {
    condition     = var.trusted_github_owner_id == "61373970"
    error_message = "Forks must replace the GitHub trust policy, workflow identity and repository IDs before deploying."
  }
}
# Only the fixed upstream workflow may exchange a GitHub token for a short-lived identity.
resource "google_iam_workload_identity_pool" "github" {
  project                   = google_project.karya.project_id
  workload_identity_pool_id = "karya-github"
  depends_on                = [google_project_service.apis]
}
resource "google_iam_workload_identity_pool_provider" "github" {
  project                            = google_project.karya.project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "actions"
  oidc { issuer_uri = "https://token.actions.githubusercontent.com" }
  attribute_mapping = {
    "google.subject"          = "assertion.sub"
    "attribute.repository_id" = "assertion.repository_id"
  }
  attribute_condition = join(" && ", [
    "assertion.repository_id == '1501934974'",
    "assertion.repository_owner_id == '${var.trusted_github_owner_id}'",
    "assertion.actor_id == '61373970'",
    "assertion.ref == 'refs/heads/main'",
    "assertion.event_name == 'workflow_dispatch'",
    "assertion.environment == 'production'",
    "assertion.workflow_ref == 'vkeerthivikram/karya/.github/workflows/ci.yml@refs/heads/main'"
  ])
}
resource "google_service_account" "release" {
  project    = google_project.karya.project_id
  account_id = "karya-release"
  depends_on = [google_project_service.apis]
}
resource "google_service_account_iam_member" "release" {
  service_account_id = google_service_account.release.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository_id/1501934974"
}
resource "google_artifact_registry_repository_iam_member" "release" {
  project    = google_project.karya.project_id
  location   = google_artifact_registry_repository.api.location
  repository = google_artifact_registry_repository.api.repository_id
  role       = "roles/artifactregistry.writer"
  member     = "serviceAccount:${google_service_account.release.email}"
}
resource "google_secret_manager_secret_iam_member" "release" {
  for_each  = google_secret_manager_secret.runtime
  project   = google_project.karya.project_id
  secret_id = each.value.secret_id
  role      = "roles/secretmanager.secretVersionAdder"
  member    = "serviceAccount:${google_service_account.release.email}"
}
resource "google_project_iam_member" "release" {
  for_each = toset(["roles/firebasehosting.admin", "roles/serviceusage.serviceUsageConsumer", "roles/firebase.viewer"])
  project  = google_project.karya.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.release.email}"
}
output "github_provider" { value = google_iam_workload_identity_pool_provider.github.name }
output "github_deployer" { value = google_service_account.release.email }
