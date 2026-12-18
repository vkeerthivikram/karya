mock_provider "google" {
  mock_data "google_project" { defaults = { number = "123456789101" } }
}
variables {
  project   = "karya-smoke-123456"
  image     = "us-central1-docker.pkg.dev/karya-smoke-123456/karya/api:testing"
  web_key   = "web-config-placeholder"
  admin_uid = "test-user"
}
run "isolated_service" {
  command = plan
  assert {
    condition     = google_cloud_run_v2_service.api.template[0].scaling[0].min_instance_count == 0 && google_cloud_run_v2_service.api.template[0].scaling[0].max_instance_count == 2
    error_message = "Keep the cost controls."
  }
  assert {
    condition     = google_cloud_scheduler_job.recover.http_target[0].oidc_token[0].audience == "https://karya-123456789101.us-central1.run.app"
    error_message = "Queue target must match token audience."
  }
}
