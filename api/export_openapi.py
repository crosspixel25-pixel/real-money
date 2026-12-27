"""Dump the FastAPI OpenAPI schema to api/openapi.json."""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ENV", "development")

from backend.app.main import app  # noqa: E402

if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "openapi.json")
    with open(out, "w") as f:
        json.dump(app.openapi(), f, indent=2)
    print(f"wrote {out} ({len(app.openapi()['paths'])} paths)")
