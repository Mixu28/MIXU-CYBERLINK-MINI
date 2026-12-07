"""MINI user installer, uninstaller and offline update interface."""

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from package import ENTRY, MANIFEST, PRODUCT, Failure, bounded, digest, from_archive, from_tree, signed_update, version
from registry import Paths, Registry, present, safe, slot_version

SOURCE = Path(__file__).resolve().parents[1]
LANGUAGES = ("de", "en", "pl")
MESSAGES = json.loads(Path(__file__).with_name("messages.json").read_text(encoding="utf-8"))
INSTALL = ("check", "install", "update-check", "update", "rollback", "recover")
UNINSTALL = ("check", "uninstall")


class Parser(argparse.ArgumentParser):
    def error(self, _message):
        raise Failure("arguments")


class Console:
    def __init__(self, language):
        self.language = language

    def text(self, key):
        return MESSAGES[key][self.language]

    def say(self, key, detail="", file=None):
        print(self.text(key) + (": " + str(detail) if detail else ""), file=file, flush=True)

    def ask(self, prompt, answer):
        try:
            response = input(self.text(prompt) + ": ")
        except EOFError:
            response = ""
        if response.strip() != self.text(answer):
            raise Failure("cancel")


def parse(kind, words):
    p = Parser(add_help=False, allow_abbrev=False)
    modes = p.add_mutually_exclusive_group()
    for mode in ("help", *(INSTALL if kind == "install" else UNINSTALL)):
        modes.add_argument("--" + mode, action="store_const", const=mode, dest="mode")
    p.add_argument("--lang", choices=LANGUAGES)
    if kind == "install":
        for key in ("archive", "manifest", "signature"):
            p.add_argument("--" + key, type=Path)
        p.add_argument("--desktop", action="store_true")
        p.add_argument("--widget", action="store_true")
        startup = p.add_mutually_exclusive_group()
        startup.add_argument("--autostart", action="store_true")
        startup.add_argument("--autostart-off", action="store_true")
    else:
        p.add_argument("--purge-data", action="store_true")
    options = p.parse_args(words)
    options.mode = options.mode or "check"
    if kind == "install":
        if (options.mode not in ("help", "install")
                and (options.desktop or options.widget or options.autostart or options.autostart_off)):
            raise Failure("arguments")
        if options.mode in ("update", "update-check"):
            if not all((options.archive, options.manifest, options.signature)):
                raise Failure("arguments")
        elif options.manifest or options.signature or (options.archive and options.mode not in ("help", "check", "install")):
            raise Failure("arguments")
    elif options.purge_data and options.mode not in ("help", "uninstall"):
        raise Failure("arguments")
    return options


def help_text(kind, console):
    console.say("title")
    common = " [--lang de|en|pl]"
    if kind == "install":
        print(console.text("install_help") + " [--help|--check|--install|--update-check|--update|--rollback|--recover]" + common)
        print("  --install [--archive FILE] [--desktop] [--widget] [--autostart|--autostart-off]")
        print("  --update-check / --update --archive FILE --manifest FILE --signature FILE")
        console.say("install_options")
    else:
        print(console.text("uninstall_help") + " [--help|--check|--uninstall]" + common)
        print("  --uninstall [--purge-data]")
        console.say("uninstall_options")


def dependency_errors(modules=("PyQt6.QtWidgets", "PIL.Image", "serial")):
    missing = []
    for module in modules:
        code = ("import importlib,sys; name=sys.argv[1]; mod=importlib.import_module(name); "
                "assert name != 'serial' or mod.VERSION == '3.5'")
        check = subprocess.run([sys.executable, "-IB", "-c", code, module],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=6)
        if check.returncode:
            missing.append(module)
    return missing


def check_runtime(paths, console, installed, widget=False, update=False):
    missing = dependency_errors()
    if widget and not shutil.which("kpackagetool6"):
        missing.append("kpackagetool6")
    if update and not Path("/usr/bin/openssl").is_file():
        missing.append("OpenSSL")
    if missing:
        raise Failure("dependencies", ", ".join(missing))
    for path in (paths.root, paths.logs, paths.config, paths.user_data, paths.links["menu"]):
        safe(path)
        parent = path.parent
        while not parent.exists():
            parent = parent.parent
        if not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
            raise Failure("unsafe", parent)
    # Check permissions on candidates without confirming or opening any port.
    runtime = SOURCE
    if not (runtime / "mini_host/transport.py").is_file() and installed:
        runtime = paths.root / "releases" / installed["active"]
    ports = []
    if (runtime / "mini_host/transport.py").is_file():
        command = ("from mini_host import transport as t; "
                   "found=t.discover_candidates() if hasattr(t,'discover_candidates') else (t.discover(),); "
                   "print('\\n'.join(d.tty for d in found if d is not None))")
        probe = subprocess.run([sys.executable, "-B", "-c", command], cwd=runtime, text=True, capture_output=True, timeout=6)
        if probe.returncode == 0:
            ports = probe.stdout.splitlines()
    if not ports:
        console.say("usb_absent")
    for port in ports:
        console.say("usb_ok" if os.access(port, os.R_OK | os.W_OK) else "usb_denied", port)


def addon_entry(paths, autostart=False):
    launcher = str(paths.links["launcher"])
    argument = launcher
    for symbol in ("\\", '"', "$", chr(96)):
        argument = argument.replace(symbol, ("\\\\\\" if symbol == "\\" else "\\\\") + symbol)
    argument = argument.replace("%", "%%")
    icon = str(paths.links["icon"]).replace("\\", "\\\\")
    return (
        "[Desktop Entry]\nType=Application\nName=MIXU CYBERLINK MINI V1.0 PROFESSIONAL\n"
        "Comment=Local hardware and system telemetry\nComment[de]=Lokale Hardware- und Systemtelemetrie\n"
        "Comment[pl]=Lokalna telemetria sprzętu i systemu\n"
        f'Exec=/usr/bin/python3 -B "{argument}"\nTryExec=/usr/bin/python3\nIcon={icon}\n'
        "Terminal=false\nCategories=Utility;\nStartupNotify=true\nStartupWMClass=CyberlinkMini\n"
        + ("X-GNOME-Autostart-enabled=true\n" if autostart else "")
    ).encode()


def load_optional_package(paths, args, current):
    if args.archive is not None:
        return from_archive(bounded(args.archive))
    if (SOURCE / MANIFEST).is_file():
        return from_tree(SOURCE)
    if current and args.mode == "install":
        return from_tree(paths.root / "releases" / current["active"])
    if args.mode == "install":
        raise Failure("missing", MANIFEST)
    return None


def package_plan(paths, current, package, args, updating=False):
    info, files = package
    slot = info["version"] + "-" + digest(files[MANIFEST])[:16]
    original = current or {"product":PRODUCT,"active":None,"previous":None,"slots":{},"links":{}}
    after = deepcopy(original)
    additions = {}
    if current and updating:
        if version(info["version"]) <= max(slot_version(item) for item in current["slots"]):
            raise Failure("downgrade", info["version"])
        after["previous"] = current["active"]
    elif current and current["active"] != slot:
        raise Failure("use_update", info["version"])
    if slot not in after["slots"]:
        after["slots"][slot] = {name:digest(data) for name,data in files.items()}
        for name,data in files.items():
            path = paths.root / "releases" / slot / name
            additions[path] = (data, info["files"].get(name, {}).get("mode", 0o644))
    after["active"] = slot

    def register(key, data, mode=0o644):
        if key not in after["links"]:
            path = paths.links[key]
            additions[path] = (data, mode)
            after["links"][key] = {"path":str(path),"sha256":digest(data)}

    icon = files["resources/CYBER-INTRO-GOLD/reference/assets/icons/mixu-cyberlink-512.png"]
    if not current:
        bases = {"launcher":"deployment/launch.py","install":"install.sh","uninstall":"uninstall.sh",
                 "manager":"deployment/manager.py","package":"deployment/package.py",
                 "registry":"deployment/registry.py","messages":"deployment/messages.json"}
        for key,name in bases.items():
            register(key, files[name], info["files"][name]["mode"])
        register("icon", icon)
        register("menu", addon_entry(paths))
    if not updating:
        if args.desktop:
            if paths.desktop is None or not paths.desktop.is_dir():
                raise Failure("desktop_missing")
            register("desktop", addon_entry(paths), 0o755)
        if args.widget:
            safe(paths.widget)
            if paths.widget.exists() and "widget_metadata" not in after["links"]:
                raise Failure("conflict", paths.widget)
            register("widget_metadata", files["deployment/widget/metadata.json"])
            register("widget_qml", files["deployment/widget/main.qml"])
            register("widget_icon", icon)
        if args.autostart:
            register("autostart", addon_entry(paths, True))
        if args.autostart_off:
            after["links"].pop("autostart", None)
    return after, additions


def write_log(paths, line, console):
    try:
        folder = safe(paths.logs)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        log = safe(folder / "install.log")
        if log.exists() and log.stat().st_size >= 1024 * 1024:
            log.replace(safe(folder / "install.log.1"))
        with os.fdopen(os.open(log, os.O_CREAT | os.O_NOFOLLOW | os.O_APPEND | os.O_WRONLY, 0o600), "a", encoding="utf-8") as file:
            file.write(datetime.now(timezone.utc).isoformat(timespec="seconds") + "  " + line + "\n")
    except (OSError, Failure):
        console.say("logging", paths.logs, file=sys.stderr)


def show_state(paths, current, console):
    for key,path in (("paths",paths.root),("configuration",paths.config),("data",paths.user_data),("logs",paths.logs)):
        console.say(key, path)
    console.say("installed", current["active"].split("-")[0] if current else console.text("none"))


def run(kind, args, console):
    if args.mode == "help":
        help_text(kind, console)
        return
    if sys.platform != "linux" or sys.version_info < (3,13):
        raise Failure("system")
    if os.getuid() == 0 or os.geteuid() == 0:
        raise Failure("root")
    paths = Paths()
    registry = Registry(paths)
    mode = args.mode
    current = registry.current()
    pending = present(safe(paths.journal))
    show_state(paths, current, console)
    if pending:
        console.say("recover")
    if mode in ("check","update-check"):
        if not pending:
            registry.verify(current)
        if kind == "install":
            check_runtime(paths, console, current, update=mode=="update-check")
            if mode=="update-check":
                if current is None:
                    raise Failure("no_install")
                pack = signed_update(args.manifest,args.signature,args.archive,paths.trust)
                console.say("available",pack[0]["version"])
                package_plan(paths,current,pack,args,True)
            else:
                pack = load_optional_package(paths,args,current)
                if pack:
                    console.say("available",pack[0]["version"])
                if not current and not pending and present(paths.links["menu"]):
                    raise Failure("conflict",paths.links["menu"])
            if pack:
                console.say("package_ok")
        console.say("passed")
        return

    # Verify predictable failures before prompting. Recover only in an explicitly confirmed mode.
    if paths.active_application():
        raise Failure("busy")
    if kind == "install":
        if mode in ("install","update"):
            check_runtime(paths,console,current,widget=args.widget,update=mode=="update")
        if mode == "install":
            pack = load_optional_package(paths,args,current)
            console.say("available", pack[0]["version"])
            console.say("package_ok")
        elif mode == "update":
            pack = signed_update(args.manifest,args.signature,args.archive,paths.trust)
            console.say("available", pack[0]["version"])
            console.say("package_ok")
        elif mode == "rollback" and current and current["previous"]:
            console.say("available",current["previous"].split("-")[0])
        if not pending and mode in ("install", "update"):
            if mode == "update" and current is None:
                raise Failure("no_install")
            planned, _ = package_plan(paths, current, pack, args, mode == "update")
            registry.check_destinations(registry.files(current), registry.files(planned))
    console.ask("confirm","yes")
    if kind == "uninstall" and args.purge_data:
        console.ask("purge_confirm","purge_yes")
    with paths.mutate():
        if paths.active_application():
            raise Failure("busy")
        if registry.recover():
            console.say("restored")
        current = registry.current()
        try:
            if mode == "recover":
                registry.verify(current)
            elif mode == "uninstall":
                if current is None and not args.purge_data:
                    raise Failure("no_install")
                registry.commit(current,None,{})
                if args.purge_data:
                    for directory in (paths.config, paths.user_data, paths.logs):
                        if safe(directory).is_dir():
                            shutil.rmtree(directory)
            elif mode == "rollback":
                if current is None or not current["previous"]:
                    raise Failure("no_rollback")
                after = deepcopy(current)
                after["active"], after["previous"] = current["previous"], current["active"]
                registry.commit(current,after,{})
            else:
                if mode == "update" and current is None:
                    raise Failure("no_install")
                after, additions = package_plan(paths,current,pack,args,mode=="update")
                registry.commit(current,after,additions)
            if not (kind=="uninstall" and args.purge_data):
                write_log(paths,mode+" OK",console)
        except (Failure,OSError):
            write_log(paths,mode+" FAIL",console)
            raise
    console.say("done")


def main(argv=None):
    kind, *words = sys.argv[1:] if argv is None else argv
    locale = os.environ.get("MIXU_INSTALL_LANG") or os.environ.get("LC_ALL") or os.environ.get("LANG","")
    default = locale[:2].lower()
    lang = words[words.index("--lang")+1] if "--lang" in words and words.index("--lang")+1 < len(words) else default
    console = Console(lang if lang in LANGUAGES else "en")
    try:
        args = parse(kind,words)
        if args.lang:
            console.language = args.lang
        run(kind,args,console)
    except Failure as exc:
        console.say(exc.key,exc.detail,file=sys.stderr)
        return 2
    except (OSError, subprocess.SubprocessError) as exc:
        console.say("io",exc,file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
