from __future__ import annotations
import os
import pickle
from typing import Tuple, List

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

# ===== Config =====
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.file",  # least privilege for files your app creates
]
CREDENTIALS_PATH = "secrets/credentials2.json"
TOKEN_PATH = "token.pickle"

HEADERS = ["Email", "Recipient Name", "Company Name", "Sender Name", "Text Message Inserted", "url"]


def get_creds():
    """
    Load cached OAuth creds; if missing/invalid or missing scopes, run OAuth flow and cache fresh token.
    """
    creds = None
    if os.path.exists(TOKEN_PATH):
        with open(TOKEN_PATH, "rb") as f:
            creds = pickle.load(f)

    def has_all_scopes(c):
        return c and set(SCOPES).issubset(set(getattr(c, "scopes", []) or []))

    need_flow = creds is None or not creds.valid or not has_all_scopes(creds)

    if need_flow:
        if creds and creds.expired and creds.refresh_token and has_all_scopes(creds):
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
            creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
        with open(TOKEN_PATH, "wb") as f:
            pickle.dump(creds, f)
    else:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            with open(TOKEN_PATH, "wb") as f:
                pickle.dump(creds, f)

    return creds


def prompt_sheet_title(default_title: str = "Partnerships – Company Tracker") -> str:
    """
    Ask for a spreadsheet title. Enter keeps the default.
    """
    while True:
        entered = input(f"Spreadsheet title [{default_title}]: ").strip()
        title = entered or default_title
        if not title:
            print("Title cannot be empty.")
            continue
        if len(title) > 100:
            print("Title is too long (max ~100 chars).")
            continue
        return title


def read_multiline(prompt: str = "Enter text (end with a single '.' on its own line):") -> str:
    print(prompt)
    lines: List[str] = []
    while True:
        line = input()
        if line.strip() == ".":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def make_sheet_public(drive, file_id: str, *, discoverable: bool = False, role: str = "reader"):
    """
    Set sharing to 'anyone'.
    discoverable=False => link-only; True => public on the web.
    role: 'reader' | 'commenter' | 'writer'
    """
    body = {"type": "anyone", "role": role, "allowFileDiscovery": bool(discoverable)}
    return drive.permissions().create(fileId=file_id, body=body).execute()


def prompt_and_append_rows(svc, spreadsheet_id: str, tab_title: str = "Companies") -> None:
    """
    Interactively prompt for rows and append to the sheet.
    Stop by:
      - leaving Email blank, or
      - typing 'q' for Email, or
      - answering 'n' when asked to add another
    """
    print("\nAdd rows (leave Email blank or type 'q' to stop).")
    try:
        while True:
            email = input("Email (blank or 'q' to finish): ").strip()
            if not email or email.lower() == "q":
                print("Done.")
                return

            recipient_name = input("Recipient Name: ").strip()
            company_name = input("Company Name: ").strip()
            sender_name = input("Sender Name: ").strip()
            text_message = read_multiline("Text Message Inserted (end with '.' on its own line):")
            url = input("url: ").strip()

            row = [email, recipient_name, company_name, sender_name, text_message, url]

            svc.spreadsheets().values().append(
                spreadsheetId=spreadsheet_id,
                range=f"{tab_title}!A:F",
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",
                body={"values": [row]},
            ).execute()
            print("✅ Row added.")

            more = input("Add another row? [y/N]: ").strip().lower()
            if more != "y":
                print("Done.")
                return
    except KeyboardInterrupt:
        print("\n⏹️  Stopped by user.")


def create_sheet(svc, *, title: str = "Partnerships – Company Tracker", tab_title: str = "Companies") -> Tuple[str, int]:
    body = {"properties": {"title": title}, "sheets": [{"properties": {"title": tab_title}}]}
    res = svc.spreadsheets().create(
        body=body,
        fields="spreadsheetId,sheets(properties(sheetId,title))"
    ).execute()

    spreadsheet_id = res["spreadsheetId"]
    sheet_id = next(
        (s["properties"]["sheetId"] for s in res.get("sheets", []) if s["properties"].get("title") == tab_title),
        None
    )
    if sheet_id is None:
        raise RuntimeError("Could not find created sheetId")
    return spreadsheet_id, sheet_id


def write_rows_and_format(svc, spreadsheet_id: str, sheet_id: int, tab_title: str, rows: List[List[str]]):
    # Write header at A1
    svc.spreadsheets().values().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"valueInputOption": "RAW", "data": [{"range": f"{tab_title}!A1", "values": rows}]},
    ).execute()

    # Freeze header & auto-resize columns
    header_cols = len(rows[0]) if rows else 0
    requests = [
        {"updateSheetProperties": {
            "properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}},
            "fields": "gridProperties.frozenRowCount"
        }}
    ]
    if header_cols > 0:
        requests.append({"autoResizeDimensions": {
            "dimensions": {"sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": 0, "endIndex": header_cols}
        }})

    svc.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={"requests": requests}).execute()


def company_exists(svc, spreadsheet_id: str, company_name: str, tab_title: str = "Companies") -> bool:
    """
    Check whether a given company name already exists in the sheet.
    """
    result = svc.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id,
        range=f"{tab_title}!C2:C"
    ).execute()

    values = result.get("values", [])
    for row in values:
        if row and row[0].strip().lower() == company_name.strip().lower():
            return True
    return False


if __name__ == "__main__":
    SHEET_TITLE_DEFAULT = os.getenv("SHEET_TITLE", "Partnerships – Company Tracker")
    TAB_TITLE = os.getenv("TAB_TITLE", "Companies")

    try:
        creds = get_creds()
        sheets = build("sheets", "v4", credentials=creds)
        drive = build("drive", "v3", credentials=creds)

        # Ask the user for a title (Enter = keep default)
        SHEET_TITLE = prompt_sheet_title(SHEET_TITLE_DEFAULT)

        # Create the sheet & write header
        spreadsheet_id, sheet_id = create_sheet(sheets, title=SHEET_TITLE, tab_title=TAB_TITLE)
        write_rows_and_format(sheets, spreadsheet_id, sheet_id, TAB_TITLE, [HEADERS])

        # Make it link-accessible (reader)
        make_sheet_public(drive, spreadsheet_id, discoverable=False, role="reader")

        url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit"
        print(f"✅ Created and shared: {url}")

        # Optional interactive row entry
        add_now = input("Add rows now? [y/N]: ").strip().lower()
        if add_now == "y":
            prompt_and_append_rows(sheets, spreadsheet_id, TAB_TITLE)
            print(f"📄 Sheet saved at: {url}")
        else:
            print("ℹ️ Skipping row entry. Run this script again later to append more rows.")
            print(f"📄 Sheet available at: {url}")

    except KeyboardInterrupt:
        print("\n⏹️  Stopped by user.")
    except HttpError as e:
        print("Google API error:", e)
