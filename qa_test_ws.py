import httpx
import time
import os

BASE_URL = "http://127.0.0.1:5000"
WS_NAME = "test_qa_workspace"

def run_test():
    print(f"1. Creating workspace: {WS_NAME}...")
    with httpx.Client() as client:
        # Create
        res = client.post(f"{BASE_URL}/api/instances/create", json={"name": WS_NAME})
        print(f"   Response: {res.status_code} - {res.text}")
        
        if res.status_code != 200: return

        # Verify folder exists
        ws_path = os.path.join(r"C:\Users\andre\Desktop\end_auf\instances", WS_NAME)
        if os.path.exists(ws_path):
            print(f"   SUCCESS: Folder created at {ws_path}")
        else:
            print("   ERROR: Folder not found!")
            return

        # 2. Access it to create a lock (simulate active use)
        print(f"2. Simulating active use (fetching queue)...")
        res = client.get(f"{BASE_URL}/api/queue?instance={WS_NAME}")
        print(f"   Response: {res.status_code}")

        # 3. Delete it
        print(f"3. Deleting workspace: {WS_NAME}...")
        res = client.post(f"{BASE_URL}/api/instances/delete", json={"name": WS_NAME})
        print(f"   Response: {res.status_code} - {res.text}")

        if res.status_code == 200:
            print("4. Waiting for Terminal Janitor to finish (5 seconds)...")
            time.sleep(5)
            
            if not os.path.exists(ws_path):
                print("   FINAL RESULT: Workspace DELETED SUCCESSFULLY! No WinError 32.")
            else:
                print("   FINAL RESULT: Folder still exists (Janitor might be slow or failed).")
        else:
            print("   ERROR: Delete API failed!")

if __name__ == "__main__":
    run_test()
