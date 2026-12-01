from __future__ import annotations

import json
import selectors
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KUBECTL = [str(ROOT / "bin" / "kubectl"), "--kubeconfig", str(ROOT / "kubeconfig")]


def pod(namespace: str, app: str) -> dict:
    output = subprocess.check_output(
        KUBECTL + ["-n", namespace, "get", "pods", "-l", f"app={app}", "-o", "json"],
        text=True,
    )
    ready = [item for item in json.loads(output)["items"] if item["status"]["phase"] == "Running"]
    if not ready:
        raise RuntimeError(f"No running {app} pod in {namespace}")
    return ready[0]


def run(namespace: str, name: str, code: str) -> str:
    return subprocess.check_output(
        KUBECTL + ["-n", namespace, "exec", name, "--", "python3", "-c", code],
        text=True, timeout=30,
    ).strip()


def held_test(producer: str, consumer: str, holder_code: str, contender_code: str) -> None:
    holder = subprocess.Popen(
        KUBECTL + ["-n", "tsc-masa", "exec", "-i", producer, "--", "python3", "-u", "-c", holder_code],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(holder.stdout, selectors.EVENT_READ)
            if not selector.select(timeout=30):
                raise TimeoutError("Lock holder did not start")
            if holder.stdout.readline().strip() != "ready":
                raise RuntimeError("Lock holder failed to initialize")
        if run("lab", consumer, contender_code) != "blocked":
            raise RuntimeError("The other node acquired a lock that should be held")
        holder.stdin.write("\n")
        holder.stdin.flush()
        _, error = holder.communicate(timeout=30)
        if holder.returncode:
            raise RuntimeError(f"Lock holder failed: {error}")
    finally:
        if holder.poll() is None:
            holder.terminate()
            holder.wait(timeout=10)


def main() -> None:
    producer = pod("tsc-masa", "masa-producer")
    consumer = pod("lab", "masa-consumer")
    if producer["spec"]["nodeName"] == consumer["spec"]["nodeName"]:
        raise RuntimeError("The lock test requires producer and consumer on different nodes")
    producer_name = producer["metadata"]["name"]
    consumer_name = consumer["metadata"]["name"]
    suffix = uuid.uuid4().hex
    lock_name = f".tsc-flock-test-{suffix}"
    db_name = f".tsc-sqlite-test-{suffix}.db"
    lock_path = f"/data/{lock_name}"
    db_path = f"/data/{db_name}"
    try:
        held_test(
            producer_name, consumer_name,
            f"import fcntl,sys; f=open({lock_path!r},'w'); fcntl.flock(f,fcntl.LOCK_EX); print('ready',flush=True); sys.stdin.readline()",
            f"import fcntl; f=open({lock_path!r},'r+');\ntry: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)\nexcept BlockingIOError: print('blocked')\nelse: raise SystemExit('flock unexpectedly acquired')",
        )
        held_test(
            producer_name, consumer_name,
            f"import sqlite3,sys; c=sqlite3.connect({db_path!r}); c.execute('create table t (v int)'); c.commit(); c.execute('begin immediate'); c.execute('insert into t values (1)'); print('ready',flush=True); sys.stdin.readline(); c.commit(); c.close()",
            f"import sqlite3; c=sqlite3.connect({db_path!r},timeout=1);\ntry: c.execute('begin immediate')\nexcept sqlite3.OperationalError as e:\n if e.sqlite_errorcode != sqlite3.SQLITE_BUSY: raise\n print('blocked')\nelse: raise SystemExit('SQLite lock unexpectedly acquired')",
        )
        value = run("lab", consumer_name, f"import sqlite3; c=sqlite3.connect({db_path!r}); print(c.execute('select v from t').fetchone()[0])")
        if value != "1":
            raise RuntimeError("The second node could not read the committed SQLite data")
        print(f"Cross-node flock and SQLite locking verified: {producer['spec']['nodeName']} / {consumer['spec']['nodeName']}")
    finally:
        for name in (lock_name, db_name, db_name + "-journal"):
            (ROOT / "data" / name).unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, TimeoutError, sqlite3.Error, subprocess.SubprocessError) as exc:
        print(f"Storage test failed: {exc}", file=sys.stderr)
        sys.exit(1)
