import os
from googleapiclient.discovery import build
from google.oauth2 import service_account

# Load credentials
SERVICE_ACCOUNT_FILE = 'service_account.json'
SCOPES = ['https://www.googleapis.com/auth/cloud-platform']

try:
    creds = service_account.Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE, scopes=SCOPES)
    
    # Check Service Usage
    service = build('serviceusage', 'v1', credentials=creds)
    project_id = creds.project_id
    
    apis_to_check = [
        'aiplatform.googleapis.com',
        'storage-api.googleapis.com',
        'drive.googleapis.com',
        'run.googleapis.com'
    ]
    
    print(f"Checking APIs for project: {project_id}...\n")
    
    for api in apis_to_check:
        name = f'projects/{project_id}/services/{api}'
        try:
            response = service.services().get(name=name).execute()
            state = response.get('state')
            print(f"[{'OK' if state == 'ENABLED' else 'XX'}] {api}: {state}")
        except Exception as e:
            print(f"[??] {api}: Error - {e}")

except Exception as e:
    print(f"Critical Error: {e}")
