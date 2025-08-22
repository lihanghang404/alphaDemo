import requests
import json
from os.path import expanduser
from requests.auth import HTTPBasicAuth

# Load credentials from file
with open(expanduser('brain_credentials.txt')) as f:
    credentials = json.load(f)

# Extract username and password
username, password = credentials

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

import pandas as pd


def get_datafields(
        s,
        searchScope,
        dataset_id: str = "",
        search: str = ""
):
    instrument_type = searchScope['instrumentType']
    region = searchScope['region']
    delay = searchScope['delay']
    universe = searchScope['universe']

    if len(search) == 0:
        url_template = "https://api.worldquantbrain.com/data-fields?" + \
                       f"&instrumentType={instrument_type}" + \
                       f"&region={region}&delay={str(delay)}&universe={universe}&dataset.id={dataset_id}&limit=50" + \
                       "&offset={x}"
        count = s.get(url_template.format(x=0)).json()['count']
    else:
        url_template = "https://api.worldquantbrain.com/data-fields?" + \
                       f"&instrumentType={instrument_type}" + \
                       f"&region={region}&delay={str(delay)}&universe={universe}&limit=50" + \
                       f"&search={search}" + \
                       "&offset={x}"
        count = 100

    datafields_list = []
    for x in range(0, count, 50):
        datafields = s.get(url_template.format(x=x))
        datafields_list.append(datafields.json()['results'])
    datafields_list_flat = [item for sublist in datafields_list for item in sublist]

    datafields_df = pd.DataFrame(datafields_list_flat)
    return datafields_df

# 定义搜索范围参数
searchScope = {'region': 'USA', 'delay': '1', 'universe': 'TOP3000', 'instrumentType': 'EQUITY'}

# 获取fundamental6数据集
fundamental6 = get_datafields(s=sess, searchScope=searchScope, dataset_id='analyst4', search='rd')

# 筛选MATRIX类型的数据并查看头部信息
fundamental6 = fundamental6[fundamental6['type']=='MATRIX']
fundamental6.head()

# 获取fundamental6数据集的ID列表
datafields_list_fundamental6 = fundamental6['id'].values

# 显示ID列表
print(datafields_list_fundamental6)

import concurrent.futures
import threading
from queue import Queue
from time import sleep

# 存放所有要跑的alpha表达式
alpha_tasks = Queue()
alpha_list = []
print_lock = threading.Lock()

# Step 1: 构建表达式阶段（一次性）
for datafield in datafields_list_fundamental6:
    alpha_expression = f'group_rank(sign({datafield} - ts_delay({datafield}, 1)) * sqrt(abs({datafield} - ts_delay({datafield}, 1))) / (adv20 + 0.001),subindustry)'
    with print_lock:
        print(f"构建完成: {alpha_expression}")
    alpha_tasks.put((datafield, alpha_expression))


# Step 2: 执行阶段（最多3个worker并行跑请求）
def run_simulation():
    while not alpha_tasks.empty():
        try:
            datafield, alpha_expression = alpha_tasks.get_nowait()
        except:
            break

        simulation_data = {
            'type': 'REGULAR',
            'settings': {
                'instrumentType': 'EQUITY',
                'region': 'USA',
                'universe': 'TOP3000',
                'delay': 1,
                'decay': 0,
                'neutralization': 'INDUSTRY',
                'truncation': 0.08,
                'pasteurization': 'ON',
                'unitHandling': 'VERIFY',
                'nanHandling': 'ON',
                'language': 'FASTEXPR',
                'visualization': False,
            },
            'regular': alpha_expression
        }

        # 发送请求
        with print_lock:
            print(f"[{datafield}] 发送Alpha到服务器...")
        sim_resp = sess.post('https://api.worldquantbrain.com/simulations', json=simulation_data)
        print(sim_resp.headers['Location'])
        if "Location" not in sim_resp.headers:
            with print_lock:
                print(f"[{datafield}] 请求失败: {sim_resp.text}")
            continue

        sim_progress_url = sim_resp.headers["Location"]

        # 轮询进度
        while True:
            sim_progress_resp = sess.get(sim_progress_url)
            retry_after_sec = float(sim_progress_resp.headers.get("Retry-After", 0))

            if "application/json" in sim_progress_resp.headers.get("Content-Type", ""):
                resp_data = sim_progress_resp.json()
            else:
                resp_data = {"raw_text": sim_progress_resp.text}

            with print_lock:
                print(f"[{datafield}] progress={resp_data.get('progress', '?')}")

            if retry_after_sec == 0:  # done
                break
            sleep(retry_after_sec)

        if isinstance(resp_data, dict) and "alpha" in resp_data:
            with print_lock:
                print(f"[{datafield}] 完成! Alpha ID: {resp_data['alpha']}")
            alpha_list.append(simulation_data)
        else:
            with print_lock:
                print(f"[{datafield}] Simulation未完成: {resp_data}")


# Step 3: 启动3个worker并行执行
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
    futures = [executor.submit(run_simulation) for _ in range(3)]
    concurrent.futures.wait(futures)

print(f"总共模拟了 {len(alpha_list)} 个Alpha表达式")
