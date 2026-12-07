"""A foreground entry point for Parrot OS."""

import argparse
import json
import logging
import signal
import sys
import threading

from .engine import HostEngine
from .wlan import read_expectations


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-wlan", metavar="JSON", help="explicit local WLAN expectations for comparison only")
    parser.add_argument("--json", action="store_true", help="print one shared host snapshot per new sample")
    args = parser.parse_args(argv)
    if sys.platform != "linux":
        parser.error("The collectors and serial lock require Linux")
    try:
        expected = read_expectations(args.expected_wlan)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    stopped = threading.Event()

    def stop_signal(signum, frame):
        stopped.set()

    signal.signal(signal.SIGINT, stop_signal)
    signal.signal(signal.SIGTERM, stop_signal)
    engine = HostEngine(expected_wlan=expected)
    engine.start()
    previous = None
    exit_code = 0
    try:
        while not stopped.wait(0.25):
            view = engine.snapshot()
            if view["engine_state"] == "error":
                exit_code = 1
                break
            if args.json and view["sample_at"] is not None and view["sample_at"] != previous:
                print(json.dumps(view, ensure_ascii=False), flush=True)
                previous = view["sample_at"]
    except BrokenPipeError:
        exit_code = 1
    finally:
        if engine.stop():
            logging.info("MINI host engine stopped; serial port released")
        else:
            logging.error("MINI host engine did not finish in the stop timeout")
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
