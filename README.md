# Screenshot to Notion Automation Service

這個專案是一個自動化微服務，能夠將上傳至 Google Drive 指定資料夾的手機截圖，透過 Vertex AI (Gemini 1.5 Flash) 進行結構化分析，並自動歸檔至 Notion 資料庫。

## 📋 功能簡介

1.  **監聽**: 定期掃描 Google Drive 的 `INBOX` 資料夾。
2.  **分析**: 使用 Gemini 1.5 Flash 辨識截圖內容 (標題、意圖、摘要、標籤)。
3.  **儲存**: 將圖片上傳至 Google Cloud Storage (GCS) 取得公開連結。
4.  **歸檔**: 在 Notion Database 建立新頁面，填入分析結果與圖片連結。
5.  **整理**: 處理成功的圖片移動至 `ARCHIVE`，失敗的移動至 `ERROR`。

---

## 🚀 設定教學

### Step 1: GCP 環境準備 (Google Cloud Platform)

1.  **建立專案**: 登入 GCP Console，建立一個新專案 (例如 `screenshot-bot-project`)。
2.  **啟用 APIs**:
    在 "APIs & Services" > "Library" 搜尋並啟用以下 API：
    -   Google Drive API
    -   Google Cloud Storage JSON API
    -   Vertex AI API
    -   Cloud Run Admin API
    -   Cloud Build API
3.  **建立 Service Account (SA)**:
    -   前往 "IAM & Admin" > "Service Accounts"。
    -   建立新的 Service Account (例如 `bot-sa`)。
    -   **賦予角色 (Roles)**:
        -   `Storage Admin` (上傳/讀取 GCS)
        -   `Vertex AI User` (使用 Gemini 模型)
        -   `Cloud Run Invoker` (若需呼叫 Cloud Run)
    -   **建立金鑰**:進入該 SA 的 "Keys" 分頁，點擊 "Add Key" > "Create new key" > "JSON"。
    -   **下載並儲存**: 將下載的檔案重新命名為 `service_account.json`，放在專案根目錄。
        > ⚠️ **警告**: `service_account.json` 包含敏感權限，請勿加入版本控制 (git)！

4.  **建立 GCS Bucket**:
    -   前往 "Cloud Storage" > "Buckets"。
    -   建立一個唯一的 Bucket 名稱 (例如 `my-screenshot-bucket-123`)。
    -   區域建議選擇與 Vertex AI 相同的區域 (如 `asia-east1`)。
    -   **公開權限設定** (重要):
        -   進入 Bucket 的 "Permissions" 分頁。
        -   點擊 "Grant Access"。
        -   New principals 輸入 `allUsers`。
        -   Role 選擇 `Storage Object Viewer`。
        -   (這樣 Notion 才能讀取圖片連結顯示預覽)

### Step 2: Google Drive 設定

1.  在您的 Google Drive 建立三個資料夾：
    -   `INBOX` (放置待處理截圖)
    -   `ARCHIVE` (處理成功的歸檔處)
    -   `ERROR` (處理失敗的暫存區)
2.  **共用資料夾**:
    -   對這三個資料夾點擊右鍵 > "共用 (Share)"。
    -   輸入 **Step 1 建立的 Service Account Email** (例如 `bot-sa@your-project.iam.gserviceaccount.com`)。
    -   權限設為 **"編輯者 (Editor)"**。
3.  **紀錄 Folder ID**:
    -   打開資料夾，網址列最後一段即為 ID (例如 `drive/folders/1A2B3C...`)。
    -   請記下這三個 ID。

### Step 3: Notion 設定

1.  **建立 Integration**:
    -   前往 [Notion My Integrations](https://www.notion.so/my-integrations)。
    -   建立新的 Integration (類型選擇 Internal)，取得 `Internal Integration Secret` (即 `NOTION_TOKEN`)。
2.  **準備 Database**:
    -   在 Notion 建立一個新的 Database (Full page)。
    -   設定以下屬性 (Properties)，名稱需完全一致：
        -   `項目` (Title)
        -   `類型` (Select): 選項建議包含 "To Read", "To Buy", "Reference", "Action Item" 等。
        -   `備註` (Text)
        -   `Original Image` (Files & media)
3.  **授權 Integration**:
    -   在 Database 頁面，點擊右上角 `...` > `Add connections` > 搜尋並選擇您剛建立的 Integration。
4.  **取得 Database ID**:
    -   從 Database 連結中取得 ID (位於 workspace 名稱後，`?` 之前的那串 32 字元代碼)。

---

## 🛠️ 本地執行與部署

### 環境變數 (Environment Variables)

執行前請確保設定以下環境變數 (可建立 `.env` 檔或直接 export)：

```bash
export GCP_PROJECT_ID="your-project-id"
export GCP_REGION="asia-east1"
export GCS_BUCKET_NAME="your-bucket-name"
export DRIVE_SOURCE_ID="your-inbox-folder-id"
export DRIVE_PROCESSED_ID="your-archive-folder-id"
export DRIVE_ERROR_ID="your-error-folder-id"
export NOTION_TOKEN="your-notion-token"
export NOTION_DB_ID="your-notion-db-id"
export GOOGLE_API_KEY="your-gemini-api-key"
```

### 快速開始 (手動批量處理)

如果您不想架設伺服器，只想手動執行一次批量處理：

1.  確認 `.env` 檔案已設定完成。
2.  將截圖放入 Google Drive 的 `INBOX` 資料夾。
3.  執行以下指令：
    ```bash
    python test_run.py
    ```
4.  程式會自動掃描、分析、上傳並建立 Notion 頁面。

### 本地伺服器模式 (Local Server)

1.  安裝依賴：
    ```bash
    pip install -r requirements.txt
    ```
2.  啟動服務：
    ```bash
    uvicorn main:app --reload
    ```
3.  觸發執行：
    使用 Postman 或 curl 發送 POST 請求：
    ```bash
    curl -X POST http://127.0.0.1:8000/run
    ```

### 部署至 Cloud Run

使用專案中的自動化腳本 (請先安裝 Google Cloud SDK)：

```bash
# 賦予執行權限
chmod +x deploy.sh

# 設定專案 ID 並執行
export GCP_PROJECT_ID="your-project-id"
./deploy.sh
```

部署成功後，您可以設定 Cloud Scheduler 定期 (例如每 10 分鐘) 呼叫 Cloud Run 的 `/run` 端點，實現全自動化。

---

## ⚠️ 注意事項

-   **Gemini 成本**: Gemini 1.5 Flash 目前有免費額度，但請留意用量以免產生費用。
-   **圖片公開性**: GCS Bucket 設定為公開讀取，若截圖包含敏感個資，請務必重新評估資安風險 (可改用 Signed URL，需修改程式碼)。
-   **檔案大小**: Cloud Run 有記憶體限制，若圖片過大可能導致 OOM，建議選用至少 1GiB 記憶體配置。
