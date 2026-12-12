"""Fetch the three libraries the firmware builds against, at pinned commits, into firmware/deps/.

    python fetch_deps.py

Each one is cloned shallow at a release tag and its commit is checked against the one pinned here, so a moved tag
stops the build instead of changing it quietly. Nothing from them is copied into this repository.

  tinyusb          USB device stack (MIT)                                   https://github.com/hathach/tinyusb
  cmsis_device_f0  ST's register header for the STM32F0 (Apache-2.0)        https://github.com/STMicroelectronics/cmsis_device_f0
  CMSIS_5          Arm's Cortex-M core headers (Apache-2.0), headers only   https://github.com/ARM-software/CMSIS_5
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
DEPS = HERE / "deps"
PINNED = [
    # name, url, tag, commit, sparse paths (None = whole tree)
    ("tinyusb", "https://github.com/hathach/tinyusb", "0.21.0", "dae3f9a366bfcddbf9dcf1b48d7500286a849539", ["src"]),
    ("cmsis_device_f0", "https://github.com/STMicroelectronics/cmsis_device_f0", "v2.3.8",
     "f6fbbfcdc80797779a7a1eec87f1002516ef0483", ["Include"]),
    ("CMSIS_5", "https://github.com/ARM-software/CMSIS_5", "5.9.0", "2b7495b8535bdcb306dac29b9ded4cfb679d7e5c",
     ["CMSIS/Core/Include"]),
]


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def main():
    DEPS.mkdir(exist_ok=True)
    for name, url, tag, commit, sparse in PINNED:
        dest = DEPS / name
        if not dest.exists():
            print(f"fetching {name} {tag}")
            git("clone", "--quiet", "--depth", "1", "--branch", tag, "--filter=blob:none", "--sparse", url, str(dest))
            git("sparse-checkout", "set", *sparse, cwd=dest)
        head = git("rev-parse", "HEAD", cwd=dest)
        if head != commit:
            sys.exit(f"{name}: commit {head[:12]} is not the pinned {commit[:12]} (tag {tag} moved?). "
                     f"Delete {dest} to fetch again, and check the change before pinning a new commit here.")
        print(f"ok {name} {tag} {commit[:12]}")


if __name__ == "__main__":
    main()
