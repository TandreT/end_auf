import multiprocessing
import subprocess
import os
import signal
import sys
import time
from typing import Dict

class BotOrchestrator:
    """
    Manages multiple bot processes and their lifecycles.
    Կառավարում է բազմաթիվ բոտերի պրոցեսները և դրանց կյանքի ցիկլը:
    """
    
    def __init__(self):
        self.active_processes: Dict[str, subprocess.Popen] = {}

    def start_bot(self, workspace_name: str):
        """Գործարկում է Workspace-ը որպես առանձին պրոցես:"""
        if workspace_name in self.active_processes:
            if self.active_processes[workspace_name].poll() is None:
                print(f"[!] Bot {workspace_name} is already running.")
                return False
        
        # Գործարկում ենք pipeline_manager.py-ը ճիշտ միջավայրով
        cmd = [sys.executable, "core_engine/pipeline_manager.py", workspace_name]
        env = os.environ.copy()
        env["PYTHONPATH"] = "."
        
        process = subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        
        self.active_processes[workspace_name] = process
        print(f"[+] Started bot process for {workspace_name} (PID: {process.pid})")
        return True

    def stop_bot(self, workspace_name: str):
        """Դադարեցնում է աշխատող բոտի պրոցեսը:"""
        if workspace_name in self.active_processes:
            process = self.active_processes[workspace_name]
            if process.poll() is None:
                # Ուղարկում ենք SIGTERM ազդանշան՝ բարեկամական դադարի համար
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill() # Եթե չի փակվում, ստիպողաբար կանգնեցնում ենք
                
                print(f"[-] Stopped bot process for {workspace_name}")
                del self.active_processes[workspace_name]
                return True
        return False

    def get_status(self, workspace_name: str):
        """Ստուգում է՝ արդյոք բոտը աշխատում է:"""
        if workspace_name in self.active_processes:
            if self.active_processes[workspace_name].poll() is None:
                return "running"
        return "idle"
