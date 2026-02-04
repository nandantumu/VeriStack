#!/usr/bin/env python3
"""
Per-container GPU usage Prometheus exporter.

Uses nvidia-smi for per-process GPU memory and maps PIDs to Docker container
names via /proc/<pid>/cgroup and the Docker API. Run with host PID namespace
and Docker socket (e.g. pid: "host", mount /var/run/docker.sock).
"""

import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import docker
from prometheus_client import REGISTRY, Gauge, start_http_server
from prometheus_client.core import GaugeMetricFamily


def get_gpu_processes():
    """Return list of (gpu_uuid, pid, used_memory_mb) from nvidia-smi."""
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-compute-apps=gpu_uuid,pid,used_memory",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=10,
        )
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as e:
        return []  # no GPU or nvidia-smi failed

    rows = []
    for line in out.strip().splitlines() if out.strip() else []:
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3:
            continue
        gpu_uuid, pid_s, mem_s = parts[0], parts[1], parts[2]
        if pid_s == "N/A" or mem_s == "N/A":
            continue
        try:
            pid = int(pid_s)
            mem_mb = float(mem_s)
        except ValueError:
            continue
        rows.append((gpu_uuid, pid, mem_mb))
    return rows


def _proc_root() -> str:
    """Use /host/proc when running with host /proc mounted (e.g. for Docker)."""
    return "/host/proc" if os.path.isdir("/host/proc") else "/proc"


def pid_to_container_id(pid: int) -> str | None:
    """Read /proc/<pid>/cgroup and return Docker container ID if present."""
    path = f"{_proc_root()}/{pid}/cgroup"
    if not os.path.isfile(path):
        return None
    try:
        with open(path) as f:
            for line in f:
                # cgroup v1: .../docker/<container_id>  ;  cgroup v2: 0::/.../docker-<id>.scope
                if "/docker/" in line:
                    m = re.search(r"/docker/([a-f0-9]+)", line.strip())
                    if m:
                        return m.group(1)
                if "docker-" in line and ".scope" in line:
                    m = re.search(r"docker-([a-f0-9]+)\.scope", line.strip())
                    if m:
                        return m.group(1)
    except (OSError, PermissionError):
        pass
    return None


def get_container_name(client: docker.DockerClient, container_id: str) -> str:
    """Resolve container ID (full or short) to name (e.g. veristack_embed)."""
    if not container_id or len(container_id) < 2:
        return f"unknown_{container_id[:12]}" if container_id else "unknown"
    try:
        c = client.containers.get(container_id)
        # name has leading slash in API
        return (c.name or c.id[:12]).lstrip("/")
    except docker.errors.NotFound:
        # try by short id
        try:
            for cont in client.containers.list(all=True):
                if cont.id.startswith(container_id) or container_id.startswith(cont.id[:12]):
                    return (cont.name or cont.id[:12]).lstrip("/")
        except Exception:
            pass
        return f"unknown_{container_id[:12]}"
    except Exception:
        return f"unknown_{container_id[:12]}"


def collect_metrics():
    """Gather per-container GPU memory and expose as Prometheus gauges."""
    try:
        client = docker.from_env()
    except Exception:
        client = None
    processes = get_gpu_processes()
    # (container_name, gpu_uuid) -> total_memory_mb
    by_container_gpu: dict[tuple[str, str], float] = {}
    name_cache: dict[str, str] = {}

    for gpu_uuid, pid, mem_mb in processes:
        cid = pid_to_container_id(pid)
        if cid:
            if cid not in name_cache and client:
                name_cache[cid] = get_container_name(client, cid)
            name = name_cache.get(cid, f"unknown_{cid[:12]}")
        else:
            name = f"host_pid_{pid}"
        key = (name, gpu_uuid)
        by_container_gpu[key] = by_container_gpu.get(key, 0) + mem_mb

    # Export as Prometheus metrics
    memory_gauge = GaugeMetricFamily(
        "nvidia_container_gpu_memory_megabytes",
        "GPU memory used by container (from nvidia-smi compute apps)",
        labels=["container", "gpu_uuid"],
    )
    for (container, gpu_uuid), mem_mb in by_container_gpu.items():
        memory_gauge.add_metric([container, gpu_uuid], mem_mb)
    return [memory_gauge]


class PerContainerGPUCollector:
    def collect(self):
        return collect_metrics()


def main():
    port = int(os.environ.get("EXPORTER_PORT", "9450"))
    REGISTRY.register(PerContainerGPUCollector())
    start_http_server(port)
    print(f"Per-container GPU exporter listening on :{port}", file=sys.stderr)
    try:
        while True:
            import time
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
