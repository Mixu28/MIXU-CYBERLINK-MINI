"""Build a deterministic MINI host-only release archive from explicit inputs."""

import argparse
import gzip
import io
import json
from pathlib import Path
import tarfile

from package import ENTRY, MANIFEST, PRODUCT, WIDGET, digest, encoded, from_archive, version

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "resources/CYBER-INTRO-GOLD"
EXECUTABLE = {"install.sh","uninstall.sh","mini_desktop/launch.sh"}


def sources(root, release):
    files = {"VERSION": (release + "\n").encode()}

    def add(source, destination=None):
        files[destination or source] = (root / source).read_bytes()

    for folder in ("mini_host","mini_desktop","mini_web"):
        for path in sorted((root / folder).glob("*.py")):
            if path.name != "build_art.py":
                add(path.relative_to(root).as_posix())
    for source in ("install.sh","uninstall.sh","CHANGELOG.md","mini_desktop/launch.sh",
                   "mini_desktop/translations.json","mini_host/requirements.txt",
                   "deployment/manager.py","deployment/package.py","deployment/registry.py",
                   "deployment/messages.json","deployment/launch.py"):
        add(source)
    for path in sorted((root / "mini_web/static").rglob("*")):
        if path.is_file() and (path.suffix in {".js",".css",".html",".json",".png"}) and not path.is_symlink():
            add(path.relative_to(root).as_posix())
    for name in ("README.md","INSTALL.de.md","INSTALL.en.md","INSTALL.pl.md"):
        add("docs/mini06/"+name,name)
    for name in ("reference/LICENSE","reference/gui/cyber_intro.py","reference/assets/splash/cyber_intro.png",
                 "reference/assets/icons/mixu-cyberlink-512.png","reference/assets/icons/mixu-cyberlink-256.png",
                 "fonts/dejavu/DejaVuSansMono.ttf","fonts/dejavu/DejaVuSansMono-Bold.ttf",
                 "fonts/dejavu/DejaVuSans-Bold.ttf","fonts/dejavu/copyright","PROVENIENZ.tsv"):
        add("resources/CYBER-INTRO-GOLD/"+name)
    widget = root / "resources/CYBER-INTRO-GOLD/reference/desktop/kde/org.mixu.cyberlink"
    qml = (widget / "contents/ui/main.qml").read_text(encoding="utf-8")
    old = '"/bin/gtk-launch org.mixu.cyberlink"'
    if qml.count(old) != 1:
        raise ValueError("Unexpected GOLD widget entry")
    files["deployment/widget/main.qml"] = qml.replace(old, f'"/usr/bin/gtk-launch {ENTRY}"').replace(
        "CYBERLINK launch failed:", "CYBERLINK MINI launch failed:").encode()
    metadata = json.loads((widget / "metadata.json").read_text(encoding="utf-8"))
    plugin = metadata["KPlugin"]
    plugin.update({"Id":WIDGET,"Name":"MIXU CYBERLINK MINI",
                   "Description":"Animated launcher for MIXU CYBERLINK MINI","Version":release,"Icon":"preferences-system"})
    plugin["Description[de]"] = "Animierter Starter für MIXU CYBERLINK MINI"
    plugin["Description[pl]"] = "Animowany program uruchamiający MIXU CYBERLINK MINI"
    files["deployment/widget/metadata.json"] = encoded(metadata)
    return files


def build(root, release):
    version(release)
    files = sources(root, release)
    inventory = {name:{"sha256":digest(data),"mode":0o755 if name in EXECUTABLE else 0o644}
                 for name,data in files.items()}
    files[MANIFEST] = encoded({"schema":1,"product":PRODUCT,"version":release,"files":inventory})
    output = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=output, mode="wb",mtime=0,compresslevel=9) as compressed:
        with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for name,data in sorted(files.items()):
                member=tarfile.TarInfo(name)
                member.size,member.mode = len(data),inventory.get(name,{}).get("mode",0o644)
                tar.addfile(member,io.BytesIO(data))
    archive = output.getvalue()
    from_archive(archive)
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version",default=(ROOT / "VERSION").read_text(encoding="utf-8").strip())
    parser.add_argument("--output",type=Path,default=ROOT / "dist")
    args=parser.parse_args()
    archive=build(ROOT,args.version)
    args.output.mkdir(parents=True,exist_ok=True)
    path=args.output / f"mixu-cyberlink-mini-{args.version}-linux.tar.gz"
    path.write_bytes(archive)
    checksum=digest(archive)
    path.with_name(path.name+".sha256").write_text(f"{checksum}  {path.name}\n",encoding="ascii",newline="\n")
    print(f"{path} {len(archive)} bytes SHA-256 {checksum}")


if __name__=="__main__":
    main()
