import os
import sys
from dotenv import load_dotenv

# Load .env explicitly before importing main to ensure env vars are set
load_dotenv()

# Set Google Application Credentials explicitly
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = os.path.abspath("service_account.json")

print("Environment Variables Loaded:")
print(f"Project ID: {os.getenv('GCP_PROJECT_ID')}")
print(f"Bucket: {os.getenv('GCS_BUCKET_NAME')}")
print(f"DB ID: {os.getenv('NOTION_DB_ID')}")

try:
    import google.generativeai as genai
    
    # Init Gemini with API Key
    os.environ["PYTHONIOENCODING"] = "utf-8"
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

    api_key = os.getenv('GOOGLE_API_KEY')
    if not api_key:
        print("CRITICAL: GOOGLE_API_KEY is not set in .env")
    else:
        genai.configure(api_key=api_key)
        
        print("\n--- Diagnostic: Checking Model Access ---")
        model_name = "gemini-2.0-flash"
        try:
            print(f"Testing {model_name}...")
            model = genai.GenerativeModel(model_name)
            response = model.generate_content("Hello")
            print(f"SUCCESS: {model_name} is accessible! Response: {response.text}")
        except Exception as e:
            print(f"FAILED: {model_name} error: {e}")
            
            print("\n--- Listing Available Models ---")
            try:
                for m in genai.list_models():
                    if 'generateContent' in m.supported_generation_methods:
                        print(f"- {m.name}")
            except Exception as list_e:
                print(f"Could not list models: {list_e}")
                
            print("\nCRITICAL: API Test Failed. Aborting pipeline.")
            import sys
            sys.exit(1)


    from main import process_pipeline
    print("\n------------------------------------------------")
    print("Starting manual trigger of process_pipeline...")
    print("This will scan the 'INBOX' folder and process files if any.")
    print("------------------------------------------------")
    
    result = process_pipeline()
    
    print("\n------------------------------------------------")
    print("Execution Result:", result)
    print("------------------------------------------------")

except ImportError as e:
    print(f"Import Error: {e}")
except Exception as e:
    print(f"An error occurred: {e}")
    import traceback
    traceback.print_exc()
