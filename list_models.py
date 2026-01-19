import os
import vertexai
from vertexai.preview.generative_models import GenerativeModel
from google.cloud import aiplatform

from dotenv import load_dotenv
load_dotenv()

# Set Google Application Credentials explicitly
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = os.path.abspath("service_account.json")

PROJECT_ID = os.getenv("GCP_PROJECT_ID")
REGION = os.getenv("GCP_REGION", "us-central1") # Force us-central1 for now to debugging

print(f"Checking models in Project: {PROJECT_ID}, Region: {REGION}")

try:
    vertexai.init(project=PROJECT_ID, location=REGION)
    
    # Try listing models using Model Garden API or just simple generation check
    print("Attempting to list models...")
    models = aiplatform.Model.list(project=PROJECT_ID, location=REGION)
    if not models:
        print("No custom models found (expected).")
    else:
        print(f"Found {len(models)} models.")
        for m in models:
            print(f" - {m.display_name} ({m.resource_name})")

    print("\nAttempting to instantiate gemini-1.5-flash...")
    model = GenerativeModel("gemini-1.5-flash")
    print("Model object created. Trying a simple prompt...")
    response = model.generate_content("Hello, are you there?")
    print(f"Response: {response.text}")
    print("SUCCESS: Gemini 1.5 Flash is working!")

except Exception as e:
    print(f"\nERROR DETECTED:")
    print(e)
