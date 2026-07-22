"""Publish Tachyon profile HTML into asv-tachyon ``profiles.json``.

Contract (viewer: asv-tachyon Explore "Open profile")::

    {
      "paths": {
        "<bench>@<rev>": "profiles/tachyon/<safe_name>.html",
        "<bench>": "profiles/tachyon/<safe_name>.html"
      }
    }

During ``asv run``, sample_* benchmarks with profile saving enabled write
HTML under ``.asv/profiles/tachyon/`` (or ``$ASV_BENCH_TACHYON_PROFILE_DIR``)
and append to a local registry. After ``asv publish``::

    python -m asv_bench_tachyon profiles publish --html-dir .asv/html
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

KIND = "tachyon"
SUBDIR = "profiles/tachyon"
REGISTRY_NAME = "registry.json"


def sanitize_name(name: str) -> str:
    return re.sub(r"[^\w.\-]+", "_", name)


def profile_key(bench: str, rev: str | int | None = None) -> str:
    if rev is None or rev == "":
        return bench
    return f"{bench}@{rev}"


def default_profile_dir(results_dir: str | Path | None = None) -> Path:
    env = os.environ.get("ASV_BENCH_TACHYON_PROFILE_DIR")
    if env:
        p = Path(env)
        p.mkdir(parents=True, exist_ok=True)
        return p
    if results_dir is not None:
        base = Path(results_dir).parent
    else:
        base = Path(".asv")
    out = base / "profiles" / KIND
    out.mkdir(parents=True, exist_ok=True)
    return out


def profile_path_for(bench: str, profile_dir: Path | None = None) -> Path:
    root = profile_dir if profile_dir is not None else default_profile_dir()
    return root / f"{sanitize_name(bench)}.html"


def load_registry(profile_dir: Path) -> dict[str, Any]:
    reg = profile_dir / REGISTRY_NAME
    if not reg.is_file():
        return {"kind": KIND, "entries": []}
    try:
        data = json.loads(reg.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"kind": KIND, "entries": []}
    if not isinstance(data, dict):
        return {"kind": KIND, "entries": []}
    data.setdefault("kind", KIND)
    data.setdefault("entries", [])
    return data


def save_registry(profile_dir: Path, registry: dict[str, Any]) -> None:
    profile_dir.mkdir(parents=True, exist_ok=True)
    (profile_dir / REGISTRY_NAME).write_text(
        json.dumps(registry, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def register_profile(
    bench: str,
    html_path: Path,
    *,
    rev: str | int | None = None,
    profile_dir: Path | None = None,
) -> Path:
    """Record a written HTML profile in the local registry."""
    root = profile_dir if profile_dir is not None else default_profile_dir()
    root.mkdir(parents=True, exist_ok=True)
    dest = root / f"{sanitize_name(bench)}.html"
    html_path = Path(html_path)
    if html_path.resolve() != dest.resolve():
        shutil.copy2(html_path, dest)

    registry = load_registry(root)
    entries: list[dict[str, Any]] = []
    for e in registry.get("entries") or []:
        if e.get("bench") == bench and e.get("rev") in (None, "", rev):
            continue
        if e.get("bench") == bench and rev is not None and e.get("rev") == rev:
            continue
        entries.append(e)

    bare = {"bench": bench, "file": dest.name, "kind": KIND}
    entries.append(bare)
    if rev is not None and rev != "":
        entries.append(
            {"bench": bench, "file": dest.name, "kind": KIND, "rev": rev}
        )

    registry["entries"] = entries
    save_registry(root, registry)
    return dest


def load_profiles_json(html_dir: Path) -> dict[str, str]:
    path = Path(html_dir) / "profiles.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if isinstance(data, dict) and isinstance(data.get("paths"), dict):
        return {str(k): str(v) for k, v in data["paths"].items() if v is not None}
    if isinstance(data, dict):
        return {str(k): str(v) for k, v in data.items() if isinstance(v, str)}
    return {}


def write_profiles_json(html_dir: Path, paths: dict[str, str]) -> Path:
    html_dir = Path(html_dir)
    html_dir.mkdir(parents=True, exist_ok=True)
    out = html_dir / "profiles.json"
    payload = {"paths": dict(sorted(paths.items()))}
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return out


def publish(
    html_dir: str | Path,
    *,
    from_dir: str | Path | None = None,
    rev: str | int | None = None,
    merge: bool = True,
) -> dict[str, str]:
    """Copy registered Tachyon HTML into ``html_dir/profiles/tachyon/`` and
    merge keys into ``profiles.json``.
    """
    html_dir = Path(html_dir)
    src = Path(from_dir) if from_dir is not None else default_profile_dir()
    dest_dir = html_dir / "profiles" / KIND
    dest_dir.mkdir(parents=True, exist_ok=True)

    paths = load_profiles_json(html_dir) if merge else {}
    registry = load_registry(src)
    entries = list(registry.get("entries") or [])

    html_files = {p.name: p for p in src.glob("*.html")}
    if not entries and html_files:
        for name, path in html_files.items():
            bench = name[: -len(".html")] if name.endswith(".html") else name
            entries.append({"bench": bench, "file": path.name, "kind": KIND})

    for entry in entries:
        bench = entry.get("bench")
        fname = entry.get("file")
        if not bench or not fname:
            continue
        src_file = src / str(fname)
        if not src_file.is_file():
            continue
        dest_file = dest_dir / str(fname)
        shutil.copy2(src_file, dest_file)
        rel = f"{SUBDIR}/{fname}"
        entry_rev = entry.get("rev")
        if entry_rev in (None, ""):
            entry_rev = rev
        if entry_rev not in (None, ""):
            paths[profile_key(str(bench), entry_rev)] = rel
        paths[str(bench)] = rel

    write_profiles_json(html_dir, paths)
    return paths


def cmd_publish(args: argparse.Namespace) -> int:
    paths = publish(
        args.html_dir,
        from_dir=args.from_dir,
        rev=args.rev,
        merge=not args.no_merge,
    )
    print(
        f"Published {len(paths)} profile path(s) into "
        f"{Path(args.html_dir) / 'profiles.json'}"
    )
    for k, v in sorted(paths.items()):
        print(f"  {k} -> {v}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    src = Path(args.from_dir) if args.from_dir else default_profile_dir()
    reg = load_registry(src)
    print(json.dumps(reg, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m asv_bench_tachyon",
        description=(
            "asv_bench_tachyon: sample_* metrics + profiles.json for asv-tachyon"
        ),
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    p_prof = sub.add_parser("profiles", help="Manage Tachyon profile artifacts")
    psub = p_prof.add_subparsers(dest="profiles_cmd", required=True)

    pub = psub.add_parser(
        "publish",
        help="Copy .asv/profiles/tachyon into html_dir and merge profiles.json",
    )
    pub.add_argument(
        "--html-dir",
        type=Path,
        required=True,
        help="asv publish output (contains index.json)",
    )
    pub.add_argument(
        "--from",
        dest="from_dir",
        type=Path,
        default=None,
        help="Source profile dir (default: .asv/profiles/tachyon)",
    )
    pub.add_argument(
        "--rev", default=None, help="Revision label for bare registry entries"
    )
    pub.add_argument(
        "--no-merge",
        action="store_true",
        help="Replace profiles.json instead of merging existing keys",
    )
    pub.set_defaults(func=cmd_publish)

    show = psub.add_parser("show", help="Print local profile registry")
    show.add_argument("--from", dest="from_dir", type=Path, default=None)
    show.set_defaults(func=cmd_show)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
