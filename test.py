import sys
import os
import hashlib
import hmac
import base64
import requests
from dotenv import load_dotenv
import time
from urllib.parse import urlencode

def make_signature(access_key, secret_key, method, uri, timestamp):
    secret_key_bytes = bytes(secret_key, 'UTF-8')

    message = method + " " + uri + "\n" + timestamp + "\n" + access_key
    message_bytes = bytes(message, 'UTF-8')
    
    signing_key = base64.b64encode(
        hmac.new(secret_key_bytes, message_bytes, digestmod=hashlib.sha256).digest()
    ).decode('utf-8') 
    
    return signing_key


def getVpcList(BASE_URL, access_key, secret_key):
    method = "GET"
    base_uri = "/vpc/v2/getVpcList"
    
    params = {
        "regionCode": "KR",
        "vpcStatusCode": "RUN",
        "responseFormatType": "json"
    }
    
    query_string = urlencode(sorted(params.items()))
    
    sig_uri = f"{base_uri}?{query_string}" if query_string else base_uri
    
    timestamp = str(int(time.time() * 1000))
    
    signature = make_signature(access_key, secret_key, method, sig_uri, timestamp)
    
    headers = {
        "x-ncp-apigw-timestamp": timestamp,
        "x-ncp-iam-access-key": access_key,
        "x-ncp-apigw-signature-v2": signature
    }
    
    full_url = BASE_URL + sig_uri

    response = requests.get(full_url, headers=headers)
    
    return response

def deleteVpc(BASE_URL, access_key, secret_key, vpc_id):
    method = "GET"
    base_uri = "/vpc/v2/deleteVpc"
    
    parms = {
        "vpcNo": vpc_id
    }

    query_string = urlencode(sorted(parms.items()))

    sig_uri = f"{base_uri}?{query_string}" if query_string else base_uri

    timestamp = str(int(time.time() * 1000))

    signature = make_signature(access_key, secret_key, method, sig_uri, timestamp)

    headers = {
        "x-ncp-apigw-timestamp": timestamp,
        "x-ncp-iam-access-key": access_key,
        "x-ncp-apigw-signature-v2": signature
    }

    full_url = BASE_URL + sig_uri

    response = requests.get(full_url, headers=headers)

    return response

def main():
    load_dotenv()
    
    BASE_URL = "https://ncloud.apigw.ntruss.com"
    
    access_key = os.getenv("ACCESS_KEY")
    secret_key = os.getenv("SECRET_KEY")
    
    if not access_key or not secret_key:
        print("에러: .env 파일에 ACCESS_KEY 또는 SECRET_KEY가 없습니다.")
        return

    print("NCP VPC 리스트 조회 요청 중...")
    response = getVpcList(BASE_URL, access_key, secret_key)
    
    print("HTTP 응답 코드:", response.status_code)
    try:
        print("응답 데이터:\n", response.json())
    except Exception:
        print("JSON 변환 실패. 응답 텍스트:\n", response.text)

    print("===============================================")

    data = response.json()
    vpc_list = data.get("getVpcListResponse", {}).get("vpcList", [])

    if vpc_list:
        vpc_no = vpc_list[0].get("vpcNo")
        print(f"찾은 VPC 번호: {vpc_no}")
    else:
        print("VPC 목록이 비어있습니다.")

    delete_response = deleteVpc(BASE_URL, access_key, secret_key, vpc_no)

    print("===============================================")

    print("NCP VPC 리스트 조회 요청 중...")
    response = getVpcList(BASE_URL, access_key, secret_key)
    
    print("HTTP 응답 코드:", response.status_code)
    try:
        print("응답 데이터:\n", response.json())
    except Exception:
        print("JSON 변환 실패. 응답 텍스트:\n", response.text)

    print("===============================================")

if __name__ == "__main__":
    main()