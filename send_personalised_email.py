import os
import csv
from typing import Optional
from dotenv import load_dotenv

from email_client import GmailClient
from to_html import build_email_html
from personalised_message import (
    generate_personalised_with_website,
    generate_personalised_with_string,
    scrape_website_text,   # use your existing scraper
)

load_dotenv()
gmail = GmailClient()

# ------------ Generic (plain text) ------------
def load_generic_text(path: Optional[str] = None) -> str:
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    return (
        "Dear {company},\n\n"
        "We’re reaching out from DSCubed at the University of Melbourne to explore potential collaboration opportunities "
        "that connect students with real-world tech innovation through events, mentorship and hands-on projects.\n\n"
        "Happy to share examples and tailor a format that suits your team."
    )

# ------------ Personalised (plain text) ------------
def get_personalised_text(
    company: str,
    club_info: str,
    website_url: Optional[str] = None,
    company_info: Optional[str] = None,
    prefer: str = "website",
) -> str:
    """Keep your flow; actually scrape when prefer='website' so the model gets real text."""
    if prefer == "website" and website_url:
        scraped = scrape_website_text(website_url)
        if scraped.startswith(("Failed to fetch", "Scraping not allowed")):
            if company_info:
                return generate_personalised_with_string(company, company_info, club_info)
            # last resort: pass URL string itself (still works with your generator)
            return generate_personalised_with_website(company, website_url, club_info)
        return generate_personalised_with_website(company, scraped, club_info)

    if company_info:
        return generate_personalised_with_string(company, company_info, club_info)

    if website_url:
        scraped = scrape_website_text(website_url)
        if scraped.startswith(("Failed to fetch", "Scraping not allowed")):
            return "(No personalised content — scraping failed and no company_info provided.)"
        return generate_personalised_with_website(company, scraped, club_info)

    return "(No personalised content — missing website_url/company_info.)"

# ------------ Compose + Send (single) ------------
def _send_html_email(
    recipient_email: str,
    subject: str,
    generic_text: str,
    personalised_text: str,
    sender: Optional[str] = None,
    signature_name: str = "DSCubed Recruitment Team",
):
    sender = sender or os.getenv("DEFAULT_SENDER") or "michelle.yutraya@dscubed.org.au"

    # Build HTML (generic first, then personalised)
    body_html = build_email_html(generic_text, personalised_text, signature_name=signature_name)

    # Your GmailClient already sends HTML because it uses MIMEText(..., "html")
    gmail.send_email(
        sender=sender,
        recipient=recipient_email,
        subject=subject,
        body=body_html,
    )
    print(f"✅ Email sent to {recipient_email}")

def send_personalised_email(
    recipient_email: str,
    subject: str,
    company: str,
    club_info: str,
    website_url: Optional[str] = None,
    company_info: Optional[str] = None,
    generic_text_path: Optional[str] = None,
    prefer: str = "website",
    personalised_text_override: Optional[str] = None,
    send_if_satisfied: bool = True,
    is_satisfied: Optional[bool] = None,
    signature_name: str = "DSCubed Recruitment Team",
    sender: Optional[str] = None,
):
    """
    If is_satisfied is False, we skip sending.
    If personalised_text_override is provided (e.g., the exact accepted text from your UI),
    we use it verbatim. Otherwise we generate from website/company_info using your logic.
    """
    personalised_text = personalised_text_override or get_personalised_text(
        company=company,
        club_info=club_info,
        website_url=website_url,
        company_info=company_info,
        prefer=prefer,
    )
    generic_text = load_generic_text(generic_text_path).format(company=company)

    if send_if_satisfied and (is_satisfied is False):
        print("⏸️ Not sending because is_satisfied=False.")
        return

    _send_html_email(
        recipient_email=recipient_email,
        subject=subject,
        generic_text=generic_text,
        personalised_text=personalised_text,
        signature_name=signature_name,
        sender=sender,
    )

# ------------ UI-friendly helper ------------
def send_on_accept(
    accepted: bool,
    recipient_email: str,
    subject: str,
    company: str,
    club_info: str,
    personalised_text_final: Optional[str] = None,
    website_url: Optional[str] = None,
    company_info: Optional[str] = None,
    generic_text_path: Optional[str] = None,
    prefer: str = "website",
    signature_name: str = "DSCubed Team",
    sender: Optional[str] = None,
):
    """
    Call this ONLY when the user clicks “I’m satisfied” after your regeneration flow.
    - If you have the exact accepted text, pass it via personalised_text_final (recommended).
    - If you leave personalised_text_final=None, we'll generate again from website/company_info.
    """
    return send_personalised_email(
        recipient_email=recipient_email,
        subject=subject,
        company=company,
        club_info=club_info,
        website_url=website_url,
        company_info=company_info,
        generic_text_path=generic_text_path,
        prefer=prefer,
        personalised_text_override=personalised_text_final,
        send_if_satisfied=True,
        is_satisfied=accepted,
        signature_name=signature_name,
        sender=sender,
    )

# ------------ CSV batch (optional) ------------
# CSV columns: company,email,website_url (opt),company_info (opt)
def batch_from_csv(
    csv_path: str,
    subject: str,
    club_info: str,
    generic_text_path: Optional[str] = None,
    prefer: str = "website",
    signature_name: str = "DSCubed Team",
    sender: Optional[str] = None,
):
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            company = (row.get("company") or "").strip()
            email = (row.get("email") or "").strip()
            website_url = (row.get("website_url") or "").strip() or None
            company_info = (row.get("company_info") or "").strip() or None

            if not company or not email:
                print(f"⏭️ Skipping row (missing company/email): {row}")
                continue

            print(f"\n✏️ Sending to {company} <{email}> …")
            send_personalised_email(
                recipient_email=email,
                subject=subject,
                company=company,
                club_info=club_info,
                website_url=website_url,
                company_info=company_info,
                generic_text_path=generic_text_path,
                prefer=prefer,
                signature_name=signature_name,
                sender=sender,
            )
