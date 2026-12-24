#!/usr/bin/env python3
"""Audited remote-operation gateway for the bigdata host.

Every supported operation writes an immutable record under ops/audit/:
  - audit.jsonl                 structured index (timestamp, operation, cmd, output, rc)
  - raw/YYYYMMDD/HHMMSS-*.log   human-readable transcript
  - remote/                     mirror of the server-side /var/log/bd-ops transcripts

Usage:
  python ops/bd.py exec "command"
  python ops/bd.py execf ops/steps/01-survey.sh [--timeout 120]
  python ops/bd.py put <local> <remote>
  python ops/bd.py get <remote> <local>
  python ops/bd.py sync-audit

All exec scripts are executed on the server through /usr/local/sbin/bd-audit-run
when installed, so the server keeps an independent transcript that is mirrored
back to ops/audit/remote/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "ops" / "audit"
RAW = AUDIT / "raw"
REMOTE_MIRROR = AUDIT / "remote"
AUDIT_INDEX = AUDIT / "audit.jsonl"
HOST = "bigdata"
TZ = timezone(timedelta(hours=8))
REMOTE_WRAPPER = "/usr/local/sbin/bd-audit-run"

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def ensure_dirs() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    REMOTE_MIRROR.mkdir(parents=True, exist_ok=True)


def record(op: str, command: str, *, argv=None, rc=None, stdout="", stderr="",
           started=None, extra=None, raw_name=None) -> str:
    ensure_dirs()
    eid = uuid.uuid4().hex[:12]
    end = now()
    started = started or end
    entry = {
        "id": eid,
        "ts_start": started,
        "ts_end": end,
        "host": HOST,
        "actor": "dsh-agent/root",
        "op": op,
        "command": command,
        "argv": argv or [],
        "exit_code": rc,
        "stdout": stdout,
        "stderr": stderr,
    }
    if extra:
        entry["extra"] = extra
    with AUDIT_INDEX.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    raw = RAW / datetime.now(TZ).strftime("%Y%m%d") / (raw_name or f"{datetime.now(TZ).strftime('%H%M%S')}-{eid}-{op}.log")
    raw.parent.mkdir(parents=True, exist_ok=True)
    with raw.open("w", encoding="utf-8", newline="\n") as f:
        f.write(f"# id: {eid}\n# host: {HOST}\n# actor: dsh-agent/root\n# op: {op}\n# start: {started}\n# end: {end}\n")
        if extra:
            f.write("# extra: " + json.dumps(extra, ensure_ascii=False) + "\n")
        f.write("## command\n" + command + "\n## output\n")
        if stdout:
            f.write(stdout)
            if not stdout.endswith("\n"):
                f.write("\n")
        if stderr:
            f.write("## stderr\n" + stderr)
            if not stderr.endswith("\n"):
                f.write("\n")
        f.write(f"## exit_code: {rc}\n")
    return eid


def _pump(pipe, sink, collector, prefix=""):
    try:
        for raw in iter(pipe.readline, b""):
            text = raw.decode("utf-8", errors="replace")
            collector.append(text)
            sink.write(text)
            sink.flush()
    finally:
        try:
            pipe.close()
        except Exception:
            pass


def run_stream(argv, *, stdin_bytes=None, timeout=None, log_prefix=""):
    """Run a local process, stream output with UTF-8 decoding, return (rc, out, err)."""
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE if stdin_bytes is not None else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    out_parts, err_parts = [], []
    t_out = threading.Thread(target=_pump, args=(proc.stdout, sys.stdout, out_parts))
    t_err = threading.Thread(target=_pump, args=(proc.stderr, sys.stderr, err_parts))
    t_out.daemon = t_err.daemon = True
    t_out.start(); t_err.start()
    timed_out = False
    if stdin_bytes is not None:
        try:
            proc.stdin.write(stdin_bytes)
            proc.stdin.close()
        except Exception:
            pass
    try:
        rc = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        rc = proc.wait()
    t_out.join(timeout=10); t_err.join(timeout=10)
    if timed_out:
        err_parts.append(f"\n[bd.py] local timeout after {timeout}s; remote process may have been killed (SIGHUP).\n")
    return rc, "".join(out_parts), "".join(err_parts)


def cmd_exec(script: str, timeout=None, label="exec") -> int:
    started = now()
    # execute remote wrapper if present, else plain bash; script arrives on stdin
    remote = ("if [ -x " + REMOTE_WRAPPER + " ]; then exec " + REMOTE_WRAPPER +
              "; else exec bash -s; fi")
    argv = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", HOST, remote]
    print(f"[bd.py] {label} @ {started} (audited)", flush=True)
    rc, out, err = run_stream(argv, stdin_bytes=script.encode("utf-8"), timeout=timeout)
    if err:
        sys.stderr.write(err)
    eid = record("exec", script, argv=["ssh", HOST, remote], rc=rc, stdout=out, stderr=err,
                 started=started, extra={"label": label})
    print(f"[bd.py] exit={rc} audit_id={eid}", flush=True)
    return rc


def cmd_put(local: str, remote: str) -> int:
    lp = Path(local).resolve()
    if not lp.exists():
        print(f"[bd.py] local path missing: {lp}", file=sys.stderr)
        return 2
    if lp.is_dir():
        size = sum(p.stat().st_size for p in lp.rglob("*") if p.is_file())
        files = sum(1 for p in lp.rglob("*") if p.is_file())
        digest = None
    else:
        size = lp.stat().st_size
        files = 1
        digest = sha256_file(lp) if size <= 2 * 1024 ** 3 else None
    started = now()
    argv = ["scp", "-r", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", str(lp), f"{HOST}:{remote}"]
    print(f"[bd.py] put {lp} -> {HOST}:{remote} ({files} file(s), {size} bytes)", flush=True)
    rc, out, err = run_stream(argv, timeout=1800)
    if err:
        sys.stderr.write(err)
    eid = record("put", " ".join(argv), argv=argv, rc=rc, stdout=out, stderr=err, started=started,
                 extra={"local": str(lp), "remote": remote, "bytes": size, "files": files, "sha256": digest})
    print(f"[bd.py] exit={rc} audit_id={eid}", flush=True)
    return rc


def cmd_get(remote: str, local: str) -> int:
    lp = Path(local).resolve()
    lp.parent.mkdir(parents=True, exist_ok=True)
    started = now()
    argv = ["scp", "-r", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", f"{HOST}:{remote}", str(lp)]
    print(f"[bd.py] get {HOST}:{remote} -> {lp}", flush=True)
    rc, out, err = run_stream(argv, timeout=1800)
    if err:
        sys.stderr.write(err)
    size = None
    if lp.exists():
        size = lp.stat().st_size if lp.is_file() else sum(p.stat().st_size for p in lp.rglob("*") if p.is_file())
    eid = record("get", " ".join(argv), argv=argv, rc=rc, stdout=out, stderr=err, started=started,
                 extra={"remote": remote, "local": str(lp), "bytes": size})
    print(f"[bd.py] exit={rc} audit_id={eid}", flush=True)
    return rc


def cmd_sync_audit() -> int:
    started = now()
    REMOTE_MIRROR.mkdir(parents=True, exist_ok=True)
    argv = ["scp", "-r", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", f"{HOST}:/var/log/bd-ops", str(REMOTE_MIRROR)]
    print(f"[bd.py] sync server audit -> {REMOTE_MIRROR}", flush=True)
    rc, out, err = run_stream(argv, timeout=300)
    if err:
        sys.stderr.write(err)
    count = sum(1 for p in (REMOTE_MIRROR / "bd-ops").rglob("*") if p.is_file())
    eid = record("sync-audit", " ".join(argv), argv=argv, rc=rc, stdout=out, stderr=err, started=started,
                 extra={"mirror_files": count})
    print(f"[bd.py] exit={rc} mirror_files={count} audit_id={eid}", flush=True)
    return rc


def main() -> int:
    ensure_dirs()
    ap = argparse.ArgumentParser(description="Audited bigdata SSH gateway")
    sub = ap.add_subparsers(dest="op", required=True)
    p = sub.add_parser("exec"); p.add_argument("script"); p.add_argument("--timeout", type=int, default=None); p.add_argument("--label", default="exec")
    p = sub.add_parser("execf"); p.add_argument("file"); p.add_argument("--timeout", type=int, default=None)
    p = sub.add_parser("put"); p.add_argument("local"); p.add_argument("remote")
    p = sub.add_parser("get"); p.add_argument("remote"); p.add_argument("local")
    sub.add_parser("sync-audit")
    args = ap.parse_args()
    if args.op == "exec":
        return cmd_exec(args.script, args.timeout, args.label)
    if args.op == "execf":
        f = Path(args.file).resolve()
        return cmd_exec(f.read_text(encoding="utf-8"), args.timeout, label=f"execf:{f.name}")
    if args.op == "put":
        return cmd_put(args.local, args.remote)
    if args.op == "get":
        return cmd_get(args.remote, args.local)
    if args.op == "sync-audit":
        return cmd_sync_audit()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
