import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture
def postgres_port():
    """PostgreSQL n'est pas publié sur l'hôte : on le joint par l'adresse du conteneur."""
    from test_platform import ENV

    address = subprocess.run(
        ["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", "titan-postgres-1"],
        capture_output=True, text=True, check=True).stdout.strip()
    return f"postgresql://titan_ro:{ENV['READONLY_DB_PASSWORD']}@{address}:5432/titan"
