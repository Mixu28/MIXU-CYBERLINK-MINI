"""Single-writer lifecycle and shared snapshot API."""

from collections import deque
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import logging
import threading
import time
import uuid

from . import protocol
from .collector import Collector, project
from .transport import VID_PID, DeviceIdentityChanged, SenderAlreadyRunning, discover_candidates, open_port, sender_lock
from .wlan import validate_expectations

LOG = logging.getLogger(__name__)
STAGES = ("sender_lock", "first_sample", "usb_identity", "serial_open", "first_write")


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def freshness(age):
    if age is None:
        return "UNKNOWN"
    if age >= 5:
        return "OFFLINE"
    return "STALE" if age >= 2 else "CURRENT"


def alert(code, priority, message, **details):
    return {"code": code, "priority": priority, "message": message, "details": details}


def sample_alerts(sample):
    result = []
    for code in sorted(set(sample["source_errors"])):
        if code.startswith("wlan.expected_missing."):
            result.append(alert(code, "error", "Expected WLAN adapter is missing", interface=code.rsplit(".", 1)[-1]))
        else:
            result.append(alert(code, "warning", "Could not read the data source", source=code))
    for adapter in sample["wlan"]["adapters"]:
        if adapter["differences"]:
            result.append(alert(f"wlan.mismatch.{adapter['name']}", "warning", "Verified WLAN state differs from expectation",
                                differences=adapter["differences"]))
    return result


class HostEngine:
    """Thread-safe in-process API. Callers never handle the serial port."""

    def __init__(self, *, expected_wlan=None, history_size=600, interval=1.0,
                 collector_factory=None, discover_devices=discover_candidates, serial_factory=open_port, lock_factory=sender_lock):
        if not 1 <= history_size <= 3600 or not 0.1 <= interval <= 1.5:
            raise ValueError("Invalid history size or sampling interval")
        expected = validate_expectations(deepcopy(expected_wlan if expected_wlan is not None else {}))
        self._collector_factory = collector_factory or (lambda: Collector(expected=expected))
        self._discover, self._open, self._lock_factory = discover_devices, serial_factory, lock_factory
        self._interval = interval
        self._guard = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._history = deque(maxlen=history_size)
        self._events = deque(maxlen=160)
        self._logged = {}
        self._approved = None
        self._needs_reapproval = False
        self._reset()

    def candidates(self):
        return self._discover()

    def approve_device(self, device):
        """Only the local desktop calls this after an explicit selection."""
        with self._guard:
            if (self._approved is not None or self._phase == "stopping"
                    or device is None or device not in self.candidates()):
                return False
            self._approved = device
            self._needs_reapproval = False
            return True

    def _reset(self):
        self._phase = "stopped"
        self._usb_state = "stopped"
        self._device = None
        self._sample = None
        self._sample_at = self._sample_mono = None
        self._write_at = self._write_mono = self._sequence = None
        self._session = None
        self._written = 0
        self._completed = set()
        self._alerts = {}
        self._history.clear()
        self._events.clear()
        self._logged.clear()

    def start(self):
        with self._guard:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._reset()
            self._stop.clear()
            self._phase, self._usb_state = "starting", "waiting"
            self._session = f"mini03_{uuid.uuid4().hex[:20]}"
            self._thread = threading.Thread(target=self._worker, name="mini-host-engine")
            self._thread.start()
            return True

    def stop(self, timeout=3.0):
        if timeout < 0:
            raise ValueError("Stop timeout cannot be negative")
        with self._guard:
            thread = self._thread
            if thread is None or not thread.is_alive():
                self._approved = None
                self._needs_reapproval = False
                return True
            self._phase = "stopping"
            self._stop.set()
        thread.join(timeout)
        return not thread.is_alive()

    def snapshot(self):
        with self._guard:
            if self._phase in {"stopped", "error"} and self._approved is not None:
                if self._approved not in self.candidates():
                    self._approved = None
                    self._needs_reapproval = True
            now = time.monotonic()
            sample_age = None if self._sample_mono is None else round(now - self._sample_mono, 3)
            write_age = None if self._write_mono is None else round(now - self._write_mono, 3)
            active = list(self._alerts.values())
            if self._phase == "running" and sample_age is not None and sample_age >= 2:
                active.append(alert("sample_stale", "warning", "The host snapshot is stale"))
            if self._phase == "running" and self._usb_state == "connected" and write_age is not None and write_age >= 2:
                active.append(alert("telemetry_stale", "warning", "No recent completed USB write"))
            active.sort(key=lambda item: (item["priority"] != "error", item["code"]))
            return deepcopy({
                "engine_state": self._phase,
                "host_status": "online" if self._phase == "running" else self._phase,
                "sample": self._sample, "sample_at": self._sample_at,
                "sample_age_s": sample_age, "sample_freshness": freshness(sample_age),
                "usb_state": self._usb_state, "dongle": self._device,
                "device_approval": ("device_approved" if self._approved is not None else
                                    "device_reapproval" if self._needs_reapproval else "device_unapproved"),
                "transport": {"session": self._session, "last_sequence": self._sequence,
                              "frames_written": self._written, "last_write_at": self._write_at,
                              "write_age_s": write_age, "freshness": freshness(write_age),
                              "dongle_processing_confirmed": None},
                "alerts": active, "events": list(self._events),
                "initialization": {"steps": {stage: stage in self._completed for stage in STAGES},
                                   "completed": len(self._completed), "total": len(STAGES)},
                "animation": self._animation(active, write_age),
            })

    def history(self, limit=None):
        with self._guard:
            items = list(self._history)
            if limit is not None:
                items = items[-limit:] if limit > 0 else []
            return deepcopy(items)

    def _animation(self, alerts, write_age):
        if self._phase in {"stopped", "stopping"}:
            return "idle"
        if self._phase == "error" or any(item["priority"] == "error" for item in alerts):
            return "error"
        if self._usb_state != "connected":
            return "waiting"
        if freshness(write_age) != "CURRENT":
            return "stale" if write_age is not None else "starting"
        wlan = (self._sample or {}).get("wlan", {}).get("wire") or {}
        sdr = (self._sample or {}).get("sdr", {})
        rx = (wlan.get("rx_bps") or 0) > 0 or sdr.get("rx") is True
        tx = (wlan.get("tx_bps") or 0) > 0 or sdr.get("tx") is True
        return "rx_tx" if rx and tx else "rx" if rx else "tx" if tx else "ready"

    def _replace_alerts(self, active, at, now):
        self._logged = {code: when for code, when in self._logged.items() if now - when < 60}
        latest = {item["code"]: item for item in active}
        for code, item in latest.items():
            if code not in self._alerts:
                self._events.append({"at": at, "kind": "alert_raised", "alert": item})
                if code not in self._logged:
                    LOG.log(logging.ERROR if item["priority"] == "error" else logging.WARNING,
                            "%s: %s", code, item["message"])
                    self._logged[code] = now
                    if len(self._logged) > 256:
                        self._logged.pop(next(iter(self._logged)))
        for code in self._alerts.keys() - latest.keys():
            self._events.append({"at": at, "kind": "alert_cleared", "code": code})
        self._alerts = latest

    def _publish(self, sample, events, state, device, written_seq, sent_at, faults):
        now, at = time.monotonic(), timestamp()
        with self._guard:
            if self._phase != "stopping":
                self._phase = "running"
            if state != self._usb_state:
                self._events.append({"at": at, "kind": "transport", "state": state})
                if state == "connected":
                    LOG.info("MINI serial port: %s", device.tty)
            self._usb_state = state
            self._device = {
                "tty": device.tty, "product": device.product, "speed_kbps": device.speed_kbps, "usb_id": VID_PID
            } if device else None
            for row in sample["usb"] or ():
                row["is_mini"] = device is not None and row["path"] == device.usb_path and row["id"] == VID_PID
            self._sample, self._sample_at, self._sample_mono = sample, at, now
            self._completed.add("first_sample")
            if device:
                self._completed.add("usb_identity")
            if state == "connected" or written_seq is not None:
                self._completed.add("serial_open")
            if written_seq is not None:
                self._write_at, self._write_mono = sent_at
                self._sequence = written_seq
                self._written += 1
                self._completed.add("first_write")
            for item in events:
                self._events.append({"at": at, **item})
            self._replace_alerts(sample_alerts(sample) + faults, at, now)
            wlan = sample["wlan"]["wire"] or {}
            self._history.append({"at": at, "cpu_pct": sample["system"]["cpu_pct"],
                                  "ram_pct": sample["system"]["ram_pct"],
                                  "cpu_temperature_c": sample["system"]["cpu_temperature_c"],
                                  "rx_bps": wlan.get("rx_bps"), "tx_bps": wlan.get("tx_bps"),
                                  "wlan_adapter": wlan.get("adapter"), "usb_state": state})

    @staticmethod
    def _close(port):
        if port is not None:
            try:
                port.close()
            except OSError as exc:
                LOG.warning("Serial close: %s", exc)

    def _worker(self):
        failed = None
        try:
            with self._lock_factory():
                with self._guard:
                    self._completed.add("sender_lock")
                self._poll()
        except SenderAlreadyRunning as exc:
            failed = alert("sender_busy", "error", str(exc))
        except Exception as exc:
            LOG.debug("MINI host worker failed", exc_info=True)
            failed = alert("engine_failure", "error", f"{type(exc).__name__}: {exc}")
        finally:
            with self._guard:
                self._phase, self._usb_state = ("error", "error") if failed else ("stopped", "stopped")
                self._device = None
                self._approved = None
                self._needs_reapproval = False
                self._replace_alerts([failed] if failed else [], timestamp(), time.monotonic())

    def _poll(self):
        collector = self._collector_factory()
        device = port = None
        sequence = 0
        needs_boundary = False
        deadline = time.monotonic()
        try:
            while not self._stop.is_set():
                sample, errors, events = collector.sample()
                sample["source_errors"] = errors
                if self._stop.is_set():
                    break
                faults, written_seq, sent_at = [], None, None
                target = None
                with self._guard:
                    approved, reapproval = self._approved, self._needs_reapproval
                state = "lost" if reapproval else "waiting"
                if reapproval:
                    faults.append(alert("dongle_lost", "error", "Local MINI device confirmation required"))
                try:
                    if approved is not None:
                        if approved not in self.candidates():
                            raise DeviceIdentityChanged("Confirmed USB attachment is unavailable")
                        target = approved
                        if port is None and not self._stop.is_set():
                            port = self._open(target)
                            if target != device:
                                needs_boundary = False
                            device = target
                        if port is not None:
                            state = "connected"
                except OSError as exc:
                    self._close(port)
                    port = target = None
                    self._invalidate_approval()
                    state = "lost" if isinstance(exc, DeviceIdentityChanged) else "error"
                    code = "dongle_lost" if state == "lost" else "usb_interrupted"
                    faults.append(alert(code, "error", str(exc)))
                if target is not None and target.tty_identity is not None:
                    metadata = next((row for row in sample["usb"] or ()
                                     if row["path"] == target.usb_path and row["id"] == VID_PID), None)
                    if metadata is not None:
                        target = replace(target, speed_kbps=metadata["speed_kbps"], busnum=metadata["busnum"],
                                         devnum=metadata["devnum"])
                if port is not None and not self._stop.is_set():
                    current_seq = sequence
                    sequence = (sequence + 1) & protocol.UINT32_MAX
                    try:
                        wire = protocol.frame(project(sample, target), self._session, current_seq)
                        if needs_boundary:
                            if port.write(b"\n") != 1:
                                raise OSError("Could not terminate an interrupted line")
                            needs_boundary = False
                        if port.write(wire) != len(wire):
                            raise OSError("Incomplete serial write")
                        written_seq, sent_at = current_seq, (timestamp(), time.monotonic())
                    except OSError as exc:
                        needs_boundary = True
                        faults.append(alert("telemetry_send", "error", str(exc)))
                        self._close(port)
                        port, target, state = None, None, "error"
                        self._invalidate_approval()
                    except ValueError as exc:
                        faults.append(alert("telemetry_encoding", "error", str(exc)))
                self._publish(sample, events, state, target, written_seq, sent_at, faults)
                deadline += self._interval
                now = time.monotonic()
                if deadline < now:
                    deadline = now + self._interval
                self._stop.wait(deadline - now)
        finally:
            self._close(port)
            close = getattr(collector, "close", None)
            if close is not None:
                close()

    def _invalidate_approval(self):
        with self._guard:
            self._approved = None
            self._needs_reapproval = True
