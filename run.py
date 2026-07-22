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

    def getSubnetList(self):
        response = self._request("GET", "/vpc/v2/getSubnetList")
        root = ET.fromstring(response.text)
        return [node.text for node in root.findall(".//subnetNo")]
    
    def deleteSubnet(self, max_retries=20, delay=10):
        subnet_nos = self.getSubnetList()
        
        if not subnet_nos:
            print("삭제할 Subnet이 없습니다.")
            return

        print(f"삭제 대상 Subnet 목록: {subnet_nos}")

        for subnet_no in subnet_nos:
            params = {"subnetNo": subnet_no}

            for attempt in range(max_retries):
                try:
                    self._request("GET", "/vpc/v2/deleteSubnet", params)
                    print(f"Subnet [{subnet_no}] 삭제 성공")
                    break
                except requests.exceptions.HTTPError as e:
                    if e.response is not None and e.response.status_code == 400 and attempt < max_retries - 1:
                        print(f"Subnet [{subnet_no}] 연동 해제 대기 중... {delay}초 후 재시도 ({attempt+1}/{max_retries})")
                        time.sleep(delay)
                    else:
                        raise

    def getVpcList(self):
        response = self._request("GET", "/vpc/v2/getVpcList")
        root = ET.fromstring(response.text)
        return [node.text for node in root.findall(".//vpcNo")]
    
    def deleteVpc(self, max_retries=20, delay=10):
        vpc_nos = self.getVpcList()

        if not vpc_nos:
            print("삭제할 VPC가 없습니다.")
            return

        print(f"삭제 대상 Subnet 목록: {vpc_nos}")

        for vpc_no in vpc_nos:
            params = {"vpcNo": vpc_no}

            for attempt in range(max_retries):
                try:
                    self._request("GET", "/vpc/v2/deleteVpc", params)
                    print(f"VPC [{vpc_no}] 삭제 성공")
                    break
                except requests.exceptions.HTTPError as e:
                    if e.response is not None and e.response.status_code == 400 and attempt < max_retries - 1:
                        print(f"VPC [{vpc_no}] 연동 해제 대기 중... {delay}초 후 재시도 ({attempt+1}/{max_retries})")
                        time.sleep(delay)
                    else:
                        raise

    def getAccessControlGroupList(self):
        response = self._request("GET", "/vserver/v2/getAccessControlGroupList")
        root = ET.fromstring(response.text)
        
        custom_acg_nos = []
        for acg in root.findall(".//accessControlGroup"):
            is_default_node = acg.find("isDefault")
            acg_no_node = acg.find("accessControlGroupNo")
            
            if acg_no_node is not None and acg_no_node.text:
                # isDefault 태그가 없거나 값이 "false"인 경우 필터링
                is_default = is_default_node.text.lower() if is_default_node is not None and is_default_node.text else "false"
                if is_default == "false":
                    custom_acg_nos.append(acg_no_node.text)
                    
        return custom_acg_nos
    
    def deleteAccessControlGroup(self, max_retries=20, delay=10):
        vpc_nos = self.getVpcList()
        acg_nos = self.getAccessControlGroupList()

        if not acg_nos or not vpc_nos:
            print("삭제할 커스텀 ACG 또는 대상 VPC가 없습니다.")
            return

        print(f"삭제 대상 ACG 번호 목록: {acg_nos}")
        print(f"대상 VPC 번호 목록: {vpc_nos}")

        for acg_no in acg_nos:
            for vpc_no in vpc_nos:
                params = {
                    "accessControlGroupNo": acg_no,
                    "vpcNo": vpc_no
                }
                
                for attempt in range(max_retries):
                    try:
                        self._request("GET", "/vserver/v2/deleteAccessControlGroup", params)
                        print(f"ACG [{acg_no}] (VPC [{vpc_no}]) 삭제 성공")
                        break
                    except requests.exceptions.HTTPError as e:
                        if e.response is not None and e.response.status_code == 400 and attempt < max_retries - 1:
                            print(f"ACG [{acg_no}] 연동 해제 대기 중... {delay}초 후 재시도 ({attempt+1}/{max_retries})")
                            time.sleep(delay)
                        else:
                            break

    def getNetworkAclList(self):
        response = self._request("GET", "/vpc/v2/getNetworkAclList")
        root = ET.fromstring(response.text)
        
        custom_nacl_nos = []
        for nacl in root.findall(".//networkAcl"):
            is_default_node = nacl.find("isDefault")
            nacl_no_node = nacl.find("networkAclNo")
            
            if nacl_no_node is not None and nacl_no_node.text:
                # isDefault 태그가 없거나 값이 "false"인 커스텀 NACL만 추출
                is_default = is_default_node.text.lower() if is_default_node is not None and is_default_node.text else "false"
                if is_default == "false":
                    custom_nacl_nos.append(nacl_no_node.text)
                    
        return custom_nacl_nos
    
    def deleteNetworkAcl(self, max_retries=20, delay=10):
        nacl_nos = self.getNetworkAclList()

        if not nacl_nos:
            print("삭제할 NACL가 없습니다.")
            return

        print(f"삭제 대상 NACL 목록: {nacl_nos}")

        for nacl_no in nacl_nos:
            params = {"networkAclNo": nacl_no}

            for attempt in range(max_retries):
                try:
                    self._request("GET", "/vpc/v2/deleteNetworkAcl", params)
                    print(f"NACL [{nacl_no}] 삭제 성공")
                    break
                except requests.exceptions.HTTPError as e:
                    if e.response is not None and e.response.status_code == 400 and attempt < max_retries - 1:
                        print(f"NACL [{nacl_no}] 연동 해제 대기 중... {delay}초 후 재시도 ({attempt+1}/{max_retries})")
                        time.sleep(delay)
                    else:
                        raise

# 삭제 우선순위 
# 1. Server
# 2. NACL / ACG / Subnet
# 3. VPC

def main():
    load_dotenv()
    
    access_key = os.getenv("ACCESS_KEY")
    secret_key = os.getenv("SECRET_KEY")
    
    if not access_key or not secret_key:
        raise ValueError("에러: .env 파일에 ACCESS_KEY 또는 SECRET_KEY가 없습니다.")
        
    try:
        client = NcloudVserverClient(access_key, secret_key)
        
        instance_nos = client.get_server_instances()
        print(f"서버 인스턴스 목록: {instance_nos}")
        print("=======================================")

        if instance_nos:
            print("서버 정지 요청 중...")
            client.stop_server_instances(instance_nos)
            print("서버 반납 처리 중...")
            client.terminate_server_instances(instance_nos)
        else:
            print("처리할 서버 인스턴스가 없습니다.")

        print("=======================================")
        print("NACL 정리 중...")
        client.deleteNetworkAcl()

        print("=======================================")
        print("ACG 정리 중...")
        client.deleteAccessControlGroup()

        print("=======================================")
        print("Subnet 정리 중...")
        client.deleteSubnet()

        print("=======================================")
        print("VPC 정리 중...")
        client.deleteVpc()

        print("=======================================")
        print("모든 자원 삭제 완료.")


    except requests.exceptions.RequestException as e:
        print(f"API 요청 실패: {e}")
        if e.response is not None:
            print(f"상세 메시지: {e.response.text}")
    except Exception as e:
        print(f"오류 발생: {e}")

if __name__ == "__main__":
    main()