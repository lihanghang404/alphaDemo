import requests
import json
from os.path import expanduser
from requests.auth import HTTPBasicAuth

# Load credentials from file
with open(expanduser('brain_credentials.txt')) as f:
    credentials = json.load(f)

# Extract username and password
username, password = credentials  # 例如 ['email@example.com', 'yourpassword']

# Create a session object
sess = requests.Session()

# Set up basic authentication
sess.auth = HTTPBasicAuth(username, password)

# Send a POST request to the API for authentication
url = 'https://api.worldquantbrain.com/authentication'
response = sess.post(url)

# Print response status and content
print(response.status_code)
print(response.json())

from time import sleep

simulation_data = {
    'type': 'REGULAR',
    'settings': {
            'instrumentType': 'EQUITY',
            'region': 'USA',
            'universe': 'TOP500',
            'delay': 1,
            'decay': 0,
            'neutralization': 'INDUSTRY',
            'truncation': 0.08,
            'pasteurization': 'ON',
            'unitHandling': 'VERIFY',
            'nanHandling': 'OFF',
            'language': 'FASTEXPR',
            'visualization': False,
        },
    'regular': 'ts_backfill(vec_avg(nws12_prez_4s),504)'  # 表达式
}

from time import sleep

sim_resp = sess.post(
    'https://api.worldquantbrain.com/simulations',
    json=simulation_data
)

sim_progress_url = sim_resp.headers['Location']

print(sim_progress_url)

while True:
    sim_progress_resp = sess.get(sim_progress_url)
    retry_after_sec = float(sim_progress_resp.headers.get("Retry-After", 0))

    # 检查响应是不是 JSON
    if "application/json" in sim_progress_resp.headers.get("Content-Type", ""):
        resp_data = sim_progress_resp.json()
    else:
        resp_data = {"raw_text": sim_progress_resp.text}

    print(resp_data)  # 打印调试

    if retry_after_sec == 0:  # simulation done!
        break
    sleep(retry_after_sec)

# 最后结果检查
if isinstance(resp_data, dict) and "alpha" in resp_data:
    alpha_id = resp_data["alpha"]
    print("Alpha ID:", alpha_id)
else:
    print("Simulation failed or not finished, response:", resp_data)
