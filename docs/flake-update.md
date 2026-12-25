# `flake.lock` Update Mechanism

`flake.lock` inputs are updated through a 7-day cooldown policy so newly pushed commits are not adopted immediately.

## Why Branch-Tip History (Not Commit Dates)

Commit timestamps are controlled by whoever creates the commit and can be backdated. Instead of trusting commit dates, the updater queries the GitHub Repository Activity API (`/repos/{owner}/{repo}/activity`) for branch-tip events (`push`, `force_push`, `branch_creation`, `branch_deletion`, `pr_merge`, `merge_queue_merge`) and uses GitHub's server-side event timestamp to determine when a revision actually became the tip of the target branch.

## Components

- `scripts/flake_cooldown/`: Python implementation exposed as Nix flake apps in `flake.nix`:
  - `nix run .#update` — computes eligible revisions and atomically updates `flake.lock`.
  - `nix run .#check-update -- <base-sha> <head-sha>` — validates `flake.lock` changes between two commits.
- [`.github/workflows/flake-update.yml`](../.github/workflows/flake-update.yml): runs on Mondays at 04:23 UTC (13:23 JST) or via `workflow_dispatch`. Runs `nix run --no-update-lock-file .#update`, force-pushes changes to `automation/flake-update`, and opens or updates a PR for manual merge.
- [`.github/workflows/flake-lock-cooldown.yml`](../.github/workflows/flake-lock-cooldown.yml): runs on PRs that touch `flake.lock` and executes `nix run --no-update-lock-file .#check-update -- <base> <head>`.

## Dependabot (Trial)

[`.github/dependabot.yml`](../.github/dependabot.yml) also proposes weekly `flake.lock` updates with a 7-day cooldown. It runs alongside `flake-update.yml` until its PRs have passed `flake-lock-cooldown` once or twice; after that the custom updater and check can be removed. Until then, merge one of the two PRs and close the other.

Every GitHub input must name its branch in `flake.nix`. Dependabot reads branch-tip times from the Repository Activity API only when the input has a `ref`; without one it falls back to commit dates.

## How `nix run .#update` Works

1. Acquires an exclusive lock on `.git/dotfiles-flake-update.lock`.
2. Inspects each direct GitHub input in `flake.lock` and fetches its branch-tip activity history from GitHub.
3. Picks the newest revision that became the branch tip at least 7 days ago (`now - 7 days`):
   - If the currently locked revision became the branch tip within the last 7 days, the input is left unchanged so it never rolls back to an older tip.
   - If the currently locked revision never appeared as a branch tip (e.g. a manually pinned commit), it is replaced by the newest eligible tip.
   - Fails safely if the branch was deleted or if activity history does not reach back 7 days.
4. Prefetches each chosen revision with `nix flake prefetch --json` to obtain verified `narHash` and `lastModified` metadata.
5. Writes a candidate lockfile in a temporary sibling directory and verifies it with `nix flake metadata --no-update-lock-file --reference-lock-file <candidate>`.
6. Atomically replaces `flake.lock` only if the original file did not change during the run.

## How `nix run .#check-update` Works

Compares `base:flake.lock` and `head:flake.lock` and blocks the PR if any of the following fail:

- The root input map or set of lock nodes changed (added/removed inputs or source changes require manual review).
- Any indirect input changed (only direct GitHub inputs are allowed to move).
- A changed node's `locked` fields (`owner`, `repo`, `rev`, `narHash`, `lastModified`, `type`) do not match `original` or are invalid.
- The new revision did not become the branch tip by the 7-day cutoff (bounded by `lastModified - 24h` clock-skew tolerance).

## Manual Commands

Update `flake.lock` locally (`GH_TOKEN` raises the GitHub API rate limit):

```bash
GH_TOKEN=$(gh auth token) nix run .#update
```

Validate `flake.lock` between two commits:

```bash
GH_TOKEN=$(gh auth token) nix run .#check-update -- <base-sha> <head-sha>
```

Before merging an update PR, check out its branch on an Apple Silicon Mac, run `nix flake check` and `darwin-rebuild build --flake ".#$(scutil --get LocalHostName)"`, and review both the `flake.lock` diff and closure diff.

## GitHub App Setup (for the Update Workflow)

PRs opened with `GITHUB_TOKEN` do not trigger required checks, so `flake-update.yml` uses a private GitHub App:

1. Register a private GitHub App with webhooks disabled and repository permissions **Contents: Read and write**, **Pull requests: Read and write**, and **Metadata: Read-only**.
2. Install it only on `mRshly/dotfiles` and generate a private key.
3. In **Settings → Secrets and variables → Actions**, set variable `FLAKE_UPDATE_APP_CLIENT_ID` and secret `FLAKE_UPDATE_APP_PRIVATE_KEY` (full PEM).
4. Trigger manually via **Actions → Flake update → Run workflow** on the default branch.
