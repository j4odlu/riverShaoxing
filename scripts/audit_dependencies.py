"""Read installed package metadata; write no secrets and never import the app."""

import importlib.metadata
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def inventory():
    python = []
    for distribution in importlib.metadata.distributions():
        meta = distribution.metadata
        license_name = meta.get("License-Expression") or meta.get("License") or ""
        classifiers = [
            c for c in meta.get_all("Classifier", []) if c.startswith("License ::")
        ]
        python.append(
            {
                "name": meta.get("Name"),
                "version": distribution.version,
                "license": license_name.splitlines()[0][:250]
                if license_name
                else "; ".join(classifiers) or "UNKNOWN",
                "source": meta.get("Home-page")
                or meta.get("Project-URL")
                or "metadata",
            }
        )
    direct = {}
    for file in (
        ROOT / "frontend/package.json",
        ROOT / "packages/react-email/package.json",
    ):
        obj = json.loads(file.read_text(encoding="utf-8"))
        for group in ("dependencies", "devDependencies"):
            for name in obj.get(group, {}):
                direct.setdefault(name, []).append(f"{obj['name']}:{group}")
    javascript = []
    pending = [
        ROOT / "node_modules",
        ROOT / "frontend/node_modules",
        ROOT / "packages/react-email/node_modules",
    ]
    visited = set()
    while pending:
        modules = pending.pop()
        if not modules.is_dir() or modules.resolve() in visited:
            continue
        visited.add(modules.resolve())
        directories = []
        for entry in modules.iterdir():
            if entry.name.startswith("@") and entry.is_dir():
                directories.extend(entry.iterdir())
            elif not entry.name.startswith("."):
                directories.append(entry)
        for directory in directories:
            file = directory / "package.json"
            if not file.is_file():
                continue
            obj = json.loads(file.read_text(encoding="utf-8"))
            javascript.append(
                {
                    "name": obj.get("name"),
                    "version": obj.get("version"),
                    "license": obj.get("license", "UNKNOWN"),
                    "usage": direct.get(obj.get("name"), ["transitive/build-tool"])
                    if modules == ROOT / "node_modules"
                    else ["nested-transitive/build-tool"],
                    "location": file.relative_to(ROOT).as_posix(),
                    "source": obj.get("repository", obj.get("homepage", "metadata")),
                }
            )
            pending.append(directory / "node_modules")
    return {
        "python": sorted(python, key=lambda d: d["name"].lower()),
        "javascript": sorted(javascript, key=lambda d: d["name"]),
        "scope": "Installed root/workspace/nested metadata; platform-absent lock entries excluded; not a legal opinion",
    }


if __name__ == "__main__":
    data = inventory()
    output = ROOT / ".local/m7-dependencies.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Metadata inventory: {len(data['python'])} Python, {len(data['javascript'])} JavaScript; {output}"
    )
