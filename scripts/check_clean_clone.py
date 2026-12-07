"""Build and smoke-test a disposable local clone without copying models or secrets."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4


def main() -> None:
    root = Path.cwd().resolve()
    temporary_root = (root / ".cache").resolve()
    temporary_root.mkdir(exist_ok=True)
    clone = temporary_root / ("clean-clone-" + uuid4().hex)
    if clone.resolve().parent != temporary_root or not temporary_root.is_relative_to(root):
        raise RuntimeError("Unsafe clone path")
    tag = uuid4().hex
    backend_image = f"enterprise-clean-backend:{tag}"
    frontend_image = f"enterprise-clean-frontend:{tag}"
    env = os.environ.copy()
    env.update({"POSTGRES_DB": "smoke_db", "POSTGRES_USER": "smoke_user", "POSTGRES_PASSWORD": "smoke_password", "BACKEND_IMAGE": backend_image, "FRONTEND_IMAGE": frontend_image})
    npm = ["cmd.exe", "/d", "/c", "npm.cmd"] if sys.platform == "win32" else ["npm"]
    try:
        subprocess.run(["git", "-c", f"safe.directory={root.as_posix()}", "-c", f"safe.directory={(root / '.git').as_posix()}", "clone", "--no-hardlinks", str(root), str(clone)], check=True)
        if any((clone / path).exists() for path in (".env", ".venv", "models", "artifacts")):
            raise RuntimeError("Clone unexpectedly contains local secrets or models")
        status = subprocess.run(["git", "status", "--porcelain"], cwd=clone, check=True, capture_output=True, text=True)
        if status.stdout.strip():
            raise RuntimeError("The clone is not clean")
        override_dir = clone / ".cache"
        override_dir.mkdir()
        override = override_dir / "compose-smoke.yml"
        override.write_text("services:\n  backend:\n    image: ${BACKEND_IMAGE}\n  a2a:\n    image: ${BACKEND_IMAGE}\n  frontend:\n    image: ${FRONTEND_IMAGE}\n", encoding="utf-8")
        env["COMPOSE_FILE"] = os.pathsep.join(("compose.yaml", str(override)))
        subprocess.run([*npm, "ci"], cwd=clone / "frontend", env=env, check=True)
        subprocess.run([*npm, "test"], cwd=clone / "frontend", env=env, check=True)
        subprocess.run(["docker", "compose", "--profile", "app", "build", "backend", "frontend"], cwd=clone, env=env, check=True)
        subprocess.run([sys.executable, "-m", "scripts.smoke_containers"], cwd=clone, env=env, check=True)
        print("Clean local clone: frontend installation, tests, container builds and CRUD smoke passed")
    finally:
        for image in (backend_image, frontend_image):
            subprocess.run(["docker", "image", "rm", image], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        resolved = clone.resolve()
        if resolved.exists() and resolved.parent == temporary_root and resolved.name.startswith("clean-clone-"):
            shutil.rmtree(resolved)


if __name__ == "__main__":
    main()
