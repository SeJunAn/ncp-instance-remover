import os
import hashlib
import hmac
import base64
import time
import requests
import xml.etree.ElementTree as ET
from urllib.parse import urlencode
from dotenv import load_dotenv

class NcloudVserverClient:
    BASE_URL = "https://ncloud.apigw.ntruss.com"

    def __init__(self, access_key, secret_key):
        self.access_key = access_key
        self.secret_key = secret_key

    def _make_signature(self, method, uri, timestamp):
        message = f"{method} {uri}\n{timestamp}\n{self.access_key}"
        signature = hmac.new(
            self.secret_key.encode('utf-8'),
            message.encode('utf-8'),
            digestmod=hashlib.sha256
        ).digest()
        
        return base64.b64encode(signature).decode('utf-8')

    def _request(self, method, uri, params=None):
        if params:
            query_string = urlencode(sorted(params.items()))
            uri = f"{uri}?{query_string}"
            
        timestamp = str(int(time.time() * 1000))
        headers = {
            "x-ncp-apigw-timestamp": timestamp,
            "x-ncp-iam-access-key": self.access_key,
            "x-ncp-apigw-signature-v2": self._make_signature(method, uri, timestamp)
        }
        
        url = f"{self.BASE_URL}{uri}"
        response = requests.request(method, url, headers=headers)
        
        response.raise_for_status() 
        return response

    def get_server_instances(self):
        response = self._request("GET", "/vserver/v2/getServerInstanceList")
        root = ET.fromstring(response.text)
        return [node.text for node in root.findall(".//serverInstanceNo")]

    def terminate_server_instances(self, instance_nos, max_retries=15, delay=10):
        if not instance_nos:
            return None
            
        params = {f"serverInstanceNoList.{i+1}": no for i, no in enumerate(instance_nos)}
        
        # 인스턴스 정지 중 충돌 발생 시 동적 재시도 로직
        for attempt in range(max_retries):
            try:
                return self._request("GET", "/vserver/v2/terminateServerInstances", params)
            except requests.exceptions.HTTPError as e:
                # 상태 충돌 (보통 400 에러) 발생 시 대기 후 재시도
                if e.response.status_code == 400 and attempt < max_retries - 1:
                    print(f"인스턴스 상태 변경 중입니다. {delay}초 후 재시도합니다... ({attempt+1}/{max_retries})")
                    time.sleep(delay)
                else:
                    raise  # 재시도 횟수 초과 또는 다른 종류의 에러 시 예외 발생


def main():
    load_dotenv()
    
    access_key = os.getenv("ACCESS_KEY")
    secret_key = os.getenv("SECRET_KEY")
    
    if not access_key or not secret_key:
        raise ValueError("에러: .env 파일에 ACCESS_KEY 또는 SECRET_KEY가 없습니다.")
    
    try:
        client = NcloudVserverClient(access_key, secret_key)
        
        instance_nos = client.get_server_instances()
        print(f"서버 인스턴스 번호 목록: {instance_nos}")

        if instance_nos:
            client.terminate_server_instances(instance_nos)
            print("모든 인스턴스 반납 요청이 완료되었습니다.")
        else:
            print("반납할 인스턴스가 없습니다.")

    except requests.exceptions.RequestException as e:
        print(f"API 요청 실패: {e}")
        if e.response is not None:
            print(f"상세 메시지: {e.response.text}")
    except Exception as e:
        print(f"오류 발생: {e}")


if __name__ == "__main__":
    main()