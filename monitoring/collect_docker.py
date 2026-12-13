import json
import os
import re
import subprocess
import time
from pathlib import Path


DESTINATION = Path("/var/lib/fidenta-monitor/containers.json")
WINDOW = 300


def snapshot(name, previous, now):
    result = subprocess.run(
        ["/usr/bin/docker", "inspect", "--type", "container", "--format",
         "{{.Id}} {{.RestartCount}} {{json .State}}",
         name],
        capture_output=True, text=True, timeout=5, check=False,
    )
    if result.returncode:
        status = "missing" if "No such" in result.stderr else "inspect-error"
        return {"status": status, "health": "unknown", "recent_restarts": 0}
    container_id, current_count, state = result.stdout.split(maxsplit=2)
    state = json.loads(state)
    current_count = int(current_count)
    history = [(ts, count) for ts, count in previous.get("restart_history", []) if now - ts <= WINDOW]
    if previous.get("id") == container_id:
        increase = max(0, current_count - previous.get("restart_count", current_count))
        if increase:
            history.append((now, increase))
    else:
        history = []
    return {
        "id": container_id, "status": state["Status"],
        "health": state.get("Health", {}).get("Status", "none"), "restart_count": current_count,
        "restart_history": history, "recent_restarts": sum(count for _, count in history),
    }


def certbot_result():
    result = subprocess.run(
        ["/usr/bin/systemctl", "show", "certbot.service", "--property=Result", "--value"],
        capture_output=True, text=True, timeout=5, check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def main():
    names = os.getenv("FIDENTA_MONITORED_CONTAINERS", "fidenta-site-1 fidenta-cta-1").split()
    if not names or not all(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name) for name in names):
        raise ValueError("Invalid FIDENTA_MONITORED_CONTAINERS")
    try:
        previous = json.loads(DESTINATION.read_text()).get("containers", {})
    except (OSError, ValueError):
        previous = {}
    now = int(time.time())
    records = {name: snapshot(name, previous.get(name, {}), now) for name in names}
    temporary = DESTINATION.with_suffix(".tmp")
    temporary.write_text(json.dumps({
        "timestamp": now, "containers": records, "certbot_result": certbot_result(),
    }))
    temporary.chmod(0o644)
    temporary.replace(DESTINATION)


if __name__ == "__main__":
    main()
