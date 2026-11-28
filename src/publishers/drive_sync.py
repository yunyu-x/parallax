from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional


def sync_outputs_to_drive(
    report_path: Path,
    audio_path: Optional[Path],
    agent_json_path: Path,
    date_str: str,
) -> list[str]:
    """将每日三轨产物（文稿、音频、Agent数据）同步上传至指定 Google Drive 文件夹。"""
    sa_json = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    folder_id = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "1rcr3EIekF093vVZLmS5h3XwBZ9c8L7LG").strip()
    if not sa_json:
        print("[INFO] GOOGLE_SERVICE_ACCOUNT_JSON not set; skipping Google Drive sync.")
        return []

    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds_info = json.loads(sa_json)
    creds = service_account.Credentials.from_service_account_info(
        creds_info, scopes=["https://www.googleapis.com/auth/drive.file"]
    )
    service = build("drive", "v3", credentials=creds)

    uploads = [
        (report_path, f"前沿科技每日综述_{date_str}.md", "text/markdown"),
        (agent_json_path, f"前沿科技Agent迭代数据_{date_str}.json", "application/json"),
    ]
    if audio_path and audio_path.exists():
        uploads.append((audio_path, f"前沿科技深度音频_{date_str}.mp3", "audio/mpeg"))

    uploaded_ids: list[str] = []
    for local_path, remote_name, mime_type in uploads:
        if not local_path.exists():
            continue
        metadata = {"name": remote_name, "parents": [folder_id]}
        media = MediaFileUpload(str(local_path), mimetype=mime_type, resumable=True)
        created = service.files().create(body=metadata, media_body=media, fields="id, webViewLink").execute()
        uploaded_ids.append(created["id"])
        print(f"[OK] Synced to Google Drive: {remote_name} -> {created.get('webViewLink', created['id'])}")

    return uploaded_ids
