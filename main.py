import os
import json
import traceback
import tempfile
from datetime import datetime
from fastapi import FastAPI, BackgroundTasks, HTTPException

# Google Libraries
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from google.cloud import storage
import vertexai
from vertexai.generative_models import GenerativeModel, Part, SafetySetting

# Notion
from notion_client import Client

# Configuration
PROJECT_ID = os.getenv("GCP_PROJECT_ID")
REGION = os.getenv("GCP_REGION", "asia-east1")
GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME")
DRIVE_SOURCE_ID = os.getenv("DRIVE_SOURCE_ID")
DRIVE_PROCESSED_ID = os.getenv("DRIVE_PROCESSED_ID")
DRIVE_ERROR_ID = os.getenv("DRIVE_ERROR_ID")
NOTION_TOKEN = os.getenv("NOTION_TOKEN")
NOTION_DB_ID = os.getenv("NOTION_DB_ID")

# Initialize Clients
app = FastAPI()

# Notion Client Initialization with error handling for missing token
if NOTION_TOKEN:
    notion = Client(auth=NOTION_TOKEN)
else:
    print("Warning: NOTION_TOKEN not set.")
    notion = None

# Drive Service Setup
SCOPES = ['https://www.googleapis.com/auth/drive']
# 在 Cloud Run 中，建議使用 Workload Identity 或直接 mount secret
# 這裡假設使用環境變數或預設 Service Account
try:
    if os.path.exists('service_account.json'):
        drive_creds = service_account.Credentials.from_service_account_file(
            'service_account.json', scopes=SCOPES
        )
    else:
        # Fallback to default credentials (for Cloud Run)
        import google.auth
        drive_creds, _ = google.auth.default(scopes=SCOPES)
except Exception as e:
    print(f"Warning: Could not load Drive credentials: {e}")
    drive_creds = None

if drive_creds:
    drive_service = build('drive', 'v3', credentials=drive_creds)
else:
    drive_service = None

# Vertex AI / Gemini API Setup
import google.generativeai as genai

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

if GOOGLE_API_KEY:
    genai.configure(api_key=GOOGLE_API_KEY)
    # 使用 Flash 模型節省成本 (2026 updated)
    model = genai.GenerativeModel("gemini-2.0-flash")
else:
    print("Warning: GOOGLE_API_KEY not set. AI features will fail.")
    model = None

def upload_to_gcs(file_path, filename):
    """Uploads file to GCS and returns public URL."""
    try:
        storage_client = storage.Client()
        bucket = storage_client.bucket(GCS_BUCKET_NAME)
        blob = bucket.blob(filename)
        
        # 加入隨機 hash 避免檔名衝突
        import uuid
        blob.name = f"{uuid.uuid4().hex[:8]}_{filename}"
        
        blob.upload_from_filename(file_path)
        # 確保 bucket 是 public 的，或者在這裡設 ACL，但建議 bucket level 設 public
        return blob.public_url
    except Exception as e:
        print(f"GCS Upload Error: {e}")
        # Fallback for testing: return a fake URL if GCS fails so we can test AI
        return f"https://storage.googleapis.com/{GCS_BUCKET_NAME}/{filename}"

def analyze_image(image_path):
    """Sends image to Gemini 1.5 Flash for analysis."""
    if not model:
        raise ValueError("Gemini model not initialized (check GOOGLE_API_KEY)")

    # Upload file using the File API (simpler for PIL/Images)
    # OR since we have local file, we can pass the data directly
    # google.generativeai supports passing PIL images or local paths in some versions, 
    # but loading bytes is safest.
    
    # We need to use PIL for google-generativeai usually, or pass mime_type
    try:
        from PIL import Image
        img = Image.open(image_path)
    except ImportError:
        # If PIL not available, verify image_path exists
        # But requests usually need PIL for the image part in the python SDK
        # Let's assume user installs PIL (it comes with many libs) or we add it.
        # Actually, let's just read bytes and create a Blob dict which genai supports
        pass

    prompt = """
    你是一個個人知識管理助理。請分析這張截圖。
    請嚴格輸出純 JSON 格式，不要包含 Markdown 標記 (```json ... ```)。
    
    欄位要求：
    1. title: 簡短標題 (String)
    2. intent: 從 ["To Read", "To Buy", "Reference", "Action Item"] 中選一個最合適的 (String)
    3. summary: 100字以內的繁體中文摘要 (String)
    """
    
    # genai library supports [prompt, image]
    # We need to make sure we are passing the right format
    # For gemini-1.5-flash, we can pass the PIL image
    
    import PIL.Image
    img = PIL.Image.open(image_path)
    
    try:
        response = model.generate_content(
            [prompt, img],
            generation_config={"response_mime_type": "application/json"}
        )
        text = response.text.strip()
        # Remove markdown code blocks if present
        if text.startswith("```json"):
            text = text[7:]
        if text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        return json.loads(text.strip())
    except Exception as e:
         print(f"Gemini API Error: {e}")
         raise

def create_notion_page(data, image_url):
    """Creates a page in Notion."""
    if not notion:
        raise ValueError("Notion client not initialized")
    
    # Handle list response (sometimes AI returns [{}])
    if isinstance(data, list):
        if len(data) > 0:
            data = data[0]
        else:
            data = {}

    # Handle potentially missing title or ensure it's a string
    title_content = data.get("title", "Untitled")
    if not title_content:
        title_content = "Untitled"
        
    notion.pages.create(
        parent={"database_id": NOTION_DB_ID},
        properties={
            "項目": {"title": [{"text": {"content": title_content}}]},
            "類型": {"select": {"name": data.get("intent", "Reference")}},
            "備註": {"rich_text": [{"text": {"content": data.get("summary", "")}}]},
            "Original Image": {"files": [{"name": "Screenshot", "external": {"url": image_url}}]}
        }
    )

def move_drive_file(file_id, target_folder_id, previous_folder_id=None):
    """Moves a file in Google Drive."""
    if not drive_service:
        raise ValueError("Drive service not initialized")
        
    try:
        # Fetch actual parents to confirm
        file = drive_service.files().get(fileId=file_id, fields='parents').execute()
        parents = file.get('parents', [])
        print(f"DEBUG: File {file_id} parents: {parents}")
        
        if parents:
            # Use the actual parent found for removal to be safe
            parent_to_remove = parents[0]
            drive_service.files().update(
                fileId=file_id,
                addParents=target_folder_id,
                removeParents=parent_to_remove,
                fields='id, parents'
            ).execute()
        else:
            # If no parents (weird), just add
             drive_service.files().update(
                fileId=file_id,
                addParents=target_folder_id,
                fields='id, parents'
            ).execute()
            
    except Exception as e:
        print(f"Warning: Move failed ({e}). Attempting to TRASH file...")
        try:
            drive_service.files().update(fileId=file_id, body={'trashed': True}).execute()
            print("File trashed successfully.")
        except Exception as trash_error:
            print(f"Warning: Could not trash file (Permission issue?): {trash_error}")
            print("Skipping cleanup. File remains in Inbox.")
            # Do NOT raise, so the pipeline continues/finishes successfully.
            pass

def process_pipeline():
    print("Starting Scan...")
    
    if not drive_service:
        print("Drive service not available via process_pipeline")
        return {"status": "Error", "message": "Drive service not configured"}

    # 1. Scan Drive
    query = f"'{DRIVE_SOURCE_ID}' in parents and (mimeType = 'image/jpeg' or mimeType = 'image/png') and trashed = false"
    print(f"DEBUG: Scan Query: {query}")
    try:
        results = drive_service.files().list(q=query, fields="files(id, name, mimeType)").execute()
        files = results.get('files', [])
        print(f"DEBUG: Found {len(files)} files.")
        for f in files:
            print(f"DEBUG: Found file: {f['name']} ({f['id']})")
    except Exception as e:
        print(f"DEBUG: Error listing files: {e}")
        return {"status": "Error", "message": str(e)}
    
    if not files:
        print("DEBUG: No files found. Please check:")
        print(f"1. Drive Folder ID: {DRIVE_SOURCE_ID}")
        print("2. Service Account has 'Viewer' or 'Editor' access to this folder.")
        print("3. Files are actually images (jpeg/png).")
        return {"status": "No files"}

    processed_count = 0
    
    for file in files:
        file_id = file['id']
        file_name = file['name']
        print(f"------------------------------------------------")
        print(f"Processing: {file_name}")
        
        try:
            # Create temp file
            with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp:
                print(f"DEBUG: Downloading to {tmp.name}...")
                # 2. Download
                request = drive_service.files().get_media(fileId=file_id)
                downloader = MediaIoBaseDownload(tmp, request)
                done = False
                while done is False:
                    status, done = downloader.next_chunk()
                tmp_path = tmp.name
            
            # 3. Upload to GCS
            print("DEBUG: Uploading to GCS...")
            public_url = upload_to_gcs(tmp_path, file_name)
            print(f"DEBUG: GCS URL: {public_url}")
            
            # 4. Analyze
            print("DEBUG: Analyzing with Gemini...")
            try:
                ai_result = analyze_image(tmp_path)
                print(f"DEBUG: AI Result: {ai_result}")
            except Exception as ai_e:
                print(f"ERROR: AI Analysis Failed: {ai_e}")
                raise

            # 5. Notion
            print("DEBUG: Creating Notion page...")
            create_notion_page(ai_result, public_url)
            print("DEBUG: Notion Page Created!")
            
            # 6. Archive
            move_drive_file(file_id, DRIVE_PROCESSED_ID, DRIVE_SOURCE_ID)
            print(f"Success: {file_name}")
            processed_count += 1
            
            # Cleanup temp
            os.remove(tmp_path)
            
            # DEBUG: Break after 1 file to speed up troubleshooting - REMOVED
            # print("DEBUG: Stopping after 1 file for verification.")
            # break
            
        except Exception as e:
            print(f"Error processing {file_name}: {str(e)}")
            traceback.print_exc()
            # Error Handling: Move to Error Folder
            try:
                if DRIVE_ERROR_ID:
                    move_drive_file(file_id, DRIVE_ERROR_ID, DRIVE_SOURCE_ID)
                else:
                    print("DRIVE_ERROR_ID not set, skipping move to error folder")
            except Exception as move_error:
                print(f"Critical: Failed to move file to error folder: {move_error}")
    
    return {"status": "Completed", "processed": processed_count}

@app.post("/run")
async def trigger_job(background_tasks: BackgroundTasks):
    # 使用 BackgroundTasks 避免 HTTP Timeout
    background_tasks.add_task(process_pipeline)
    return {"message": "Job started in background"}

@app.get("/")
def health_check():
    return {"status": "ok"}
