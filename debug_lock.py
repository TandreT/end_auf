import os
import sqlite3
import psutil
import time
import shutil
import gc

def find_lockers(path):
    lockers = []
    for proc in psutil.process_iter(['pid', 'name', 'open_files']):
        try:
            for f in proc.info['open_files'] or []:
                if path in f.path:
                    lockers.append(proc.info)
        except: pass
    return lockers

def test_deletion_flow(instance_name):
    print(f"--- Testing deletion for {instance_name} ---")
    base_dir = r"C:\Users\andre\Desktop\end_auf"
    db_path = os.path.join(base_dir, "instances", instance_name, "data", "state.db")
    
    if not os.path.exists(db_path):
        print(f"Error: {db_path} not found.")
        return

    # 1. Check who is locking it now
    print(f"Checking lockers for {db_path}...")
    lockers = find_lockers(db_path)
    if lockers:
        print(f"Found lockers: {lockers}")
    else:
        print("No process-level lockers found (might be internal Python handles).")

    # 2. Try to close internal handles via GC
    print("Forcing GC...")
    gc.collect()
    
    # 3. Attempt rename
    trash_path = db_path + ".trash"
    try:
        os.rename(db_path, trash_path)
        print("Rename successful!")
        os.remove(trash_path)
        print("Delete successful!")
    except Exception as e:
        print(f"Operation failed: {e}")
        
        # If it failed, let's see why psutil might have missed it
        print("Attempting to identify if CURRENT process is locking it...")
        # We'll try to list all sqlite connections in this process if possible
        # but in a script it's unlikely. This is for app.py context.

if __name__ == "__main__":
    test_deletion_flow("site_usa")
