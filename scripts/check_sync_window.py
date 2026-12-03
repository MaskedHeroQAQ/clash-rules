"""Skip a scheduled retry only after a real sync succeeded this UTC window."""

import json
import os
from datetime import datetime, timedelta, timezone
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

WORKFLOW = "sync-webrtc-rules.yml"
PUBLISH_STEP = "Publish only changed rule assets"


def sync_is_due(api_get, now, current_run):
    start = now.replace(hour=now.hour // 6 * 6, minute=0, second=0, microsecond=0)
    # A delayed retry may have been created in the previous window.
    query = urlencode({
        "branch": "main",
        "status": "success",
        "created": ">=" + (start - timedelta(days=1)).isoformat(timespec="seconds"),
        "per_page": 100,
    })
    runs = api_get(f"/actions/workflows/{WORKFLOW}/runs?{query}")["workflow_runs"]
    for run in runs:
        if run["id"] == current_run or run["event"] not in {"schedule", "workflow_dispatch"}:
            continue
        if datetime.fromisoformat(run["updated_at"]) < start:
            continue
        jobs = api_get(f"/actions/runs/{run['id']}/jobs?filter=latest")["jobs"]
        for job in jobs:
            if job["name"] != "sync" or job["conclusion"] != "success":
                continue
            for step in job["steps"]:
                if step["name"] != PUBLISH_STEP or step["conclusion"] != "success":
                    continue
                completed = step.get("completed_at")
                if completed and start <= datetime.fromisoformat(completed) <= now:
                    return False
    return True


def main():
    def api_get(path):
        request = Request(
            f"{os.environ['GITHUB_API_URL']}/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
            },
        )
        with urlopen(request, timeout=10) as response:
            return json.load(response)

    try:
        due = sync_is_due(api_get, datetime.now(timezone.utc), int(os.environ["GITHUB_RUN_ID"]))
    except (URLError, OSError, TypeError, ValueError, KeyError):
        print("::warning::Could not confirm the last sync; running the validated sync instead.")
        due = True

    print("Sync due." if due else "A successful sync already covered this window.")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"due={str(due).lower()}\n")


if __name__ == "__main__":
    main()
