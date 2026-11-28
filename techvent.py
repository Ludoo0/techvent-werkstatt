#!/usr/bin/env python3
"""Techvent door checker.

Usage:
    python techvent.py check <day> [--level cookie|tree|reindeer]
    python techvent.py status
    python techvent.py readme        # rewrite the progress calendar in README.md

Checks are intentionally simple and transparent: they look for the artefacts each
door asks you to build. Read CHECKS below to see exactly what is verified.
Requires Python 3.11+ and no third-party packages.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent
LEVELS = ("cookie", "tree", "reindeer")
LEVEL_EMOJI = {"cookie": "🍪", "tree": "🎄", "reindeer": "🦌"}
README_START = "<!-- techvent:progress:start -->"
README_END = "<!-- techvent:progress:end -->"

TITLES = {
    1: "Terminal & Shell", 2: "Git & GitHub", 3: "How the Internet works", 4: "HTTP & REST APIs",
    5: "Your first API", 6: "Hashes & crypto", 7: "Databases & SQL", 8: "Testing & TDD",
    9: "Docker", 10: "CI/CD", 11: "Linux admin", 12: "Cloud & IaC",
    13: "Subnets & firewalls", 14: "Microcontrollers", 15: "Sensors & MQTT", 16: "Observability",
    17: "Auth & OWASP", 18: "Kubernetes", 19: "LLMs & prompting", 20: "Embeddings & RAG",
    21: "Agents & MCP", 22: "Algorithms & graphs", 23: "Incident response", 24: "Portfolio",
}


# --------------------------------------------------------------------------- results


@dataclass
class Result:
    label: str
    status: str  # "pass" | "fail" | "skip"
    detail: str = ""


Check = Callable[[], Result]


@dataclass
class Door:
    checks: dict[str, list[Check]] = field(default_factory=dict)  # level -> additional checks
    draft: bool = True  # checks may still change while the lesson is being written

    def for_level(self, level: str) -> list[Check]:
        out: list[Check] = []
        for lvl in LEVELS[: LEVELS.index(level) + 1]:
            out.extend(self.checks.get(lvl, []))
        return out


# --------------------------------------------------------------------------- check helpers


def _files(pattern: str) -> list[Path]:
    return sorted(p for p in ROOT.glob(pattern) if p.is_file() and p.name != ".gitkeep")


def exists(pattern: str, label: str | None = None, exclude_readme: bool = True) -> Check:
    def run() -> Result:
        files = [f for f in _files(pattern) if not (exclude_readme and f.name.lower() == "readme.md")]
        ok = bool(files)
        return Result(label or f"{pattern} exists", "pass" if ok else "fail", "" if ok else "not found")

    return run


def contains(pattern: str, regex: str, label: str) -> Check:
    def run() -> Result:
        rx = re.compile(regex, re.IGNORECASE | re.MULTILINE)
        files = [f for f in _files(pattern) if f.name.lower() != "readme.md"]
        if not files:
            return Result(label, "fail", f"no file matches {pattern}")
        for f in files:
            if rx.search(f.read_text(encoding="utf-8", errors="replace")):
                return Result(label, "pass")
        return Result(label, "fail", f"pattern /{regex}/ not found in {pattern}")

    return run


def min_commits(n: int) -> Check:
    def run() -> Result:
        label = f"git history has at least {n} commits"
        if not shutil.which("git"):
            return Result(label, "skip", "git not installed")
        proc = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=ROOT, capture_output=True, text=True)
        if proc.returncode != 0:
            return Result(label, "fail", "not a git repository yet")
        count = int(proc.stdout.strip() or 0)
        return Result(label, "pass" if count >= n else "fail", f"{count} commits")

    return run


CONVENTIONAL = re.compile(r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([\w./-]+\))?!?: .+")


def conventional_commits(n: int) -> Check:
    def run() -> Result:
        label = f"at least {n} Conventional Commits"
        if not shutil.which("git"):
            return Result(label, "skip", "git not installed")
        proc = subprocess.run(["git", "log", "--format=%s"], cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            return Result(label, "fail", "not a git repository yet")
        count = sum(bool(CONVENTIONAL.match(line)) for line in proc.stdout.splitlines())
        return Result(label, "pass" if count >= n else "fail", f"{count} found")

    return run


def command(args: list[str], label: str, expect: str | None = None, needs: str | None = None,
            when: str | None = None) -> Check:
    """Run a command. Skipped if the required tool is missing or the `when` file does not exist."""

    def run() -> Result:
        if when and not (ROOT / when).exists():
            return Result(label, "skip", f"{when} not present")
        tool = needs or args[0]
        if tool.startswith("module:"):
            # A Python package that must be importable by the interpreter running this checker
            module = tool.removeprefix("module:")
            if importlib.util.find_spec(module) is None:
                return Result(label, "skip", f"Python package {module} not installed (activate your venv?)")
        elif not shutil.which(tool):
            return Result(label, "skip", f"{tool} not installed")
        try:
            proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=60,
                                  encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return Result(label, "fail", "timed out after 60s")
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout).strip().splitlines()
            return Result(label, "fail", f"exit code {proc.returncode}: {msg[-1] if msg else ''}")
        if expect and not re.search(expect, proc.stdout, re.IGNORECASE):
            return Result(label, "fail", f"output does not match /{expect}/")
        return Result(label, "pass")

    return run


def any_of(label: str, *checks: Check) -> Check:
    def run() -> Result:
        results = [c() for c in checks]
        if any(r.status == "pass" for r in results):
            return Result(label, "pass")
        if all(r.status == "skip" for r in results):
            return Result(label, "skip", "; ".join(r.detail for r in results))
        return Result(label, "fail", "; ".join(r.detail for r in results if r.detail))

    return run


def contains_secret(path: str, sha256_hex: str, label: str) -> Check:
    """Pass if any word in the file hashes (SHA-256, upper-cased) to the given value.

    Lets us verify puzzle answers without publishing them in this file.
    """

    def run() -> Result:
        f = ROOT / path
        if not f.exists():
            return Result(label, "fail", f"{path} not found")
        words = re.findall(r"[A-Za-zÄÖÜäöüß]+", f.read_text(encoding="utf-8", errors="replace"))
        ok = any(hashlib.sha256(w.upper().encode()).hexdigest() == sha256_hex for w in words)
        return Result(label, "pass" if ok else "fail", "" if ok else "codeword not found")

    return run


def note(day: int) -> Check:
    return exists(f"notes/day-{day:02d}.md", f"notes/day-{day:02d}.md exists")


# --------------------------------------------------------------------------- the 24 doors

TOP_WISH = r"LEGO Technic set"

CHECKS: dict[int, Door] = {
    1: Door(draft=False, checks={
        "cookie": [
            note(1),
            contains("notes/day-01.md", TOP_WISH, "report lists the top wish"),
        ],
        "tree": [
            exists("scripts/wishlist-report.*", "scripts/wishlist-report.sh or .ps1 exists"),
            any_of(
                "report script runs and finds the top wish",
                command(["bash", "scripts/wishlist-report.sh", "data/wishlist.csv"], "bash script",
                        expect=TOP_WISH, when="scripts/wishlist-report.sh"),
                command(["pwsh", "-NoProfile", "-File", "scripts/wishlist-report.ps1", "data/wishlist.csv"],
                        "pwsh script", expect=TOP_WISH, when="scripts/wishlist-report.ps1"),
                command(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                         "scripts/wishlist-report.ps1", "data/wishlist.csv"],
                        "powershell script", expect=TOP_WISH, when="scripts/wishlist-report.ps1"),
            ),
        ],
        "reindeer": [
            command(["bash", "scripts/wishlist-report.sh", "--help"], "--help works",
                    when="scripts/wishlist-report.sh"),
            command(["bash", "scripts/wishlist-report.sh", "--top", "3", "data/wishlist-messy.csv"],
                    "handles the messy CSV", expect=TOP_WISH, when="scripts/wishlist-report.sh"),
            command(["shellcheck", "scripts/wishlist-report.sh"], "shellcheck is clean",
                    when="scripts/wishlist-report.sh"),
        ],
    }),
    2: Door(draft=False, checks={
        "cookie": [note(2), min_commits(3)],
        "tree": [conventional_commits(3)],
        "reindeer": [exists(".githooks/*", "versioned Git hook in .githooks/", exclude_readme=True)],
    }),
    3: Door(draft=False, checks={
        "cookie": [
            note(3),
            contains("notes/day-03.md", r"\b(dig|nslookup|Resolve-DnsName)\b", "notes contain a DNS lookup"),
            contains("notes/day-03.md", r"\b(traceroute|tracert|tracepath|mtr)\b", "notes contain a route trace"),
        ],
        "tree": [
            contains("notes/day-03.md", r"\bMX\b", "notes cover DNS record types (MX)"),
            contains("notes/day-03.md", r"\bTTL\b", "notes explain the TTL"),
        ],
        "reindeer": [contains("notes/day-03.md", r"SYN[\s\S]*ACK", "notes explain the TCP handshake (SYN/ACK)")],
    }),
    4: Door(draft=False, checks={
        "cookie": [note(4), contains("notes/day-04.md", r"HTTP/[\d.]+ \d{3}", "notes contain a real HTTP status line")],
        "tree": [contains("scripts/sleigh_weather.py", r"open-meteo", "scripts/sleigh_weather.py queries Open-Meteo")],
        "reindeer": [
            exists("scripts/test_sleigh_weather.py", "tests for the weather client exist"),
            command([sys.executable, "-m", "unittest", "discover", "-s", "scripts", "-p", "test_*.py"],
                    "weather client tests pass",
                    when="scripts/test_sleigh_weather.py"),
        ],
    }),
    5: Door(draft=False, checks={
        "cookie": [
            contains("wishlist-api/app/main.py", r"FastAPI\(", "wishlist-api uses FastAPI"),
            contains("wishlist-api/app/main.py", r'@app\.get\("/health"\)', "GET /health exists"),
            contains("wishlist-api/app/main.py", r'@app\.get\("/wishes"\)', "GET /wishes exists"),
            contains("wishlist-api/app/main.py", r'@app\.get\("/stats"\)', "GET /stats exists"),
            exists("wishlist-api/requirements.txt", "requirements.txt exists"),
        ],
        "tree": [
            contains("wishlist-api/app/main.py", r'@app\.get\("/wishes/\{\w+\}"\)', "GET /wishes/{id} exists"),
            contains("wishlist-api/app/main.py", r'@app\.post\("/wishes"', "POST /wishes exists"),
            contains("wishlist-api/app/main.py", r'@app\.delete\("/wishes/\{\w+\}"', "DELETE /wishes/{id} exists"),
        ],
        "reindeer": [
            contains("wishlist-api/app/*.py", r"Query\(", "limit/offset validated with Query(...)"),
            exists("wishlist-api/openapi.json", "exported OpenAPI schema exists"),
        ],
    }),
    6: Door(draft=False, checks={
        "cookie": [
            note(6),
            contains_secret("notes/day-06.md", "cf39be0f7232ff23ac6aefdce9414b360e4521aefc00d551bc756a25f01cd720",
                            "codeword from the tampered wish list"),
        ],
        "tree": [
            contains_secret("notes/day-06.md", "ee31c8068c1abd3fa83c3fba3d3098d5899bb7a4693d6bd07e8db402cdcf473b",
                            "codeword from the vault"),
            exists("scripts/crack_hash.py", "scripts/crack_hash.py exists"),
        ],
        "reindeer": [
            contains_secret("notes/day-06.md", "5f8a9c4592842ca6e16d56f075c1f2b762deef8754ff8dc4891ff34f6b2d9f8d",
                            "codeword from the genuine letters"),
            contains("scripts/hash_password.py", r"scrypt|argon2|bcrypt", "password hashing uses a slow KDF"),
        ],
    }),
    7: Door(draft=False, checks={
        "cookie": [
            contains("wishlist-api/app/db.py", r"CREATE TABLE", "db.py defines the schema"),
            contains("wishlist-api/app/db.py", r"\bJOIN\b", "db.py joins children and wishes"),
            exists("wishlist-api/app/seed.py", "seed script exists"),
        ],
        "tree": [contains("notes/day-07.md", r"GROUP BY", "notes contain own GROUP BY queries")],
        "reindeer": [
            any_of("an index is created",
                   contains("wishlist-api/**/*.py", r"CREATE INDEX", "index in Python"),
                   contains("wishlist-api/**/*.sql", r"CREATE INDEX", "index in SQL migration")),
            contains("wishlist-api/**/*.py", r"user_version", "schema version tracked via PRAGMA user_version"),
        ],
    }),
    8: Door(draft=False, checks={
        "cookie": [exists("wishlist-api/tests/test_*.py", "tests exist")],
        "tree": [
            contains("wishlist-api/tests/*.py", r"pytest\.mark\.parametrize", "a parametrised test exists"),
            command([sys.executable, "-m", "pytest", "-q", "-o", "pythonpath=wishlist-api", "wishlist-api"],
                    "tests pass", needs="module:pytest", when="wishlist-api/tests"),
        ],
        "reindeer": [
            contains("wishlist-api/tests/*.py", r"\.patch\(", "tests for PATCH /wishes/{id}/status exist"),
            command([sys.executable, "-m", "pytest", "-q", "-o", "pythonpath=wishlist-api",
                     "--cov=app", "--cov-fail-under=90", "wishlist-api"],
                    "coverage is at least 90 %", needs="module:pytest_cov", when="wishlist-api/tests"),
        ],
    }),
    9: Door(draft=False, checks={
        "cookie": [contains("wishlist-api/Dockerfile", r"^FROM\s+python", "Dockerfile builds on a Python image")],
        "tree": [
            exists("wishlist-api/.dockerignore", "wishlist-api/.dockerignore exists"),
            contains("compose.y*ml", r"^\s+api:", "compose file defines the api service"),
        ],
        "reindeer": [
            contains("wishlist-api/Dockerfile", r"^FROM .+ AS \w+", "multi-stage build"),
            contains("wishlist-api/Dockerfile", r"^USER\s+\S+", "runs as non-root USER"),
            contains("wishlist-api/Dockerfile", r"^HEALTHCHECK", "image has a HEALTHCHECK"),
        ],
    }),
    10: Door(draft=False, checks={
        "cookie": [contains(".github/workflows/ci.y*ml", r"pytest", "CI workflow runs pytest")],
        "tree": [
            contains(".github/workflows/ci.y*ml", r"needs:\s*\[?\s*test", "docker job needs the test job"),
            contains(".github/workflows/ci.y*ml", r"pull_request", "CI runs on pull requests"),
        ],
        "reindeer": [
            contains(".github/workflows/ci.y*ml", r"matrix:", "test matrix"),
            contains(".github/workflows/ci.y*ml", r"ghcr\.io", "image is pushed to GHCR"),
        ],
    }),
    11: Door(draft=False, checks={
        "cookie": [note(11), contains("notes/day-11.md", r"\b(chmod|chown)\b", "notes explain file permissions")],
        "tree": [
            contains("infra/server/wishlist-api.service", r"^User=wishlist", "service runs as user wishlist"),
            contains("infra/server/wishlist-api.service", r"^ExecStart=", "service has an ExecStart"),
        ],
        "reindeer": [
            contains("infra/server/wishlist-api.service", r"^ProtectSystem=", "service uses systemd sandboxing"),
            contains("infra/server/sshd-hardening.conf", r"^\s*PasswordAuthentication\s+no", "SSH password login disabled"),
        ],
    }),
    12: Door(draft=False, checks={
        "cookie": [
            contains("infra/tofu/*.tf", r"kreuzwerker/docker", "OpenTofu config uses the Docker provider"),
            contains("infra/tofu/*.tf", r'resource\s+"docker_container"', "API container is defined as code"),
            contains(".gitignore", r"tfstate", "state files are git-ignored"),
        ],
        "tree": [
            contains("infra/tofu/*.tf", r"validation\s*\{", "variables are validated"),
            contains("notes/day-12.md", r"\bstate\b", "notes explain the state"),
            command(["tofu", "fmt", "-check", "-recursive", "infra/tofu"], "tofu fmt is clean", when="infra/tofu"),
        ],
        "reindeer": [
            exists("infra/tofu/modules/*/*.tf", "reusable module in infra/tofu/modules/"),
            contains(".github/workflows/*.y*ml", r"tofu\s+validate", "CI runs tofu validate"),
        ],
    }),
    13: Door(draft=False, checks={
        "cookie": [
            note(13),
            contains("notes/day-13.md", r"\b10\.24\.\d{1,3}\.\d{1,3}/\d{1,2}\b", "notes contain a subnet plan in CIDR"),
            contains("compose.y*ml", r"internal:\s*true", "compose defines an internal network"),
        ],
        "tree": [
            any_of("notes contain a communication matrix or Mermaid diagram",
                   contains("notes/day-13.md", r"```mermaid", "mermaid diagram"),
                   contains("notes/day-13.md", r"\|.*port.*\|", "matrix table")),
        ],
        "reindeer": [contains("infra/firewall/*", r"policy\s+drop", "nftables ruleset with default deny")],
    }),
    14: Door(draft=False, checks={
        "cookie": [
            any_of("light chain firmware exists",
                   exists("firmware/lights/main.py"), exists("firmware/lights/lights.py")),
            contains("firmware/lights/*.py", r"PWM|PWMLED|duty", "firmware dims LEDs with PWM"),
            contains("firmware/lights/*.py", r"ticks_diff|bounce_time|debounce", "button input is debounced"),
            note(14),
        ],
        "reindeer": [contains("firmware/lights/*.py", r"asyncio", "animation runs non-blocking with asyncio")],
    }),
    15: Door(draft=False, checks={
        "cookie": [
            contains("firmware/thermometer/*.py", r"northpole/workshop/", "thermometer publishes to the workshop topic"),
            exists("infra/mosquitto/mosquitto.conf", "Mosquitto config exists"),
            contains("compose.y*ml", r"eclipse-mosquitto", "compose runs the MQTT broker"),
            contains("notes/day-15.md", r'"celsius"', "notes contain a received message"),
        ],
        "tree": [contains("firmware/thermometer/monitor.py", r"subscribe", "monitor subscribes to temperatures")],
        "reindeer": [contains("firmware/thermometer/*.py", r"will_set|set_last_will", "thermometer sets a Last Will")],
    }),
    # Doors 16–24: preliminary checks, refined when the lesson is published.
    16: Door({"cookie": [exists("observability/**/prometheus*.y*ml", "Prometheus config exists")]}),
    17: Door({"cookie": [note(17)], "tree": [contains("wishlist-api/**/*.py", r"auth|token|api[_-]?key", "API has authentication")]}),
    18: Door({"cookie": [exists("infra/k8s/*.y*ml", "Kubernetes manifests exist")]}),
    19: Door({"cookie": [exists("ai/classifier/*.py", "classifier exists")]}),
    20: Door({"cookie": [exists("ai/rag/*.py", "RAG pipeline exists")]}),
    21: Door({"cookie": [exists("ai/agent/*.py", "agent exists")]}),
    22: Door({"cookie": [exists("algorithms/*.py", "route planner exists")]}),
    23: Door({"cookie": [exists("postmortems/*.md", "a postmortem exists")]}),
    24: Door({"cookie": [contains("docs/architecture.md", r"```mermaid", "architecture diagram (Mermaid) exists")]}),
}


# --------------------------------------------------------------------------- config


def load_config() -> dict:
    path = ROOT / "techvent.toml"
    if not path.exists():
        return {}
    with path.open("rb") as f:
        return tomllib.load(f)


def level_for(day: int, cfg: dict) -> str:
    level = cfg.get("levels", {}).get(str(day)) or cfg.get("profile", {}).get("default_level", "cookie")
    if level not in LEVELS:
        sys.exit(f"techvent.toml: unknown level {level!r} (use one of {', '.join(LEVELS)})")
    return level


def evaluate(day: int, level: str) -> list[Result]:
    return [check() for check in CHECKS[day].for_level(level)]


def passed(results: list[Result]) -> bool:
    return bool(results) and all(r.status != "fail" for r in results) and any(r.status == "pass" for r in results)


# --------------------------------------------------------------------------- commands

ICON = {"pass": "✅", "fail": "❌", "skip": "⏭️ "}


def cmd_check(day: int, level: str | None) -> int:
    if day not in CHECKS:
        print(f"There is no door {day}. Pick a day between 1 and 24.")
        return 2
    cfg = load_config()
    level = level or level_for(day, cfg)
    print(f"\n🎄 Door {day}: {TITLES[day]}  ·  level {LEVEL_EMOJI[level]} {level}\n")
    results = evaluate(day, level)
    for r in results:
        detail = f"  ({r.detail})" if r.detail else ""
        print(f"  {ICON[r.status]} {r.label}{detail}")
    if CHECKS[day].draft:
        print("\n  ℹ️  This door's checks are preliminary and may change when the lesson is published.")
    if passed(results):
        print(f"\n✨ Door {day} done! Mark it as done on the website and commit your work.\n")
        return 0
    print("\n🔧 Not quite there yet – keep going, Wichtel!\n")
    return 1


def statuses() -> dict[int, tuple[bool, str]]:
    cfg = load_config()
    out = {}
    for day in CHECKS:
        level = level_for(day, cfg)
        out[day] = (passed(evaluate(day, level)), level)
    return out


def cmd_status() -> int:
    st = statuses()
    done = sum(ok for ok, _ in st.values())
    print(f"\n🛷 Techvent progress: {done}/24 doors\n")
    for day, (ok, level) in st.items():
        print(f"  {day:>2}. {'✅' if ok else '⬜'} {TITLES[day]:<24} {LEVEL_EMOJI[level]}")
    print()
    return 0


def render_calendar() -> str:
    st = statuses()
    done = sum(ok for ok, _ in st.values())
    rows = []
    for week in range(4):
        cells = []
        for day in range(week * 6 + 1, week * 6 + 7):
            ok, level = st[day]
            mark = f"✅ {LEVEL_EMOJI[level]}" if ok else "⬜"
            cells.append(f"**{day}** {mark}<br><sub>{TITLES[day]}</sub>")
        rows.append("| " + " | ".join(cells) + " |")
    bar = "🟩" * round(done / 24 * 12) + "⬜" * (12 - round(done / 24 * 12))
    return "\n".join([
        README_START,
        f"**{done}/24 doors done** {bar}",
        "",
        "| | | | | | |",
        "|:-:|:-:|:-:|:-:|:-:|:-:|",
        *rows,
        "",
        "<sub>Updated automatically by the door-check workflow · run <code>python techvent.py status</code> locally</sub>",
        README_END,
    ])


def cmd_readme() -> int:
    path = ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    if README_START not in text or README_END not in text:
        print("README.md has no progress markers – nothing to update.")
        return 1
    pattern = re.compile(re.escape(README_START) + r".*?" + re.escape(README_END), re.DOTALL)
    new = pattern.sub(lambda _: render_calendar(), text)
    if new != text:
        path.write_text(new, encoding="utf-8", newline="\n")
        print("README.md progress updated.")
    else:
        print("README.md already up to date.")
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="techvent", description="Techvent door checker")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_check = sub.add_parser("check", help="check a door")
    p_check.add_argument("day", type=int)
    p_check.add_argument("--level", choices=LEVELS)
    sub.add_parser("status", help="show progress for all doors")
    sub.add_parser("readme", help="update the progress calendar in README.md")
    args = parser.parse_args()
    if args.cmd == "check":
        return cmd_check(args.day, args.level)
    if args.cmd == "status":
        return cmd_status()
    return cmd_readme()


if __name__ == "__main__":
    raise SystemExit(main())
