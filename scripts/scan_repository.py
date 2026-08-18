#!/usr/bin/env python3
"""Create a deterministic, bounded JSON inventory of a source repository."""

from __future__ import annotations

import argparse
import collections
import json
import os
from pathlib import Path
import subprocess
from typing import Iterable


EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", ".idea", ".vscode", ".gradle", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", ".tox", ".venv", "venv", "__pycache__",
    "node_modules", "bower_components", "target", "build", "dist", "coverage",
    ".next", ".nuxt", ".turbo", "vendor", "Pods",
}

MANIFEST_NAMES = {
    "pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle",
    "settings.gradle.kts", "package.json", "pnpm-workspace.yaml", "yarn.lock",
    "package-lock.json", "pnpm-lock.yaml", "pyproject.toml", "requirements.txt",
    "Pipfile", "setup.py", "go.mod", "Cargo.toml", "composer.json",
    "Dockerfile", "docker-compose.yml", "docker-compose.yaml",
}

SOURCE_EXTENSIONS = {
    ".java", ".kt", ".kts", ".groovy", ".js", ".jsx", ".ts", ".tsx",
    ".vue", ".py", ".go", ".rs", ".rb", ".php", ".cs", ".fs", ".scala",
    ".sql", ".proto", ".graphql", ".graphqls",
}

ENTRY_PATTERNS = {
    "spring_boot": ("@SpringBootApplication", "SpringApplication.run("),
    "spring_http": ("@GetMapping", "@PostMapping", "@PutMapping", "@PatchMapping", "@DeleteMapping", "@RequestMapping"),
    "python_http": ("@app.get(", "@app.post(", "@router.get(", "@router.post(", "@app.route(", "urlpatterns"),
    "javascript_http": ("app.get(", "app.post(", "router.get(", "router.post(", "@Controller("),
    "workers_jobs": ("@Scheduled", "@KafkaListener", "@RabbitListener", "@shared_task", "celery.task", "cron.schedule("),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=".", help="repository root")
    parser.add_argument("--output", help="write JSON to this file instead of stdout")
    parser.add_argument("--max-files", type=int, default=50_000, help="stop after this many files")
    parser.add_argument("--max-bytes", type=int, default=1_000_000, help="skip content scanning above this size")
    return parser.parse_args()


def iter_files(root: Path, max_files: int) -> Iterable[Path]:
    count = 0
    for current, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS and not d.startswith(".cache"))
        for name in sorted(names):
            path = Path(current) / name
            yield path
            count += 1
            if count >= max_files:
                return


def git_commit(root: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, check=True,
            capture_output=True, text=True, timeout=3,
        )
        return result.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def classify_frameworks(manifests: list[str], samples: dict[str, list[dict[str, object]]]) -> list[str]:
    joined = "\n".join(manifests).lower()
    found: list[str] = []
    if any(item in joined for item in ("pom.xml", "build.gradle")):
        found.append("JVM")
    if "package.json" in joined:
        found.append("JavaScript/TypeScript")
    if any(item in joined for item in ("pyproject.toml", "requirements", "pipfile", "setup.py")):
        found.append("Python")
    if samples.get("spring_boot"):
        found.append("Spring Boot")
    return found


def scan(root: Path, max_files: int, max_bytes: int) -> dict[str, object]:
    extension_counts: collections.Counter[str] = collections.Counter()
    top_level_counts: collections.Counter[str] = collections.Counter()
    manifests: list[str] = []
    entry_candidates: dict[str, list[dict[str, object]]] = {key: [] for key in ENTRY_PATTERNS}
    total = 0
    truncated = False

    for path in iter_files(root, max_files):
        total += 1
        rel = path.relative_to(root).as_posix()
        top_level_counts[rel.split("/", 1)[0]] += 1
        suffix = path.suffix.lower() or "[no extension]"
        extension_counts[suffix] += 1
        if path.name in MANIFEST_NAMES or path.name.startswith("requirements"):
            manifests.append(rel)
        if path.suffix.lower() not in SOURCE_EXTENSIONS:
            continue
        try:
            if path.stat().st_size > max_bytes:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for category, patterns in ENTRY_PATTERNS.items():
            if len(entry_candidates[category]) >= 100:
                continue
            for line_number, line in enumerate(text.splitlines(), 1):
                if any(pattern in line for pattern in patterns):
                    entry_candidates[category].append({
                        "path": rel,
                        "line": line_number,
                        "snippet": line.strip()[:240],
                    })
                    if len(entry_candidates[category]) >= 100:
                        break

    if total >= max_files:
        truncated = True
    manifests.sort()
    entry_candidates = {key: value for key, value in entry_candidates.items() if value}
    return {
        "root": str(root),
        "git_commit": git_commit(root),
        "file_count": total,
        "truncated": truncated,
        "framework_hints": classify_frameworks(manifests, entry_candidates),
        "manifests": manifests,
        "top_level_entries": dict(top_level_counts.most_common()),
        "extensions": dict(extension_counts.most_common()),
        "entry_candidates": entry_candidates,
        "notes": [
            "Candidates are lexical matches and require source verification.",
            "Generated, vendored, cache, build, and VCS directories are excluded.",
        ],
    }


def main() -> int:
    args = parse_args()
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"Repository root is not a directory: {root}")
    result = scan(root, args.max_files, args.max_bytes)
    payload = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        output = Path(args.output).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
