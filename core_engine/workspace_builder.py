import os
import shutil
import sqlite3
import random
import json
from datetime import datetime
from browserforge.fingerprints import FingerprintGenerator
from core_engine.db_manager import WorkspaceDB

class WorkspaceBuilder:
    """
    Enterprise-grade Workspace Provisioning System.
    Ստեղծում է լիովին մեկուսացված և կոնֆիգուրացված աշխատանքային տիրույթ:
    """
    
    def __init__(self, root_dir: str = "."):
        self.root_dir = root_dir
        self.workspaces_root = os.path.join(root_dir, "workspaces")
        os.makedirs(self.workspaces_root, exist_ok=True)

    def _generate_identity(self) -> dict:
        """
        Գեներացնում է իրատեսական բրաուզերային ինքնություն:
        """
        print("[*] Seeding unique browser identity...")
        fp_gen = FingerprintGenerator()
        fp = fp_gen.generate()
        
        return {
            "user_agent": fp.navigator.userAgent,
            "screen_res": f"{fp.screen.width}x{fp.screen.height}",
            "language": fp.navigator.language,
            "canvas_seed": random.randint(100000, 999999),
            "webgl_vendor": fp.videoCard.vendor if hasattr(fp, 'videoCard') else "Google Inc. (Apple)",
            "webgl_renderer": fp.videoCard.renderer if hasattr(fp, 'videoCard') else "ANGLE (Apple, ANGLE Metal Renderer: Apple M3)",
            "audio_delta": random.uniform(0.0001, 0.005),
            "timezone": "UTC", # Կփոխվի Proxy-ի միջոցով
            "location": "0,0",  # Կփոխվի Proxy-ի միջոցով
            "webrtc_mode": "block"
        }

    def create(self, name: str, proxy: str = None) -> str:
        """
        Ստեղծում է նոր Workspace բոլոր անհրաժեշտ ֆայլերով և բազաներով:
        """
        workspace_path = os.path.join(self.workspaces_root, name)
        
        if os.path.exists(workspace_path):
            print(f"[!] Workspace '{name}' already exists. Skipping creation.")
            return workspace_path

        print(f"\n--- Provisioning New Workspace: {name} ---")

        # 1. Scaffolding (Folders)
        folders = [
            os.path.join(workspace_path, "data"),
            os.path.join(workspace_path, "logs"),
            os.path.join(workspace_path, "browser_profile")
        ]
        for folder in folders:
            os.makedirs(folder, exist_ok=True)
            print(f"[+] Created: {folder}")

        # 2. Database Initialization
        # Օգտագործում ենք մեր նախապես գրված DB Manager-ը
        db = WorkspaceDB(name, root_dir=self.root_dir)
        print("[+] SQLite 3 database initialized with WAL mode.")

        # 3. Fingerprint Seeding
        identity = self._generate_identity()
        if proxy:
            identity["proxy"] = proxy
        db.save_fingerprint(identity)
        print("[+] Unique browser fingerprint injected into DB.")

        # 4. Default Configuration Injection (Settings Table)
        # Ավելացնում ենք Settings աղյուսակը (եթե չկա) և լցնում տվյալները
        self._setup_initial_configs(db, name, proxy)
        print("[+] Initial configurations and AI prompts injected.")

        # 5. Final Audit Log
        db.add_log("INFO", "PROVISIONING", f"Workspace '{name}' fully provisioned and ready for automation.")
        
        print(f"\n[SUCCESS] Workspace '{name}' is ready for deployment.")
        return workspace_path

    def _setup_initial_configs(self, db, name, proxy):
        """
        Ներարկում է լռելյայն կարգավորումները և պրոմպտները բազայի մեջ:
        """
        # Settings (կարող են փոփոխվել Control Panel-ից)
        configs = {
            "site_url": f"https://{name}.com",
            "proxy": proxy if proxy else "",
            "headless_mode": "True",
            "run_interval_minutes": "30",
            "wp_username": "admin",
            "wp_password": "",
            "status": "active"
        }
        
        # Պրոմպտներ
        prompts = {
            "rewrite_instruction": "Rewrite the following news article to be unique, engaging, and SEO-optimized while maintaining factual accuracy.",
            "seo_tags_instruction": "Generate 5-7 highly relevant SEO tags for this article.",
            "fact_check_instruction": "Compare the original and rewritten text to ensure no facts were invented or altered."
        }

        # Բացում ենք միացումը և ստեղծում settings աղյուսակը (առանձին տրանզակցիայով)
        with db._get_connection() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
            for k, v in configs.items():
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v))
            conn.commit()
            
        # Պրոմպտների համար օգտագործում ենք db_manager-ի ներկառուցված set_prompt մեթոդը
        for k, v in prompts.items():
            db.set_prompt(k, v)


# --- CLI Entry Point ---
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python workspace_builder.py <name> [proxy_url]")
        sys.exit(1)
        
    name = sys.argv[1]
    proxy = sys.argv[2] if len(sys.argv) > 2 else None
    
    builder = WorkspaceBuilder()
    builder.create(name, proxy)
