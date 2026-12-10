import os
import shutil
import signal
import subprocess
import time


class Edge:
    SIGNAL_PORT = 9000  # D-ITG port for signaling(Not traffic)

    def __init__(self, host, outdir):
        self.host = host
        self.name = host.name
        self.outdir = os.path.abspath(outdir)
        self.log_path = None
        self.proc = None
        self._stdout = None
        self._started_before = False

    def start(self, tag="_phase0"):
        """Start ITGRecv on the edge"""
        os.makedirs(self.outdir, exist_ok=True)

        self.log_path = os.path.join(self.outdir, f"{self.name}_ITGRecv_log{tag}.txt")

        # Truncate the stdout file on the very first start, append on restarts so
        # messages from every phase (including crashes) are kept.
        mode = "a" if self._started_before else "w"
        self._stdout = open(os.path.join(self.outdir, f"{self.name}_ITGRecv_stdout.txt"), mode)
        self._started_before = True

        if mode == "a":
            self._stdout.write(f"\n===== ITGRecv start{tag} =====\n")
            self._stdout.flush()

        self.proc = self.host.popen(["ITGRecv", "-l", self.log_path], stdout=self._stdout, stderr=subprocess.STDOUT) #Run ITGrecv command
        
        self._wait_ready()
        print(f"[{self.name}] ITGRecv started, log={self.log_path}", flush=True)

    def restart(self, tag=""):
        """Stop ITGRecv (it may already have crashed) and start a fresh one."""
        if self.proc is not None and self.proc.poll() is not None:
            print(f"[{self.name}] ITGRecv had already exited with code "
                  f"{self.proc.returncode}", flush=True)
        self.stop()
        time.sleep(1.0)  # let the old process release TCP 9000 / UDP 8999
        self.start(tag)

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def _wait_ready(self, timeout=5.0):
        """Senders stop after one packet if ITGRecv is not listening yet, so wait for it."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"ITGRecv exited with code {self.proc.returncode}, "
                                   f"see {self._stdout.name}")
            out = self.host.cmd("ss -ltn")
            if f":{self.SIGNAL_PORT} " in out:
                return
            if "not found" in out:
                time.sleep(1.0)
                return
            time.sleep(0.2)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGINT)  # lets ITGRecv close its log cleanly
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self._stdout:
            self._stdout.close()
            self._stdout = None