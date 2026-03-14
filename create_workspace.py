import os
import random
import json
from browserforge.fingerprints import FingerprintGenerator
from core_engine.db_manager import WorkspaceDB

def generate_advanced_fingerprint():
    """
    Գեներացնում է լիովին համադրելի բրաուզերային մատնահետք browserforge-ի միջոցով:
    """
    print("[*] Generating realistic fingerprint using browserforge...")
    fp_gen = FingerprintGenerator()
    fp = fp_gen.generate()
    
    # Browserforge-ի տվյալները բերում ենք մեր աղյուսակի տեսքին
    fingerprint_data = {
        "user_agent": fp.navigator.userAgent,
        "screen_res": f"{fp.screen.width}x{fp.screen.height}",
        "timezone": "America/New_York", # Կարող է լինել դինամիկ
        "location": "40.7128,-74.0060",
        "language": fp.navigator.language,
        "canvas_seed": random.randint(100, 999999),
        "webgl_vendor": fp.videoCard.vendor if hasattr(fp, 'videoCard') else "Google Inc. (NVIDIA)",
        "webgl_renderer": fp.videoCard.renderer if hasattr(fp, 'videoCard') else "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11)",
        "audio_delta": random.uniform(0.0001, 0.01),
        "webrtc_mode": "block"
    }
    
    return fingerprint_data

def init_workspace(name: str):
    print(f"\n--- Initializing Workspace: {name} ---")
    
    # 1. Ստեղծում ենք SQLite բազան (եթե չկա)
    db = WorkspaceDB(name, root_dir=".")
    
    # 2. Գեներացնում ենք բնութագրերը (Dictionary)
    fp_dict = generate_advanced_fingerprint()
    
    # 3. INSERT անել բառարանը SQLite բազայի մեջ
    # ՈՒՇԱԴՐՈՒԹՅՈՒՆ: db_manager-ի save_fingerprint-ը արդեն ավտոմատ մշակում է բառարանի բանալիները
    db.save_fingerprint(fp_dict)
    
    # 4. Լրացուցիչ տվյալներ (Prompt-ներ)
    db.set_prompt("rewrite_style", "Professional News Agency")
    db.set_prompt("system_instruction", "Rewrite the following text into a high-quality news article. Ensure logical consistency and SEO optimization.")
    
    # 5. Գրանցում ենք լոգը
    db.add_log("INFO", "WORKSPACE_SETUP", f"Workspace created with browserforge fingerprint: {fp_dict['user_agent'][:50]}...")
    
    print(f"\n[SUCCESS] Workspace '{name}' created with realistic fingerprinting!")
    print(f"[LOG] Fingerprint: {json.dumps(fp_dict, indent=2)}")

if __name__ == "__main__":
    import sys
    workspace_name = sys.argv[1] if len(sys.argv) > 1 else input("Enter Workspace Name: ").strip()
    if workspace_name:
        init_workspace(workspace_name)
    else:
        print("[ERROR] Name cannot be empty.")
