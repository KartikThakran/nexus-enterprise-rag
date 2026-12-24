"""Load the synthetic examples via HTTP from the API container."""
import os
from pathlib import Path

import httpx

with httpx.Client(base_url="http://localhost:8000", timeout=60,
                  headers={"X-API-Key": os.environ["ADMIN_KEY"]}) as client:
    for path in sorted(Path("samples").glob("*")):
        response = client.post("/documents", files={"file": (path.name, path.read_bytes())},
                               data={"collection": "Examples"})
        if response.status_code == 409:
            print(path.name, "already indexed")
        else:
            response.raise_for_status()
            print(path.name, response.json()["chunks"], "passages")
