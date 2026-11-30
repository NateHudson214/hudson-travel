"""Launch the temporary synthetic workstation backend and frontend; stop both on exit."""
import argparse
import os
from pathlib import Path
import subprocess
import signal
import sys
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend-port',type=int,default=8768)
    parser.add_argument('--frontend-port',type=int,default=5189)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[2]
    environment=os.environ.copy()
    environment.update(MARKET_DEMO_BACKEND_PORT=str(args.backend_port),
                       MARKET_DEMO_FRONTEND_PORT=str(args.frontend_port),PYTHONDONTWRITEBYTECODE='1')
    processes=[]
    try:
        processes.append(subprocess.Popen([sys.executable,'-m','backend.scripts.market_workstation_demo',
                                           '--port',str(args.backend_port)],cwd=root,env=environment,start_new_session=True))
        processes.append(subprocess.Popen(['node','frontend/scripts/market-demo.mjs'],cwd=root,env=environment,start_new_session=True))
        while all(p.poll() is None for p in processes): time.sleep(.2)
    except KeyboardInterrupt:
        pass
    finally:
        for p in processes:
            if p.poll() is None: p.send_signal(signal.SIGINT)
        for p in processes:
            try: p.wait(timeout=5)
            except subprocess.TimeoutExpired: p.kill(); p.wait()


if __name__=='__main__': main()
