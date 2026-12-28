"""Explicit install only. Pin llama.cpp, headers and weight bytes. Never called by chat."""

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCK = json.loads((HERE / "native.lock.json").read_text())
DEFAULT = Path.home() / "Library/Application Support/AgentForge/Runtime/gguf"


def obtain(name, source, offline):
    spec = LOCK[name]
    path = source / name
    if not path.exists():
        if offline:
            raise FileNotFoundError(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "/usr/bin/curl",
                "-q",
                "--proto",
                "=https",
                "-fLsS",
                "--retry",
                "2",
                spec["url"],
                "-o",
                str(path),
            ],
            check=True,
        )
    if path.is_symlink() or path.stat().st_size != spec["bytes"]:
        raise ValueError(f"Unexpected file size or link for {name}")
    with path.open("rb") as stream:
        fcntl.fcntl(stream, fcntl.F_NOCACHE, 1)
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != spec["sha256"]:
        raise ValueError(f"Digest mismatch for {name}")
    return path


def stamp_inkling(target, prefill_batch=128):
    bridge = target / "inference.dylib"
    subprocess.run(["/usr/bin/codesign", "--sign", "-", "--timestamp=none", str(bridge)], check=True)
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(bridge)], check=True)
    weight = (target / "inkling.gguf").stat()
    receipt = {
        "profile": "inkling-b13723-24-q8" + ("-b256" if prefill_batch == 256 else ""),
        "sha256": LOCK["inkling.gguf"]["sha256"],
        "bytes": weight.st_size,
        "device": weight.st_dev,
        "inode": weight.st_ino,
        "mtime_ns": weight.st_mtime_ns,
    }
    (target / "verified-inkling.json").write_text(json.dumps(receipt) + "\n")


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "models", nargs="+", choices=["oss-native", "gem12", "qwen", "mix", "inkling"]
    )
    cli.add_argument("--output", type=Path)
    cli.add_argument("--offline-source", type=Path)
    cli.add_argument("--inkling-prefill-batch", type=int, choices=(128, 256), default=128)
    args = cli.parse_args()
    deep = args.models == ["inkling"]
    if "inkling" in args.models and not deep:
        cli.error("Install Inkling separately from the ordinary runtime.")
    if not deep and args.inkling_prefill_batch != 128:
        cli.error("The experimental batch is specific to Inkling.")
    output = args.output or (DEFAULT.with_name("deep-inkling") if deep else DEFAULT)
    if output.exists():
        raise SystemExit(
            "Choose a new output directory. No existing runtime will be overwritten."
        )
    os.umask(0o077)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp)
        target = stage / "gguf"
        target.mkdir()
        source = args.offline_source or stage / "artifacts"
        names = [p for p in LOCK if not p.endswith(".gguf")] + [
            m + ".gguf" for m in args.models
        ]
        for name in names:
            p = obtain(name, source, bool(args.offline_source))
            if name.endswith(".gguf"):
                # Same-volume clone where supported. Never follow a model name from chat.
                subprocess.run(
                    ["/bin/cp", "-c", str(p), str(target / name)], check=True
                )
        with tarfile.open(source / "llama.tar.gz") as tf:
            tf.extractall(stage, filter="data")
        version = "llama-b13723"
        binary = target / version
        binary.mkdir()
        for p in (stage / version).iterdir():
            if (
                p.name.startswith(("libggml", "libllama.")) and p.suffix == ".dylib"
            ) or p.name == "LICENSE":
                shutil.copy2(p, binary / p.name, follow_symlinks=False)
        subprocess.run(
            [
                "/usr/bin/clang++",
                "-O2",
                "-std=c++17",
                "-dynamiclib",
                *([
                    "-DFORGE_GPU_LAYERS=24", f"-DFORGE_PREFILL_BATCH={args.inkling_prefill_batch}",
                ] if deep else []),
                "-Wl,-install_name,@rpath/inference.dylib",
                "-I" + str(source / "include"),
                "-L" + str(binary),
                "-Wl,-rpath,@loader_path/" + version,
                str(HERE / "inference.cpp"),
                "-lllama",
                "-lggml",
                "-lggml-base",
                "-o",
                str(target / "inference.dylib"),
            ],
            check=True,
        )
        if deep:
            stamp_inkling(target, args.inkling_prefill_batch)
        target.rename(output)


if __name__ == "__main__":
    main()
