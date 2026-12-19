from pathlib import Path
import time, tempfile, json

from backend.main import create_app
from fastapi.testclient import TestClient


def main():
    with (
        tempfile.TemporaryDirectory() as d,
        TestClient(create_app(Path(d) / "test.db"), base_url="http://localhost") as c,
    ):
        p = c.post(
            "/api/v1/projects",
            json=dict(
                subject="Türkçe",
                grade_level=6,
                estimated_minutes=10,
                output_language="tr",
                question_count=1,
                base_rev=0,
            ),
        ).json()
        path = "/api/v1/projects/" + p["id"]
        s = c.post(
            path + "/sources",
            json=dict(
                kind="text",
                text="Deniz, kitapları yağmurdan korumak için çantasına koydu. Eve gelince kitapları kuru buldu.",
                base_rev=0,
            ),
        ).json()
        b = s["blocks"][0]
        b.pop("source_id")
        b["teacher_confirmed"] = True
        c.put(
            path + "/sources/" + s["id"], json=dict(base_rev=1, blocks=[b])
        ).raise_for_status()
        r = c.post(
            path + "/generate",
            json=dict(
                base_rev=2,
                learning_goal="Metindeki neden sonuç ilişkisini açıklamak",
                support_preferences=p["support_preferences"],
            ),
        )
        r.raise_for_status()
        print(r.status_code, r.json(), flush=True)
        for i in range(120):
            j = c.get("/api/v1/jobs/" + r.json()["job_id"]).json()
            if j["status"] not in ("RUNNING", "QUEUED"):
                break
            time.sleep(1)
        print(
            json.dumps(
                [j, c.get(path).json().get("current_revision")],
                ensure_ascii=False,
                indent=2,
            )
        )
        if j["status"] != "SUCCEEDED":
            raise SystemExit(1)


if __name__ == "__main__":
    main()
