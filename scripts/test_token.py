import os
import requests
from dotenv import load_dotenv

load_dotenv()
token = os.getenv("GITHUB_TOKEN")

headers = {"Authorization": f"token {token}"}
response = requests.get("https://api.github.com/rate_limit", headers=headers)
data = response.json()

print("Authenticated as token:", "yes" if token else "no")
print("Requests per hour limit:", data["rate"]["limit"])
print("Remaining:", data["rate"]["remaining"])