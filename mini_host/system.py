"""System measurements from local counters, without probing remote hosts."""

from pathlib import Path
import shutil
import socket

from .linux import integer, read


def percent(part, total):
    return (100 * part + total // 2) // total if 0 <= part <= total and total > 0 else None


def cpu_sample(proc):
    first = (read(proc / "stat") or "").splitlines()
    fields = first[0].split() if first else []
    if len(fields) < 9 or fields[0] != "cpu":
        return None
    counts = [integer(value) for value in fields[1:9]]
    if any(value is None or value < 0 for value in counts):
        return None
    return sum(counts), counts[3] + counts[4]


def cpu_temperature(sys):
    preferred = []
    for path in (sys / "class/hwmon").glob("hwmon*"):
        driver = read(path / "name")
        if driver not in {"coretemp", "k10temp", "zenpower", "cpu_thermal"}:
            continue
        for value in path.glob("temp*_input"):
            temp = integer(read(value))
            label = read(value.with_name(value.name.replace("_input", "_label"))) or ""
            if temp is not None and -40000 <= temp <= 150000:
                preferred.append((label.startswith(("Package", "Tdie", "Tctl")), temp, label or driver))
    for path in (sys / "class/thermal").glob("thermal_zone*"):
        label = read(path / "type")
        if label in {"x86_pkg_temp", "cpu-thermal", "cpu_thermal", "soc_thermal"}:
            temp = integer(read(path / "temp"))
            if temp is not None and -40000 <= temp <= 150000:
                preferred.append((True, temp, label))
    if preferred:
        _, temp, source = max(preferred)
        return round(temp / 1000, 1), source
    return None, None


class SystemCollector:
    def __init__(self, proc=Path("/proc"), sys=Path("/sys"), disk=Path("/")):
        self.proc, self.sys, self.disk = proc, sys, disk
        self.previous_cpu = cpu_sample(proc)

    def sample(self):
        errors = []
        current = cpu_sample(self.proc)
        cpu = None
        if current is None:
            errors.append("system.cpu")
        elif self.previous_cpu is not None:
            total = current[0] - self.previous_cpu[0]
            idle = current[1] - self.previous_cpu[1]
            cpu = percent(total - idle, total)
        self.previous_cpu = current
        mem = {}
        for line in (read(self.proc / "meminfo") or "").splitlines():
            key, _, value = line.partition(":")
            fields = value.split()
            if key in {"MemTotal", "MemAvailable"} and fields:
                mem[key] = integer(fields[0])
        total, available = mem.get("MemTotal"), mem.get("MemAvailable")
        used = total - available if total is not None and available is not None else None
        ram = percent(used, total) if used is not None else None
        if ram is None:
            errors.append("system.ram")
        uptime = (read(self.proc / "uptime") or "").split()
        try:
            uptime = int(float(uptime[0]))
        except (IndexError, ValueError, OverflowError):
            uptime = None
            errors.append("system.uptime")
        try:
            usage = shutil.disk_usage(self.disk)
            disk = {"mount": str(self.disk), "total_bytes": usage.total, "used_bytes": usage.used,
                    "free_bytes": usage.free, "used_pct": percent(usage.used, usage.total)}
        except OSError:
            disk = None
            errors.append("system.disk")
        temperature, source = cpu_temperature(self.sys)
        return {"host": socket.gethostname(), "cpu_pct": cpu, "ram_pct": ram,
                "ram_total_bytes": total * 1024 if total is not None else None,
                "ram_used_bytes": used * 1024 if ram is not None else None,
                "cpu_temperature_c": temperature, "temperature_source": source,
                "uptime_s": uptime, "disk": disk}, errors
