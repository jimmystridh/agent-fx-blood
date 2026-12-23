"""Runs one job in a worker process, in the server's place."""
import json, subprocess, tempfile, threading

def work(program, job, env, seconds=30):
    """The lines the worker wrote, its exit status and its error output. Whatever it wants to do is approved."""
    lines = []
    with tempfile.TemporaryFile("w+") as errors:
        worker = subprocess.Popen([program, "worker"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, text=True, env=env)
        too_long = threading.Timer(seconds, worker.kill); too_long.start()
        try:
            worker.stdin.write(json.dumps(job) + "\n"); worker.stdin.flush()
            for line in worker.stdout:
                lines.append(json.loads(line))
                if lines[-1] == "Committing": worker.stdin.write("saved\n"); worker.stdin.flush()
                if "Asking" in lines[-1]:
                    ask = lines[-1]["Asking"]["ask"]
                    wants = ask.get("Decide", {}).get("proposals", []) if isinstance(ask, dict) else []
                    worker.stdin.write(json.dumps({"decisions": [{"id": w["id"], "verdict": "approved"} for w in wants]} if wants else {}) + "\n"); worker.stdin.flush()
                    if not wants: lines.pop()
            worker.wait()
        finally: too_long.cancel(); worker.kill(); worker.wait()
        errors.seek(0)
        return lines, worker.returncode, errors.read()
