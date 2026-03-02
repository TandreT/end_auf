import re

file_path = r"C:\Users\andre\Desktop\end_auf\thepress_bot\scraper.py"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# Add theguardian.com to the paywall_domains list if it's not already there
if '"theguardian.com"' not in content:
    content = content.replace(
        '"theatlantic.com"', 
        '"theatlantic.com", "theguardian.com"'
    )
    
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(content)
    print("The Guardian successfully added to the blacklist!")
else:
    print("The Guardian is already in the blacklist.")