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

    # 1. 인스턴스 정지 요청 추가
    def stop_server_instances(self, instance_nos):
        if not instance_nos:
            return None
        params = {f"serverInstanceNoList.{i+1}": no for i, no in enumerate(instance_nos)}
        return self._request("GET", "/vserver/v2/stopServerInstances", params)

    # 2. 정지 중일 때 발생하는 에러를 캐치하여 동적으로 대기 후 삭제
    def terminate_server_instances(self, instance_nos, max_retries=20, delay=15):
        if not instance_nos:
            return None
            
        params = {f"serverInstanceNoList.{i+1}": no for i, no in enumerate(instance_nos)}
        
        for attempt in range(max_retries):
            try:
                return self._request("GET", "/vserver/v2/terminateServerInstances", params)
            except requests.exceptions.HTTPError as e:
                # 상태 충돌 (정지 중) 발생 시 대기 후 재시도
                if e.response.status_code == 400 and attempt < max_retries - 1:
                    print(f"서버가 아직 정지 중입니다. {delay}초 후 반납을 재시도합니다... ({attempt+1}/{max_retries})")
                    time.sleep(delay)
                else:
                    raise 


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
            # 1. 먼저 서버 정지 요청
            print("서버 정지 요청을 전송합니다...")
            client.stop_server_instances(instance_nos)
            
            # 2. 삭제(반납) 요청 (정지 완료될 때까지 내부적으로 재시도함)
            client.terminate_server_instances(instance_nos)
            print("모든 인스턴스 반납 요청이 완료되었습니다.")
        else:
            print("처리할 인스턴스가 없습니다.")

    except requests.exceptions.RequestException as e:
        print(f"API 요청 실패: {e}")
        if e.response is not None:
            print(f"상세 메시지: {e.response.text}")
    except Exception as e:
        print(f"오류 발생: {e}")

if __name__ == "__main__":
    main()