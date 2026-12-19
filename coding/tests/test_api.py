
import requests

url = "http://127.0.0.1:5000/api/v1/encounters"

data = {
    "patient_ref": "P001",
    "setting": "inpatient",
    "admit_date": "2026-12-15",
    "discharge_date": "2026-12-16",
    "dos": "2026-12-15",
    "payer": "Insurance",
    "notes": [
        {
            "author_role": "physician",
            "text": "Patient admitted with pneumonia."
        }
    ]
}

response = requests.post(url, json=data)

print("Status Code:", response.status_code)
print("Response:", response.json())

import requests

enc_id = "bd10b9f1-a82a-4c9b-a480-f330fabfb495"

url = f"http://127.0.0.1:5000/api/v1/encounters/{enc_id}/suggest"

response = requests.post(url)

print("Status Code:", response.status_code)
print("Response:", response.json())

import requests

url = "http://127.0.0.1:5000/api/v1/worklist?status=pending"

response = requests.get(url)

print("Status Code:", response.status_code)
print("Response:", response.json())

import requests

sugg_id = "6dd184e4-d481-4bc1-b380-d429a4aaf36d"

url = f"http://127.0.0.1:5000/api/v1/suggestions/{sugg_id}/decision"

data = {
    "decision": "accept",
    "coder_id": "C001"
}

response = requests.post(url, json=data)

print("Status Code:", response.status_code)
print("Response:", response.json())

import requests

enc_id = "5da07394-dc5a-4914-9cf2-5652effde444"

url = f"http://127.0.0.1:5000/api/v1/encounters/{enc_id}/queries"

data = {
    "question": "Can you clarify the type of pneumonia?",
    "options": [
        "Bacterial pneumonia",
        "Viral pneumonia",
        "Other"
    ]
}

response = requests.post(url, json=data)

print("Status Code:", response.status_code)
print("Response:", response.json())


import requests

query_id = "e13eaa2f-d53a-4a91-852f-67409e371566"

url = f"http://127.0.0.1:5000/api/v1/queries/{query_id}/response"

data = {
    "response": "Bacterial pneumonia",
    "clinician_id": "C001"
}

response = requests.post(url, json=data)

print("Status Code:", response.status_code)
print("Response:", response.json())

import requests

enc_id = "5da07394-dc5a-4914-9cf2-5652effde444"

url = f"http://127.0.0.1:5000/api/v1/encounters/{enc_id}/finalise"

data = {
    "codes": [
        {
            "code": "J189",
            "type": "dx",
            "poa": "Y"
        }
    ]
}

response = requests.post(url, json=data)

print("Status Code:", response.status_code)
print("Response:", response.json())