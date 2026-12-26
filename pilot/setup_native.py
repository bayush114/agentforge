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


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "models", nargs="+", choices=["oss-native", "gem12", "qwen", "mix"]
    )
    cli.add_argument("--output", type=Path, default=DEFAULT)
    cli.add_argument("--offline-source", type=Path)
    args = cli.parse_args()
    if args.output.exists():
        raise SystemExit(
            "Choose a new output directory. No existing runtime will be overwritten."
        )
    os.umask(0o077)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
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
        target.rename(args.output)


if __name__ == "__main__":
    main()
