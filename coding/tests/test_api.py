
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
