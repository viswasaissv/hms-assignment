"""Console smoke test — verifies frontend build artifacts exist."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"


def test_frontend_source_files_exist():
    assert (FRONTEND / "src" / "App.tsx").exists()
    assert (FRONTEND / "src" / "api.ts").exists()
    assert (FRONTEND / "index.html").exists()


def test_frontend_api_has_no_business_logic():
    """API module should only fetch — no SQL or classification."""
    api_src = (FRONTEND / "src" / "api.ts").read_text(encoding="utf-8")
    assert "SELECT" not in api_src
    assert "classify" not in api_src.lower()
    assert "fetch(" in api_src
