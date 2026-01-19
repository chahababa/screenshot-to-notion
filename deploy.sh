#!/bin/bash

# 設定 GCP Project ID
# export GCP_PROJECT_ID="your-project-id"
# export SERVICE_NAME="screenshot-bot"

if [ -z "$GCP_PROJECT_ID" ]; then
    echo "Error: GCP_PROJECT_ID variable is not set."
    echo "Please set it using: export GCP_PROJECT_ID=your_project_id"
    exit 1
fi

SERVICE_NAME="screenshot-bot"
REGION="asia-east1"

echo "Building Docker image..."
gcloud builds submit --tag gcr.io/$GCP_PROJECT_ID/$SERVICE_NAME .

echo "Deploying to Cloud Run..."
gcloud run deploy $SERVICE_NAME \
  --image gcr.io/$GCP_PROJECT_ID/$SERVICE_NAME \
  --platform managed \
  --region $REGION \
  --allow-unauthenticated \
  --memory 1Gi

# Note: You still need to set environment variables in Cloud Run console or via command line updates
# e.g. gcloud run services update $SERVICE_NAME --set-env-vars KEY=VALUE
