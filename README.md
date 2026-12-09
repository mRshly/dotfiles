# Dotfiles

macOS dotfiles managed with [chezmoi](https://www.chezmoi.io/), Nix flakes (`nix-darwin` + Home Manager), Homebrew, and [apm](https://github.com/microsoft/apm).

## Hosts

- `ShadowComet` — M1 MacBook Air (`shadowcomet`)
- `ShadowMercury` — M4 Mac mini (`shadowmercury`)

## Initial Setup

1. Configure repository-local git hooks (idempotent):

   ```bash
   ./scripts/init.sh
   ```

2. Bootstrap `nix-darwin` using the revision pinned in `flake.lock` (replace `ShadowMercury` with the target host):

   ```bash
   nix flake check
   nix build .#darwinConfigurations.ShadowMercury.system
   sudo nix run "github:nix-darwin/nix-darwin/$(jq -r '.nodes["nix-darwin"].locked.rev' flake.lock)#darwin-rebuild" -- switch --flake .#ShadowMercury
   ```

3. Apply dotfiles and user-scope agent skills:

   ```bash
   chezmoi apply
   ```

## Daily Usage

Build, review the closure diff, and activate system/Home Manager changes:

```bash
nix flake check
darwin-rebuild build --flake ".#$(scutil --get LocalHostName)"
nix store diff-closures /run/current-system ./result
sudo darwin-rebuild switch --flake ".#$(scutil --get LocalHostName)"
```

Apply dotfiles and `apm` skill changes:

```bash
chezmoi apply
```

Update `flake.lock` to revisions that have passed the 7-day cooldown (optional; also automated weekly in CI):

```bash
GH_TOKEN=$(gh auth token) nix run .#update
```

## Checks & Tests

```bash
nix flake check
uv run --no-project python -m unittest discover -s tests
```

## Documentation

- [docs/flake-update.md](docs/flake-update.md) — How `flake.lock` 7-day cooldown updates and CI checks work
- [docs/nix.md](docs/nix.md) — Pinned overlays, Homebrew, manual Fish plugins, per-project environments
- [docs/agents.md](docs/agents.md) — `apm` skills, `herdr` upgrades, partial `modify_` configs, RunCat Neo setup
- [docs/security.md](docs/security.md) — Supply-chain maintenance routines and package-manager quarantine policy
