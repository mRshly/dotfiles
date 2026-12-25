# Agent Tools & Integrations

Operational notes for `apm`, `herdr`, partial configs, and RunCat Neo.

## Agent Skills (`apm`)

User-scope skills for Claude Code (`~/.claude/skills`) and Codex (`~/.agents/skills`) are declared in `apm/apm.yml` (symlinked from `~/.apm/apm.yml`) and synced by `chezmoi apply`.

Add and pin a third-party skill:

```bash
cd ~ && apm install -g owner/repo/path
# Copy resolved_commit from ~/.apm/apm.lock.yaml and append #<sha> in apm/apm.yml, then:
chezmoi apply
```

Update the private `mRshly/skills` bundle on an existing machine:

```bash
apm update -g mRshly/skills
```

Caveats:
- Always pass `-g`. Without it, `apm` treats the current directory as a project and writes repo-local files.
- Do not place unmanaged skills with the same name directly in `~/.claude/skills` or `~/.agents/skills`; `apm` refuses to overwrite them.

## Reviewing Pull Requests

`.claude/skills/dotfiles-review` is a project skill, so Claude Code finds it in any checkout of this repository. Run it from the default branch, not from the branch under review:

```text
/dotfiles-review <pr-number>
```

It runs `nix run .#review -- <pr-number> <new-directory>`, which treats the reviewing agent as something the PR may manipulate:

1. A script collects the material from the public GitHub API (`nix run .#review-material` runs this step alone): the PR diff, the upstream diff and provenance of each changed input, the definition diff and release notes of each package in `nix/home/packages.nix` whose version changed, and the positions of characters that a reader cannot see.
2. An agent reads it in a disposable `sbx` sandbox. The material and the base revision of this repository are mounted read-only, the only reachable host is `api.anthropic.com`, and the agent can only read and search files.
3. A script writes `result.json`. The verdict is the more severe of the script's and the agent's, so the agent can raise it but not lower it.

Each stage is printed to standard error. In a terminal, the review also reports its status with the [Program Status Protocol](https://www.superlogical.com/rex/docs/build/program-status.md) (OSC 7501), so Rex shows it in the sidebar's Activity list even when it runs in another session. These messages are fixed text and a count of file reads, never the agent's words.

`report.md` is the agent's text. It is meant for a person: do not give it, or the material, to an agent that has credentials or can run commands. A manipulated agent can still miss a problem that the script does not check, so "低リスク" does not prove that a PR is safe.

The review needs `sbx` with a Claude login, and refuses to start while sandboxes can use the host SSH agent. This setting applies to every sandbox:

```bash
sbx settings set ssh.agentForwardingEnabled false
```

Set `GH_TOKEN` if the GitHub API rate limit is reached; it is not passed to the sandbox. The review does not post to GitHub or merge.

## `herdr` Upgrades

Do not run `herdr integration install` against `$HOME`—it does not recognize the `$HOME` form of the hook command and creates duplicate entries.

After upgrading `herdr`, regenerate the hook scripts into a scratch directory, copy them into the repo, and bump the skill commit pin in `apm/apm.yml`:

```bash
d=$(mktemp -d); mkdir "$d/claude" "$d/codex"
CLAUDE_CONFIG_DIR="$d/claude" herdr integration install claude
CODEX_HOME="$d/codex" herdr integration install codex
cp "$d/claude/hooks/herdr-agent-state.sh" dot_claude/hooks/executable_herdr-agent-state.sh
cp "$d/codex/herdr-agent-state.sh" private_dot_codex/executable_herdr-agent-state.sh
```

Then restart Codex, open `/hooks`, and trust the updated `SessionStart` hook.

## Partial Configs (`modify_` templates)

- `~/.codex/config.toml` (`private_dot_codex/modify_private_config.toml`) and `~/.gemini/antigravity-cli/settings.json` (`dot_gemini/antigravity-cli/modify_private_settings.json`) contain runtime state managed by each CLI. Add shared keys in the templates; **never run `chezmoi re-add`** on these files.
- When changing Claude Code deny/ask rules in `dot_claude/private_settings.json.tmpl`, keep `private_dot_codex/rules/claude-parity.rules` and `tests/test_codex_rules.py` in sync.

## RunCat Neo Setup

After `chezmoi apply`, complete these one-time macOS sandbox steps:

- **Codex**: Restart Codex, open `/hooks`, and trust the user-level `Stop` hook. Once a completed turn creates `~/.codex/runcat-usage.json`, add it in RunCat Neo settings as a Custom Metrics source named `Codex`.
- **Antigravity CLI**: Once the status line creates `~/.gemini/antigravity-cli/runcat-usage.json`, add it in RunCat Neo settings as a Custom Metrics source named `Antigravity`.
