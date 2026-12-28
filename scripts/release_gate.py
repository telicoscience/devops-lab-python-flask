"""Check the exact merged revision before a separate job can request OIDC."""
import json
import os
import subprocess
import sys


def github(path):
    result = subprocess.run(
        ["gh", "api", "--paginate", "--slurp", path],
        text=True, capture_output=True, check=True, timeout=60,
    )
    pages = json.loads(result.stdout)
    if not pages:
        raise ValueError("No API response")
    if isinstance(pages[0], list):
        return [item for page in pages for item in page]
    return pages[0]


def eligible(env, api=github):
    if (env.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or env.get("GITHUB_REF") != "refs/heads/main"):
        return False
    sha = env["GITHUB_SHA"]
    repo = env["GITHUB_REPOSITORY"]
    root = f"repos/{repo}"
    if api(f"{root}/branches/main")["commit"]["sha"] != sha:
        return False
    for match in api(f"{root}/commits/{sha}/pulls"):
        path = f"{root}/pulls/{match['number']}"
        pr = api(path)
        if (not pr["merged"] or pr["merge_commit_sha"] != sha
                or pr["base"]["ref"] != "main"
                or pr["base"]["repo"]["full_name"] != repo):
            continue
        files = api(path + "/files")
        if len(files) != pr["changed_files"] or not any(
            f["filename"] in {"Dockerfile", "requirements.txt", "config.py",
                              "wsgi.py", "ecs-taskdef.json"}
            or (f["filename"].startswith("application/")
                and f["filename"].endswith(".py"))
            for f in files
        ):
            continue
        verdicts = {}
        for review in api(path + "/reviews"):
            if (review["user"]["id"] == pr["user"]["id"]
                    or review["author_association"] not in
                    {"OWNER", "MEMBER", "COLLABORATOR"}
                    or review["state"] not in
                    {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}):
                continue
            verdicts[review["user"]["id"]] = review
        if any(r["state"] == "CHANGES_REQUESTED" for r in verdicts.values()):
            continue
        if any(r["state"] == "APPROVED"
               and r["commit_id"] == pr["head"]["sha"]
               and r["submitted_at"] <= pr["merged_at"]
               for r in verdicts.values()):
            return True
    return False


if __name__ == "__main__":
    if not eligible(os.environ):
        sys.exit("Require a reviewed runtime PR at main HEAD.")
    print("Reviewed runtime revision verified.")
