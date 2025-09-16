from __future__ import annotations
import os
import pickle
from typing import Tuple, List

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

# ---- Config ----
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
CREDENTIALS_PATH = "secrets/credentials2.json"
TOKEN_PATH = "token.pickle"

HEADERS = ["Email", "Recipient Name", "Company Name", "Sender Name", "Text Message Inserted", "url"]

def get_creds():
    creds = None
    if os.path.exists("token.pickle"):
        with open("token.pickle", "rb") as f:
            creds = pickle.load(f)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.pickle", "wb") as f:
            pickle.dump(creds, f)
    return creds

def prompt_sheet_title(default_title: str = "Partnerships – Company Tracker") -> str:
    """
    Ask the user for a spreadsheet title. If blank, keep the default.
    Re-prompts if the input is only whitespace or > 100 chars (Google UI limit-ish).
    """
    while True:
        entered = input(f"Spreadsheet title [{default_title}]: ").strip()
        title = entered or default_title
        if not title:
            print("Title cannot be empty. Please try again.")
            continue
        if len(title) > 100:
            print("Title is too long (max ~100 chars). Please try again.")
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
    # Keep newlines, Sheets will display them fine
    return "\n".join(lines).strip()

def make_sheet_public(drive, file_id: str, *, discoverable: bool = False, role: str = "reader"):
    """
    Set sharing to 'anyone'. discoverable=False => link-only; True => public on the web.
    role can be 'reader' | 'commenter' | 'writer'.
    """
    body = {
        "type": "anyone",
        "role": role,
        "allowFileDiscovery": bool(discoverable),
    }
    return drive.permissions().create(fileId=file_id, body=body).execute()


def prompt_and_append_rows(svc, spreadsheet_id: str, tab_title: str = "Companies") -> None:
    """
    Interactively prompt the user for a row and append it to the sheet.
    Leave Email blank to stop.
    """
    print("\nAdd rows (leave Email blank to stop).")
    while True:
        email = input("Email: ").strip()
        if not email:
            print("Done.")
            return

        recipient_name = input("Recipient Name: ").strip()
        company_name = input("Company Name: ").strip()
        sender_name = input("Sender Name: ").strip()
        text_message = read_multiline("Text Message Inserted (end with '.' on its own line):")
        url = input("url: ").strip()

        row = [email, recipient_name, company_name, sender_name, text_message, url]

        # Append to next available row
        svc.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id,
            range=f"{tab_title}!A:F",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": [row]},
        ).execute()
        print("✅ Row added.")

def create_sheet(svc, *, title: str = "Partnerships – Company Tracker", tab_title: str = "Companies") -> Tuple[str, int]:
    body = {
        "properties": {"title": title},
        "sheets": [{"properties": {"title": tab_title}}],
    }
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
    svc.spreadsheets().values().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"valueInputOption": "RAW", "data": [{"range": f"{tab_title}!A1", "values": rows}]},
    ).execute()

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

def prompt_and_append_rows(svc, spreadsheet_id: str, tab_title: str = "Companies") -> None:
    """
    Interactively prompt the user for rows and append to the sheet.
    Exit options:
      - Leave Email blank
      - Type 'q' for Email
      - Answer 'n' at the 'Add another?' prompt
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
            print("Text Message Inserted (end with a single '.' on its own line):")
            lines = []
            while True:
                ln = input()
                if ln.strip() == ".":
                    break
                lines.append(ln)
            text_message = "\n".join(lines).strip()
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
        return


if __name__ == "__main__":
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError

    SHEET_TITLE_DEFAULT = os.getenv("SHEET_TITLE", "Partnerships – Company Tracker")
    TAB_TITLE = os.getenv("TAB_TITLE", "Companies")

    try:
        creds = get_creds()
        sheets = build("sheets", "v4", credentials=creds)

        # Ask the user for a title (Enter = keep default)
        SHEET_TITLE = prompt_sheet_title(SHEET_TITLE_DEFAULT)

        # Create the sheet & write your new header
        spreadsheet_id, sheet_id = create_sheet(sheets, title=SHEET_TITLE, tab_title=TAB_TITLE)
        write_rows_and_format(sheets, spreadsheet_id, sheet_id, TAB_TITLE, [HEADERS])

        url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit"
        print(f"✅ Created: {url}")

        # Optional interactive row entry
        add_now = input("Add rows now? [y/N]: ").strip().lower()
        if add_now == "y":
            prompt_and_append_rows(sheets, spreadsheet_id, TAB_TITLE)
        else:
            print("ℹ️ Skipping row entry. You can run this script later to append more rows.")

        print(f"📄 Sheet available at: {url}")

    except KeyboardInterrupt:
        print("\n⏹️  Stopped by user.")
    except HttpError as e:
        print("Google API error:", e)
