# Android APK Build Notes

The Kivy user interface packaged in this repository can be compiled into an
Android APK with [Buildozer](https://github.com/kivy/buildozer). The process
requires internet access for downloading the Android SDK/NDK, Gradle, and the
Python-for-Android build chain.

## Prerequisites

1. Linux host (Ubuntu 22.04 or newer recommended).
2. System packages:
   ```bash
   sudo apt update
   sudo apt install openjdk-17-jdk python3-venv python3-pip unzip git
   ```
3. Python packages:
   ```bash
   pip install --upgrade pip
   pip install buildozer Cython==0.29.36
   ```

## Building the APK

```bash
# From the repository root
buildozer android debug
```

The first build downloads several gigabytes of tooling. When the command
finishes, the generated APKs are placed in the `bin/` directory.

## Offline or firewalled environments

The build chain cannot be assembled without access to the remote package
repositories used by APT, PyPI, and Buildozer. If you are working in a restricted
network, mirror the required archives on a machine with internet access and
configure the environment to point to those mirrors before invoking Buildozer.
