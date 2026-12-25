import json


def direct_inputs(contents):
    nodes = json.loads(contents)["nodes"]
    return {name: nodes[key] for name, key in nodes["root"]["inputs"].items() if isinstance(key, str)}


def repository(node):
    return f"{node['locked']['owner']}/{node['locked']['repo']}"


def tracked_branch(node):
    return node["original"].get("ref", "HEAD")


def same_source(old, new):
    return old["locked"]["type"] == new["locked"]["type"] == "github" and repository(old) == repository(new)
