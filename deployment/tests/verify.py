"""Exercise install, signed updates and removals in a temporary XDG profile."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

DEPLOYMENT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(DEPLOYMENT))

from build_release import ROOT, build
from manager import dependency_errors
from package import ENTRY, MANIFEST, PRODUCT, WIDGET, digest, encoded, from_archive


def command(args, *, env=None, stdin="", result=0, cwd=None, timeout=30):
    p = subprocess.run(args,cwd=cwd,env=env,input=stdin,text=True,capture_output=True,timeout=timeout)
    if p.returncode != result:
        raise AssertionError((args,p.returncode,p.stdout,p.stderr))
    return p.stdout + p.stderr


def wait_for(predicate, seconds=17):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        value=predicate()
        if value:
            return value
        time.sleep(.1)
    raise AssertionError("Test condition timed out")


def setup(root, archive_path):
    home=root/"home"
    env=os.environ.copy()
    env.update(HOME=str(home),XDG_DATA_HOME=str(home/"data"),XDG_CONFIG_HOME=str(home/"config"),
               XDG_STATE_HOME=str(home/"state"),XDG_RUNTIME_DIR=str(home/"runtime"),
               QT_QPA_PLATFORM="offscreen",MIXU_INSTALL_LANG="en")
    for folder in (home/"runtime",home/"config",home/"Desktop"):
        folder.mkdir(mode=0o700,parents=True)
    (home/"config/user-dirs.dirs").write_text('XDG_DESKTOP_DIR="$HOME/Desktop"\n',encoding="utf-8")
    release=root/"extract"
    info,files=from_archive(archive_path.read_bytes())
    for name,data in files.items():
        target=release/name
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
        target.chmod(info["files"].get(name,{}).get("mode",0o644))
    return home,env,release,info,files


def open_installed(env, home, app, command_line):
    lock=home/"runtime"/(PRODUCT+".lock")
    assert not lock.exists()
    command(command_line,env=env)

    def app_pid():
        try:
            pid=int(lock.read_text().splitlines()[0])
            if Path(f"/proc/{pid}/cwd").resolve().is_relative_to(app/"releases"):
                return pid
        except (OSError,ValueError,IndexError):
            pass
        return None

    return wait_for(app_pid),lock


def stop_installed(pid, lock, app):
    # Signal only the process this isolated test launched.
    cwd=Path(f"/proc/{pid}/cwd")
    if cwd.exists() and cwd.resolve().is_relative_to(app/"releases"):
        os.kill(pid,signal.SIGTERM)
    wait_for(lambda:not lock.exists())


def signed(root, trust, name, release, actual=None, product=PRODUCT):
    archive=root/(name+".tar.gz")
    archive.write_bytes(build(ROOT,actual or release))
    manifest=root/(name+".json")
    signature=root/(name+".sig")
    manifest.write_bytes(encoded({"schema":1,"product":product,"version":release,
                                 "archive_sha256":digest(archive.read_bytes())}))
    command(["/usr/bin/openssl","pkeyutl","-sign","-inkey",str(trust),"-rawin",
             "-in",str(manifest),"-out",str(signature)])
    return ["--archive",str(archive),"--manifest",str(manifest),"--signature",str(signature)]


def simulated_write(env, words, condition, crash=False, after=False):
    statement="os._exit(79)" if crash else "raise OSError('MINI06 fixture failure')"
    source=f"""import os,sys
sys.path.insert(0,{str(DEPLOYMENT)!r})
import manager,registry
original=registry.write
def failing(path, data, mode=0o644, **kw):
    if {condition}:
        if {after!r}:
            original(path,data,mode,**kw)
        {statement}
    return original(path,data,mode,**kw)
registry.write=failing
sys.exit(manager.main(sys.argv[1:]))
"""
    return command([sys.executable,"-B","-c",source,*words],env=env,stdin="YES\n",result=79 if crash else 2)


def tests(root, archive):
    home,env,release,info,files=setup(root,archive)
    root_path=home/"data/mixu-cyberlink-mini"
    receipt=root_path/"installation.json"
    journal=root_path/"transaction.json"
    settings=home/"config/mixu-cyberlink-mini"
    logs=home/"state/mixu-cyberlink-mini/logs"
    user_data=home/"data/mixu-cyberlink-mini-user"
    menu=home/"data/applications"/(ENTRY+".desktop")
    auto=home/"config/autostart"/(ENTRY+".desktop")
    desktop=home/"Desktop"/(ENTRY+".desktop")
    widget=home/"data/plasma/plasmoids"/WIDGET
    tool=lambda mode,*args,**kw: command([str(release/(mode+".sh")),*args],env=env,**kw)
    current=lambda:json.loads(receipt.read_text())["active"].split("-")[0]
    assert archive.read_bytes()==build(ROOT,info["version"])==build(ROOT,info["version"])
    assert all(not name.startswith(("backups/","firmware/","reports/")) and "/tests/" not in name
               for name in files)
    for language,start in (("de","Aufruf"),("en","Usage"),("pl","Użycie")):
        assert start in tool("install","--help","--lang",language)
        assert start in tool("uninstall","--help","--lang",language)
        tool("install","--check","--lang",language)
        tool("uninstall","--check","--lang",language)
    tool("install")
    tool("uninstall")
    assert not root_path.exists() and not logs.exists()
    assert dependency_errors(("mini06_intentionally_missing_module",))==["mini06_intentionally_missing_module"]
    target=release/"mini_web/static/index.html"
    target.write_bytes(b"tampered")
    assert "SHA-256 mismatch" in tool("install","--check",result=2)
    target.write_bytes(files["mini_web/static/index.html"])
    print("PASS deterministic package, manifest, three-language help/check, default read-only, simulated missing dependency",flush=True)

    tool("install","--install",stdin="no\n",result=2)
    assert not root_path.exists()
    menu.parent.mkdir(parents=True)
    menu.write_text("same path, foreign owner marker")
    assert "not registered" in tool("install","--install",stdin="YES\n",result=2)
    assert menu.read_text()=="same path, foreign owner marker"
    menu.unlink()
    foreign=menu.parent/"org.mixu.cyberlink.desktop"
    dev=menu.parent/"org.mixu.cyberlinkmini.desktop"
    foreign.write_text("main product fixture")
    dev.write_text("development fixture")
    simulated_write(env,["install","--install","--archive",str(archive)],"path.name == 'installation.json'")
    assert not receipt.exists() and not journal.exists() and not menu.exists()
    assert not list((root_path/"releases").glob("*"))
    print("PASS confirmation, unmanaged conflict and first-install rollback",flush=True)

    tool("install","--install","--desktop","--widget",stdin="YES\n")
    assert current()=="1.0.0" and not auto.exists() and desktop.is_file() and menu.is_file()
    assert desktop.stat().st_mode & 0o111 and not menu.stat().st_mode & 0o111
    command(["desktop-file-validate",str(menu),str(desktop)],env=env)
    command(["kpackagetool6","--type","Plasma/Applet","--show",WIDGET],env=env)
    assert f"/usr/bin/gtk-launch {ENTRY}" in (widget/"contents/ui/main.qml").read_text()
    assert "NumberAnimation" in (widget/"contents/ui/main.qml").read_text()
    assert digest((widget/"contents/images/cyberlink.png").read_bytes())==digest((root_path/"icon.png").read_bytes())
    settings.mkdir(parents=True)
    (settings/"keep").write_text("preferences")
    user_data.mkdir()
    (user_data/"keep").write_text("data")
    tool("install","--install","--autostart",stdin="YES\n")
    assert auto.is_file() and "Terminal=false" in auto.read_text()
    tool("install","--install","--autostart-off",stdin="YES\n")
    assert not auto.exists()
    assert (settings/"keep").read_text()=="preferences"
    print("PASS fresh/repeated installation, Plasma package, permissions and explicit autostart control",flush=True)
    for launcher in (["gtk-launch",ENTRY],["gio","launch",str(desktop)]):
        pid,lock=open_installed(env,home,root_path,launcher)
        try:
            time.sleep(1)
            assert lock.is_file()
            assert "MINI is running" in tool("uninstall","--uninstall",stdin="YES\n",result=2)
        finally:
            stop_installed(pid,lock,root_path)
    print("PASS installed app via menu and Desktop entry, running-app uninstall guard, graceful Qt shutdown",flush=True)

    key=root/"test-ed25519.key"
    public=settings/"update-ed25519.pem"
    command(["/usr/bin/openssl","genpkey","-algorithm","ED25519","-out",str(key)])
    update=signed(root,key,"upgrade","1.0.1")
    assert "trust key" in tool("install","--update-check",*update,result=2)
    command(["/usr/bin/openssl","pkey","-in",str(key),"-pubout","-out",str(public)])
    assert "1.0.1" in tool("install","--update-check",*update)
    assert current()=="1.0.0"
    bad_signature=Path(update[5])
    proof=bad_signature.read_bytes()
    bad_signature.write_bytes(bytes([proof[0]^1])+proof[1:])
    assert "signature" in tool("install","--update",*update,result=2)
    bad_signature.write_bytes(proof)
    bad_archive=Path(update[1])
    original=bad_archive.read_bytes()
    bad_archive.write_bytes(original+b"changed")
    assert "SHA-256 mismatch" in tool("install","--update-check",*update,result=2)
    bad_archive.write_bytes(original)
    bad_product=signed(root,key,"foreign","1.0.1",product="org.mixu.cyberlink")
    assert "Invalid manifest" in tool("install","--update-check",*bad_product,result=2)
    print("PASS explicit MINI trust, valid Ed25519, rejected altered signature/archive and other product",flush=True)

    simulated_write(env,["install","--update",*update],"path.name == 'installation.json'",crash=True)
    assert current()=="1.0.0" and journal.is_file()
    assert "Interrupted transaction" in tool("install","--check")
    assert journal.is_file()
    tool("install","--recover",stdin="YES\n")
    assert not journal.exists() and len(list((root_path/"releases").iterdir()))==1
    tool("install","--update",*update,stdin="YES\n")
    assert current()=="1.0.1" and not journal.exists()
    next_update=signed(root,key,"next","1.0.2")
    simulated_write(env,["install","--update",*next_update],"path.name == 'installation.json'",crash=True,after=True)
    assert current()=="1.0.2" and journal.is_file()
    tool("install","--recover",stdin="YES\n")
    assert current()=="1.0.2" and not journal.exists()
    older=signed(root,key,"older","1.0.0")
    assert "newer" in tool("install","--update",*older,result=2)
    tool("install","--rollback",stdin="YES\n")
    assert current()=="1.0.1" and (settings/"keep").read_text()=="preferences"
    assert "newer" in tool("install","--update-check",*update,result=2)
    print("PASS signed update, interruption before/after commit, recovery, downgrade protection and rollback",flush=True)

    command([str(root_path/"control/install.sh"),"--install","--autostart"],env=env,stdin="YES\n")
    tool("uninstall","--check")
    tool("uninstall","--uninstall","--purge-data",stdin="YES\nno\n",result=2)
    assert receipt.exists() and auto.exists()
    # Keep an unrelated file in the registered widget directory.
    unrelated=widget/"user-note"
    unrelated.write_text("foreign")
    tool("uninstall","--uninstall",stdin="YES\n")
    assert all(not item.exists() for item in (receipt,menu,desktop,auto,widget/"metadata.json"))
    assert (settings/"keep").exists() and (user_data/"keep").exists() and (logs/"install.log").exists()
    assert unrelated.read_text()=="foreign" and foreign.read_text()=="main product fixture" and dev.read_text()=="development fixture"
    tool("uninstall","--uninstall","--purge-data","--lang","pl",stdin="TAK\nDANE\n")
    assert not settings.exists() and not user_data.exists() and not logs.exists()
    assert unrelated.exists() and foreign.exists() and dev.exists()
    print("PASS uninstall removes only registered files, keeps data by default, separate Polish purge confirmation",flush=True)


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="mini06-verify-") as directory:
        tests(Path(directory),Path(sys.argv[1]).resolve())
