"""Firefox BiDi automation using an isolated, temporary browser profile."""

import base64
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from websocket import create_connection


class Firefox:
    def __init__(self):
        self.folder = tempfile.TemporaryDirectory()
        self.stderr = tempfile.TemporaryFile()
        self.connection = None
        self.process = subprocess.Popen(
            ["firefox-esr", "--headless", "--no-remote", "--profile", self.folder.name,
             "--remote-debugging-port", "0", "about:blank"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self.stderr,
            start_new_session=True,
        )
        self.sequence = 0
        try:
            for _ in range(120):
                self.stderr.seek(0)
                log = self.stderr.read().decode(errors="replace")
                match = re.search(r"WebDriver BiDi listening on (ws://127\.0\.0\.1:\d+)", log)
                if match:
                    self.connection = create_connection(match[1] + "/session", timeout=10, suppress_origin=True)
                    break
                if self.process.poll() is not None:
                    raise RuntimeError(log)
                time.sleep(.1)
            if self.connection is None:
                raise RuntimeError("Firefox BiDi endpoint was not available")
            self.call("session.new", {"capabilities": {}})
        except Exception:
            self.close()
            raise

    def call(self, method, params):
        self.sequence += 1
        self.connection.send(json.dumps({"id": self.sequence, "method": method, "params": params}))
        while True:
            answer = json.loads(self.connection.recv())
            if answer.get("id") == self.sequence:
                if answer.get("type") == "error":
                    raise AssertionError(answer)
                return answer["result"]

    def tab(self, url, width=1280, height=980):
        context = self.call("browsingContext.create", {"type": "tab"})["context"]
        self.resize(context,width,height)
        self.call("browsingContext.navigate", {"context":context,"url":url,"wait":"complete"})
        return context

    def resize(self, context, width, height):
        self.call("browsingContext.setViewport", {"context":context,"viewport":{"width":width,"height":height}})

    def evaluate(self, context, expression):
        result = self.call("script.evaluate", {"expression":expression,"target":{"context":context},
                                              "awaitPromise":True,"resultOwnership":"none"})
        assert result["type"] == "success", result
        return result["result"].get("value")

    def screenshot(self, context, path):
        result = self.call("browsingContext.captureScreenshot", {"context":context,"origin":"viewport"})
        path.write_bytes(base64.b64decode(result["data"]))

    def resources(self):
        ticks = pss = 0
        for path in Path("/proc").glob("[0-9]*/stat"):
            try:
                _, tail = path.read_text().rsplit(")",1)
                fields = tail.split()
                if int(fields[3]) == self.process.pid:
                    ticks += int(fields[11]) + int(fields[12])
                    rollup = path.with_name("smaps_rollup").read_text()
                    pss += int(re.search(r"^Pss:\s+(\d+)",rollup,re.MULTILINE)[1])
            except (OSError, ValueError, IndexError):
                continue
        return ticks/os.sysconf("SC_CLK_TCK"),pss/1024

    def close(self):
        if self.connection is not None:
            try:
                self.call("browser.close", {})
            except Exception:
                pass
            finally:
                self.connection.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=5)
        self.stderr.close()
        self.folder.cleanup()
