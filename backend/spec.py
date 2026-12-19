from pathlib import Path

import yaml

from .main import app

if __name__ == "__main__":
    schema = app.openapi()
    schema["security"] = []
    Path("contracts/openapi.yaml").write_text(
        yaml.safe_dump(schema, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
