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
searchScope = {'region': 'USA', 'delay': '1', 'universe': 'TOP500', 'instrumentType': 'EQUITY'}

# 获取fundamental6数据集
fundamental6 = get_datafields(s=sess, searchScope=searchScope, dataset_id='news12')

# 筛选MATRIX类型的数据并查看头部信息
fundamental6 = fundamental6[fundamental6['type']=='MATRIX']
fundamental6.head()

# 获取fundamental6数据集的ID列表
datafields_list_fundamental6 = fundamental6['id'].values

# 显示ID列表
print(datafields_list_fundamental6)

# Alpha模拟代码
import concurrent.futures
from time import sleep
import threading
from queue import Queue

# 创建一个空列表用于存储alpha数据
alpha_list = []

# 创建一个队列来跟踪正在进行的请求
active_requests = Queue(maxsize=3)  # 最多同时处理3个请求

# 创建一个锁用于打印
print_lock = threading.Lock()

# 定义处理单个alpha模拟的函数
def process_alpha(datafield):
    with print_lock:
        print("正在构建Alpha表达式与setting对象")
        alpha_expression = f'ts_backfill(vec_avg({datafield}),504)'
        print(f"处理Alpha表达式: {alpha_expression}")
    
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
    
    # 获取一个槽位（如果已经有3个请求在进行中，这里会阻塞）
    active_requests.put(1)
    
    try:
        # 发送请求到远程服务器
        with print_lock:
            print(f"正在发送Alpha表达式: {alpha_expression}到服务器")
        
        sim_resp = sess.post(
            'https://api.worldquantbrain.com/simulations',
            json=simulation_data
        )
        
        # 获取进度URL
        sim_progress_url = sim_resp.headers['Location']
        with print_lock:
            print(f"进度URL: {sim_progress_url}")
        
        # 等待模拟完成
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
        return simulation_data
    finally:
        # 释放槽位
        active_requests.get()

# 使用线程池执行并发请求
with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
    # 提交所有任务
    future_to_datafield = {executor.submit(process_alpha, datafield): datafield for datafield in datafields_list_fundamental6}
    
    # 收集结果
    for future in concurrent.futures.as_completed(future_to_datafield):
        datafield = future_to_datafield[future]
        try:
            simulation_data = future.result()
            if simulation_data:
                alpha_list.append(simulation_data)
        except Exception as exc:
            print(f'{datafield} 生成了异常: {exc}')

print(f"总共模拟了 {len(alpha_list)} 个Alpha表达式")