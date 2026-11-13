"""Start only the isolated controlled backend/frontend; Ctrl+C stops both."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-port", type=int, default=8767)
    parser.add_argument("--frontend-port", type=int, default=5188)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    environment = os.environ.copy()
    environment["MARKET_DEMO_BACKEND_PORT"] = str(args.backend_port)
    environment["MARKET_DEMO_FRONTEND_PORT"] = str(args.frontend_port)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    processes = []
    try:
        processes.append(subprocess.Popen([sys.executable, "-m", "backend.scripts.market_demo",
            "--port", str(args.backend_port)], cwd=root, env=environment))
        processes.append(subprocess.Popen(["node", "frontend/scripts/market-demo.mjs"], cwd=root, env=environment))
        while all(process.poll() is None for process in processes):
            time.sleep(.2)
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    main()
