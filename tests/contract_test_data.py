"""Shared consumer-independent contract fixture data for schema tests."""

from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures/contracts"
EXAMPLE = (FIXTURES / "corbusier.toml").read_bytes()
FORBIDDEN = (
    "cluster_engine",
    "kind",
    "operator",
    "chart_version",
    "raw_manifest",
    "controller_image",
    "readiness_algorithm",
    "lifecycle_hook",
)
ALLOWED_FIELDS = {
    "": (
        "schema_version application image chart services "
        "environment health checks storage"
    ),
    "image": "context dockerfile",
    "chart": "path values bindings",
    "chart.bindings": (
        "image_repository image_tag image_pull_policy "
        "application_secret ingress_enabled ingress_host"
    ),
    "services": "postgres cache",
    "services.postgres": "database owner instances storage",
    "services.cache": "client_protocol topology",
    "environment.DATABASE_URL": "source codec",
    "health": "live ready",
    "storage": "writable_paths persistence_required",
    "checks": "migrations fixtures functional declarations",
}
