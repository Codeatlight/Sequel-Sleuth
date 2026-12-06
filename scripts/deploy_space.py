"""Upload the project to a Hugging Face Space, which builds and runs the Dockerfile.

The Space gets the files git tracks, as they are in the working folder, with the
settings block Hugging Face reads added to the top of its copy of README.md.
The upload goes through Hugging Face's API, which stores images and spreadsheets
the way the Hub requires, so the GitHub history needs no changes.

GitHub runs this on every push to main (.github/workflows/deploy-space.yml).
To run it by hand instead:
    pip install huggingface_hub
    hf auth login          (paste a Hugging Face access token with write access)

Usage: python scripts/deploy_space.py <user>/<space-name>

GROQ_API_KEY is not uploaded: add it in the Space's Settings, under
"Variables and secrets", as a secret.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[1]

# Read by Hugging Face from the top of the Space's README.md
SPACE_SETTINGS = """---
title: SEQUEL Sleuth
emoji: 🔎
colorFrom: red
colorTo: yellow
sdk: docker
app_port: 8000
short_description: An AI agent that answers questions about a database in SQL
license: mit
pinned: false
---

"""


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True)
    return [f for f in out.stdout.decode().split("\0") if f]


def main() -> None:
    if len(sys.argv) != 2 or "/" not in sys.argv[1]:
        sys.exit("Usage: python scripts/deploy_space.py <user>/<space-name>")
    repo_id = sys.argv[1]

    status = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, check=True, capture_output=True, text=True)
    if status.stdout.strip():
        print("Note: there are uncommitted changes; the Space gets the files as they are now.")

    api = HfApi()
    api.create_repo(repo_id, repo_type="space", space_sdk="docker", private=False, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for name in tracked_files():
            source = ROOT / name
            if source.is_file():
                (stage / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, stage / name)
        readme = stage / "README.md"
        readme.write_text(SPACE_SETTINGS + readme.read_text(encoding="utf-8"), encoding="utf-8")

        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        # delete_patterns removes files from the Space that are no longer in the project
        api.upload_folder(repo_id=repo_id, repo_type="space", folder_path=stage,
                          commit_message=f"Deploy {commit}", delete_patterns="*")

    print(f"Uploaded. The Space builds now: https://huggingface.co/spaces/{repo_id}")


if __name__ == "__main__":
    main()
