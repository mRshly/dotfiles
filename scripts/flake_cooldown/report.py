from .policy import COOLDOWN_SECONDS, utc


def _commit(locked):
    url = f"https://github.com/{locked['owner']}/{locked['repo']}/commit/{locked['rev']}"
    return f"[`{locked['rev'][:7]}`]({url})"


def describe(update):
    return f"{update.name}: {update.before.get('rev', '?')[:7]} -> {update.after['rev'][:7]}" \
           f" (branch tip since {utc(update.tip.at)})"


def markdown(updates, now):
    cutoff = utc(now - COOLDOWN_SECONDS)
    lines = [
        f"Each input moves to the newest revision that had become its branch tip by {cutoff}.",
        "",
        "| Input | Before | After | Branch tip since | Changes |",
        "| --- | --- | --- | --- | --- |",
    ]
    for update in updates:
        before, after = update.before, update.after
        compare = f"https://github.com/{after['owner']}/{after['repo']}/compare/{before.get('rev')}...{after['rev']}"
        lines.append(f"| {update.name} | {_commit(before)} | {_commit(after)} | {utc(update.tip.at)} "
                     f"| [compare]({compare}) |")
    return "\n".join(lines) + "\n"
