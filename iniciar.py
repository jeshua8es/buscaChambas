"""Arranca la interfaz de inmediato y actualiza las ofertas en segundo plano."""

import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
REPORTS_DIR = BASE_DIR / "reports"
SERVER_URL = "http://127.0.0.1:8765"


def stop_previous_server() -> None:
    command = (
        "Get-CimInstance Win32_Process -Filter \"name='python.exe'\" | "
        "Where-Object { $_.CommandLine -like '*local_server.py*' } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", command],
        capture_output=True,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def prepare_today_report() -> Path:
    REPORTS_DIR.mkdir(exist_ok=True)
    today_report = REPORTS_DIR / f"report_{datetime.now():%Y-%m-%d}.html"
    if today_report.exists():
        return today_report

    previous_reports = sorted(
        REPORTS_DIR.glob("report_*.html"), key=lambda path: path.stat().st_mtime, reverse=True
    )
    if previous_reports:
        shutil.copy2(previous_reports[0], today_report)
        return today_report

    subprocess.run(
        [sys.executable, "run_daily.py", "--no-open", "--no-refresh-catalog"],
        cwd=BASE_DIR,
        check=True,
    )
    return today_report


def start_server(report: Path) -> None:
    stdout_log = open(REPORTS_DIR / "_server.log", "w", encoding="utf-8")
    stderr_log = open(REPORTS_DIR / "_server_err.log", "w", encoding="utf-8")
    subprocess.Popen(
        [sys.executable, "local_server.py", "--report", report.name],
        cwd=BASE_DIR,
        stdout=stdout_log,
        stderr=stderr_log,
        creationflags=(
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        ),
        close_fds=True,
    )
    stdout_log.close()
    stderr_log.close()


def wait_for_server() -> None:
    last_error = None
    for _ in range(30):
        try:
            with urllib.request.urlopen(f"{SERVER_URL}/refresh-status", timeout=1):
                return
        except OSError as error:
            last_error = error
            time.sleep(0.25)
    raise RuntimeError(f"El servidor local no respondió: {last_error}")


def main() -> None:
    stop_previous_server()
    report = prepare_today_report()
    start_server(report)
    wait_for_server()

    with urllib.request.urlopen(f"{SERVER_URL}/refresh", timeout=2):
        pass
    webbrowser.open(f"{SERVER_URL}/{report.name}")
    print("Aplicación abierta. Las ofertas se están actualizando en segundo plano.")


if __name__ == "__main__":
    main()