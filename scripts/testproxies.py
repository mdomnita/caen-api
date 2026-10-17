import requests
from proxies import proxy_list, get_requests_proxy

import requests
import time

proxy = get_requests_proxy(proxy_list[0])

for i in range(15):
    with requests.Session() as session:
        session.trust_env = False

        response = session.get(
            "https://api.ipify.org?format=json",
            proxies=proxy,
            timeout=15,
            headers={"Connection": "close"}
        )

        response.raise_for_status()
        print(i, response.json())

    time.sleep(1)