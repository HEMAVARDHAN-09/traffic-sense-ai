import platform
import shutil
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

REQUIRED_DIRECTORIES = [
    "backend",
    "frontend",
    "traffic_core",
    "data_pipeline",
    "ml",
    "jobs",
    "data/raw",
    "data/interim",
    "data/processed",
    "artifacts/models",
    "artifacts/scalers",
    "artifacts/metrics",
    "artifacts/manifests",
    "reports/figures",
    "reports/evaluation",
    "reports/data_quality",
    "tests",
    "docs",
    "scripts",
    "requirements",
    ".github/workflows",
]

REQUIRED_FILES = [
    ".gitignore",
    "README.md",
    "PROJECT_STATUS.md",
]


def verify_environment():
    errors = []

    print("=" * 60)
    print("TrafficSense AI - Environment Verification")
    print("=" * 60)

    print(f"Operating System: {platform.system()}")
    print(f"Python Version: {platform.python_version()}")
    print(f"Python Executable: {sys.executable}")
    print(f"Project Directory: {PROJECT_ROOT}")

    print("\nChecking Python configuration...")

    if sys.version_info[:2] == (3, 11):
        print("[PASS] Python 3.11 detected")
    else:
        errors.append("Python 3.11 is required")

    expected_env = (PROJECT_ROOT / ".venv").resolve()

    if (
        sys.prefix != sys.base_prefix
        and Path(sys.prefix).resolve() == expected_env
    ):
        print("[PASS] Correct virtual environment")
    else:
        errors.append("Incorrect virtual environment")

    print("\nChecking project directories...")

    for directory in REQUIRED_DIRECTORIES:
        path = PROJECT_ROOT / directory

        if path.is_dir():
            print(f"[PASS] {directory}")
        else:
            errors.append(f"Missing directory: {directory}")

    print("\nChecking project files...")

    for filename in REQUIRED_FILES:
        path = PROJECT_ROOT / filename

        if path.is_file() and path.stat().st_size > 0:
            print(f"[PASS] {filename}")
        else:
            errors.append(f"Missing or empty file: {filename}")

    print("\nChecking development tools...")

    for tool in ["git", "node", "npm"]:
        if shutil.which(tool):
            print(f"[PASS] {tool} installed")
        else:
            errors.append(f"{tool} not found")

    if (PROJECT_ROOT / ".git").exists():
        print("[PASS] Git repository initialized")
    else:
        errors.append("Git repository missing")

    disk = shutil.disk_usage(PROJECT_ROOT)
    free_space = disk.free / (1024 ** 3)

    print(f"\nAvailable disk space: {free_space:.2f} GB")

    print("\n" + "=" * 60)

    if errors:
        print("ENVIRONMENT VERIFICATION FAILED")

        for error in errors:
            print(f"[FAIL] {error}")

        return False

    print("ALL ENVIRONMENT CHECKS PASSED")
    print("=" * 60)

    return True


if __name__ == "__main__":
    success = verify_environment()
    sys.exit(0 if success else 1)