"""Block 3.4 — build, validate and freeze baseline_manifest.yaml (Gate 4)."""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from datetime import datetime, timedelta, timezone
from decimal import ROUND_CEILING, ROUND_HALF_EVEN, Decimal
from pathlib import Path

import yaml

from .common import BENCH_DIR, CONFIG, HARNESS_DIR, ROOT, SLICES, load_yaml
from .preflight import check_lockfile, sha256_file, tree_sha256, verify_harness_pin

SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ICT = timezone(timedelta(hours=7))


def harness_commit_sha(path: Path = HARNESS_DIR) -> dict:
    """Commit SHA of the team harness.
    * inside a git work tree whose top level is this lab folder: ``git rev-parse HEAD`` + ``dirty`` =
      (``git status --porcelain -- <path>`` non-empty), source "git";
    * otherwise (e.g. a zip hand-out, or the lab unpacked inside some unrelated outer repository whose HEAD says
      nothing about this harness): sha1 of the tree_sha256 string of the harness folder, source "content-sha1",
      dirty False.
    Return {"sha": 40-hex, "source": ..., "dirty": bool}."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        if Path(top).resolve() != ROOT.resolve():
            raise subprocess.CalledProcessError(1, "git")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=path, capture_output=True,
                               text=True, check=True).stdout.strip() != ""
        if SHA1_RE.match(sha):
            return {"sha": sha, "source": "git", "dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        pass
    return {"sha": hashlib.sha1(tree_sha256(path).encode()).hexdigest(), "source": "content-sha1", "dirty": False}


def compute_budget_cap(full_run_cost_usd: float, sprint_plan: dict) -> float:
    """Hard budget cap for N21-N23 = full_run_cost x (sum of sprint full_runs + regression_runs) x (1 + safety_margin),
    rounded UP to the next cent (beware float noise: round to 6 decimals before the ceiling)."""
    # TODO(Block 3.13 – budget cap N21-N23): round up to the cent without float noise
    runs = sum(int(s.get("full_runs", 0)) for s in sprint_plan["sprints"].values()) \
        + int(sprint_plan.get("regression_runs", 0))
    raw = Decimal(str(full_run_cost_usd)) * runs * (1 + Decimal(str(sprint_plan.get("safety_margin", 0))))
    raw = raw.quantize(Decimal("0.000001"), rounding=ROUND_HALF_EVEN)  # kill float noise first
    return float(raw.quantize(Decimal("0.01"), rounding=ROUND_CEILING))


def build_manifest(team_name: str, baseline: dict, exclusions: list[dict], k: int, n_trials: int,
                   harness: str = "team", simulator: str = "ref", model: str = "team",
                   frozen_at: str | None = None) -> dict:
    """Assemble the manifest following the template in the lab guide (same keys, same order).

    * benchmark.repo_commit_sha  <- PIN.json commit_sha (only if the tree hash still matches PIN.json, else raise)
    * benchmark.task_ids_sha256  <- sha256 of the ORIGINAL slices/retail_dev_task_ids.json (must match SHA256SUMS)
    * benchmark.total_tasks      <- number of ids in that file; also add evaluated_tasks (after exclusions)
    * harness.git_commit_sha     <- harness_commit_sha() (the team's own commit) + sha_source + dirty
    * harness.release_sha / release_tree_match <- agent_harness/PIN.json and verify_harness_pin(HARNESS_DIR)
    * harness.system_prompt_sha256 <- sha256 of the prompt file of the harness used for the baseline
    * models.*                   <- SNAPSHOT ids (never aliases) + params from config/models.yaml
    * protocol.hard_budget_cap_usd_n21_n23 <- compute_budget_cap(baseline full_run_cost_usd, sprint_plan)
    * baseline_metrics           <- rounded: rates 4 d.p., USD 4 d.p., seconds 2 d.p.
    * environment                <- python version, requirements.lock sha256 and the INSTALLED versions
                                    (check_lockfile); refuse to build if the lockfile check fails
    """
    registry = load_yaml(CONFIG / "models.yaml")
    guard = load_yaml(CONFIG / "eval_config.yaml")["guardrails"]
    pin = json.loads((BENCH_DIR / "PIN.json").read_text())
    rel = baseline["reliability"]
    econ = baseline["economics"]
    # TODO(Block 3.14 – build manifest): fill every field; refuse an unpinned benchmark or a wrong lockfile
    tree = tree_sha256(BENCH_DIR)
    if tree != pin["tree_sha256"]:
        raise ValueError(f"benchmark tree {tree[:12]}... does not match PIN.json {pin['tree_sha256'][:12]}...: "
                         "refusing to freeze an unpinned benchmark")
    lock_path = ROOT / "requirements.lock"
    lock = check_lockfile(lock_path)
    if not lock["ok"]:
        raise ValueError("installed packages do not match requirements.lock: " + "; ".join(lock["mismatches"]))

    task_file = SLICES / "retail_dev_task_ids.json"
    task_sha = sha256_file(task_file)
    published = {}
    for line in (SLICES / "SHA256SUMS").read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            digest, rel_path = line.split(maxsplit=1)
            published[rel_path.lstrip("*")] = digest.lower()
    if published.get(task_file.name) != task_sha:
        raise ValueError(f"{task_file.name} sha256 does not match SHA256SUMS: slice was modified")
    data = json.loads(task_file.read_text())
    task_ids = data["task_ids"] if isinstance(data, dict) else data
    excluded = {e["id"] for e in exclusions}

    commit = harness_commit_sha()
    hpin = json.loads((HARNESS_DIR / "PIN.json").read_text())
    hcheck = verify_harness_pin(HARNESS_DIR)
    prompt_rel = registry["harnesses"][harness]["system_prompt"]
    target, sim = registry["targets"][model], registry["simulators"][simulator]
    version_file = BENCH_DIR / "VERSION"

    def r4(x):
        return round(float(x), 4)

    return {
        "team_name": team_name,
        "frozen_at": frozen_at or datetime.now(ICT).replace(microsecond=0).isoformat(),
        "benchmark": {
            "name": "tau2-bench-retail",
            "version": version_file.read_text().strip() if version_file.exists() else None,
            "repo_commit_sha": pin["commit_sha"],
            "tree_sha256": tree,
            "task_ids_file": "slices/retail_dev_task_ids.json",
            "task_ids_sha256": task_sha,
            "total_tasks": len(task_ids),
            "evaluated_tasks": len([t for t in task_ids if t not in excluded]),
            "audit_exclusions": [{"id": e["id"], "reason": e["reason"]} for e in exclusions],
        },
        "harness": {
            "name": harness,
            "git_commit_sha": commit["sha"],
            "sha_source": commit["source"],
            "dirty": commit["dirty"],
            "release_sha": hpin["release_sha"],
            "release_tree_match": hcheck["ok"],
            "system_prompt_path": prompt_rel,
            "system_prompt_sha256": sha256_file(ROOT / prompt_rel),
        },
        "models": {
            "target_model": target["snapshot"],
            "target_params": dict(target.get("params") or {}),
            "user_simulator": sim["snapshot"],
            "user_simulator_params": dict(sim.get("params") or {}),
        },
        "protocol": {
            "k": int(k),
            "n_trials": int(n_trials),
            "max_turns": guard["max_turns"],
            "max_retries": guard["max_retries"],
            "request_timeout_sec": guard["request_timeout_sec"],
            "seed": load_yaml(CONFIG / "eval_config.yaml")["seed"],
            "hard_budget_cap_usd_n21_n23": compute_budget_cap(econ["full_run_cost_usd"],
                                                              load_yaml(CONFIG / "sprint_plan.yaml")),
        },
        "baseline_metrics": {
            "pass_1": r4(rel["pass_1"]),
            "ci_95_pass_1": [r4(x) for x in rel["pass_1_wilson_ci"]],
            "pass_k": r4(rel["pass_k"]),
            "ci_95_pass_k": [r4(x) for x in rel["pass_k_bootstrap_ci"]],
            "cost_per_solved_task_usd": r4(econ["cost_per_solved_task_usd"]),
            "latency_per_solved_task_sec": round(float(econ["latency_per_solved_task_sec"]), 2),
            "p50_latency_sec": round(float(econ["p50_latency_sec"]), 2),
            "p95_latency_sec": round(float(econ["p95_latency_sec"]), 2),
            "eval_overhead_usd": r4(econ["eval_overhead_usd"]),
            "full_run_cost_usd": r4(econ["full_run_cost_usd"]),
        },
        "environment": {
            "python": lock["python"],
            "requirements_lock_sha256": sha256_file(lock_path),
            "packages": lock["packages"],
        },
    }


def validate_manifest(m: dict) -> list[str]:
    """Gate 4 checks. Return problems (empty == OK):
      * team_name set and not a template placeholder (contains '<' or '>');
      * frozen_at parses as ISO-8601 WITH a timezone offset;
      * benchmark.repo_commit_sha and harness.git_commit_sha are 40 lowercase hex;
        benchmark.task_ids_sha256 and harness.system_prompt_sha256 are 64 lowercase hex;
      * models.target_model / models.user_simulator present and contain neither 'latest' nor 'preview';
      * protocol: 1 <= k <= n_trials (ints) and hard_budget_cap_usd_n21_n23 > 0;
      * baseline_metrics: pass_1, pass_k in [0, 1]; ci_95_pass_k = [lo, hi] with lo <= pass_k <= hi;
        cost/latency/overhead values >= 0;
      * every audit_exclusions entry has id and reason in {Ambiguous-Instruction, Checker-Bug}.
      * harness.dirty is not True: a manifest frozen from uncommitted harness changes is not reproducible.
    """
    # TODO(Block 3.15 – validate manifest): Gate 4 checks listed in the docstring
    problems: list[str] = []
    if not isinstance(m, dict):
        return ["manifest is not a mapping"]

    def sec(name: str) -> dict:
        s = m.get(name)
        if not isinstance(s, dict):
            problems.append(f"missing section '{name}'")
            return {}
        return s

    def isnum(x) -> bool:
        return isinstance(x, (int, float)) and not isinstance(x, bool)

    team = m.get("team_name")
    if not isinstance(team, str) or not team.strip() or "<" in team or ">" in team:
        problems.append(f"team_name not set or still a placeholder: {team!r}")

    fa = m.get("frozen_at")
    try:
        if datetime.fromisoformat(str(fa)).tzinfo is None:
            problems.append(f"frozen_at has no timezone offset: {fa!r}")
    except ValueError:
        problems.append(f"frozen_at is not ISO-8601: {fa!r}")

    bench, harness, models = sec("benchmark"), sec("harness"), sec("models")
    protocol, bm = sec("protocol"), sec("baseline_metrics")
    for where, key, rx, label in ((bench, "repo_commit_sha", SHA1_RE, "benchmark"),
                                  (harness, "git_commit_sha", SHA1_RE, "harness"),
                                  (bench, "task_ids_sha256", SHA256_RE, "benchmark"),
                                  (harness, "system_prompt_sha256", SHA256_RE, "harness")):
        if not (isinstance(where.get(key), str) and rx.match(where[key])):
            problems.append(f"{label}.{key} is not lowercase hex of the right length: {where.get(key)!r}")

    for key in ("target_model", "user_simulator"):
        v = models.get(key)
        if not isinstance(v, str) or not v:
            problems.append(f"models.{key} missing")
        elif "latest" in v.lower() or "preview" in v.lower():
            problems.append(f"models.{key} is a moving alias, not a snapshot: {v!r}")

    k, n = protocol.get("k"), protocol.get("n_trials")
    if not (isinstance(k, int) and not isinstance(k, bool) and isinstance(n, int) and not isinstance(n, bool)
            and 1 <= k <= n):
        problems.append(f"protocol needs integers 1 <= k <= n_trials, got k={k!r}, n_trials={n!r}")
    cap = protocol.get("hard_budget_cap_usd_n21_n23")
    if not (isnum(cap) and cap > 0):
        problems.append(f"protocol.hard_budget_cap_usd_n21_n23 must be > 0, got {cap!r}")

    for key in ("pass_1", "pass_k"):
        v = bm.get(key)
        if not (isnum(v) and 0 <= v <= 1):
            problems.append(f"baseline_metrics.{key} must be in [0, 1], got {v!r}")
    ci, pk = bm.get("ci_95_pass_k"), bm.get("pass_k")
    if not (isinstance(ci, (list, tuple)) and len(ci) == 2 and all(isnum(x) for x in ci)
            and isnum(pk) and ci[0] <= pk <= ci[1]):
        problems.append(f"baseline_metrics.ci_95_pass_k must be [lo, hi] with lo <= pass_k <= hi, got {ci!r}")
    for key in ("cost_per_solved_task_usd", "latency_per_solved_task_sec", "p95_latency_sec", "eval_overhead_usd"):
        v = bm.get(key)
        if not (isnum(v) and v >= 0):
            problems.append(f"baseline_metrics.{key} must be >= 0, got {v!r}")

    for e in bench.get("audit_exclusions") or []:
        if not (isinstance(e, dict) and e.get("id")
                and e.get("reason") in {"Ambiguous-Instruction", "Checker-Bug"}):
            problems.append(f"invalid audit_exclusions entry: {e!r}")

    if harness.get("dirty") is True:
        problems.append("harness.dirty is True: freeze from a committed harness, otherwise it is not reproducible")
    return problems


def write_manifest(m: dict, path: Path) -> None:
    problems = validate_manifest(m)
    if problems:
        raise ValueError("manifest invalid:\n - " + "\n - ".join(problems))
    path.write_text("# Frozen baseline contract — Milestone C-M1. Do NOT edit by hand after the freeze.\n"
                    + yaml.safe_dump(m, sort_keys=False, allow_unicode=True), encoding="utf-8")
