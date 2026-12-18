mock_provider "google" {}
mock_provider "google-beta" {}
mock_provider "google-beta" {
  alias = "initial"
}
variables {
  trusted_github_owner_id = "61373970"
  project                 = "karya-smoke-123456"
  billing_account         = "000000-000000-000000"
}
run "isolated_bootstrap" {
  command = plan
  assert {
    condition     = alltrue([for fragment in ["assertion.actor_id == '61373970'", "assertion.repository_id == '1501934974'", "assertion.environment == 'production'", "assertion.ref == 'refs/heads/main'", "assertion.event_name == 'workflow_dispatch'", "vkeerthivikram/karya/.github/workflows/ci.yml@refs/heads/main"] : strcontains(google_iam_workload_identity_pool_provider.github.attribute_condition, fragment)])
    error_message = "Deployment must be bound to the owner, production and upstream main."
  }
  assert {
    condition     = google_project.karya.deletion_policy == "PREVENT" && google_firebase_hosting_site.web.site_id == "karya-smoke-123456-web"
    error_message = "Check dedicated project protection and hosting."
  }
  assert {
    condition     = length(google_secret_manager_secret.runtime) == 2
    error_message = "Expected runtime mail and database secret containers."
  }
}
