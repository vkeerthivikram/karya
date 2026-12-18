
resource "google_service_account_iam_member" "release_runtime" {
  service_account_id = google_service_account.api.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:karya-release@${var.project}.iam.gserviceaccount.com"
}
resource "google_cloud_run_v2_service_iam_member" "release" {
  location = local.region
  name     = google_cloud_run_v2_service.api.name
  role     = "roles/run.developer"
  member   = "serviceAccount:karya-release@${var.project}.iam.gserviceaccount.com"
}
