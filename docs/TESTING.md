# Testing and repository checks

Run commands from the repository root unless stated otherwise. See the [project README](../README.md) for an overview.

## Clean-clone verification

With Docker Desktop running, execute the following from the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m scripts.check_clean_clone
```

The script clones the current local commit into a temporary directory, installs frontend dependencies, runs frontend tests, builds both images and checks migrations, authenticated document CRUD, the frontend proxy and the A2A card in an isolated Compose project. It removes its own temporary clone, images, containers and volumes. It uses package registries and may reuse the Docker build cache; it does not download AI models or copy local credentials. This smoke test does not verify containerized model inference or replace the browser and security tests. The local commit `c5a21bc` passed this check.
## Repository checks before commits and pushes

Before every commit, inspect the index and its blob sizes:

```powershell
git diff --cached --name-status
git ls-files --stage | ForEach-Object {
    $parts = $_ -split '\s+', 4
    if ($parts.Length -eq 4 -and $parts[0] -ne '160000') {
        $size = git cat-file -s $parts[1]
        "{0,12} bytes  {1}" -f $size, $parts[3]
    }
}
```

Before every commit and push, inspect the tree of every unpublished commit, including files deleted later. Fetch the remote state with `git fetch origin` when network access is available, then run:

```powershell
$unpublished = git rev-list origin/main..HEAD
foreach ($commit in $unpublished) {
    "COMMIT $commit"
    git ls-tree -r -l --full-tree $commit
}
```

Review paths, sizes, and suspicious contents for weights, checkpoints, caches, secrets, and large binaries. Replace `origin/main` with the correct upstream for other branches. `.gitignore` does not protect already tracked or forcibly added files and cannot enforce a size limit. Stop and correct unpublished history before pushing a prohibited file.
