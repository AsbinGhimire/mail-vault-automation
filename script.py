import os
import base64
import re
import pickle
from email.utils import parseaddr

# Google API client libraries for authentication and Gmail access
from googleapiclient.discovery import build
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

# Define the scopes required for the script. 
# 'gmail.readonly' allows reading messages and attachments without modification.
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

# ── File-type buckets ──────────────────────────────────────────────────────────
# These sets define which file extensions belong to which category folders.
CV_EXTS       = {'.pdf', '.doc', '.docx'}
IMAGE_EXTS    = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff', '.svg', '.heic'}
SPREADSHEET_EXTS = {'.xls', '.xlsx', '.csv', '.ods'}
PRESENTATION_EXTS = {'.ppt', '.pptx', '.odp'}
ARCHIVE_EXTS  = {'.zip', '.rar', '.7z', '.tar', '.gz'}
TEXT_EXTS     = {'.txt', '.rtf', '.odt'}


def sanitize(text):
    """
    Remove or replace characters that are invalid in Windows folder/file names.
    
    Args:
        text (str): The string to sanitize.
        
    Returns:
        str: A sanitized string safe for use as a filename or folder name.
    """
    # Replace \ / * ? : " < > | with underscores
    return re.sub(r'[\\/*?:"<>|]', "_", text).strip()


def authenticate():
    """
    Handles the OAuth2 authentication flow with Google.
    - Path 1: Load existing credentials from 'token.pkl'.
    - Path 2: If token is expired but refreshable, refresh it.
    - Path 3: If no valid token exists, run the local server flow to log in.
    
    Returns:
        googleapiclient.discovery.Resource: The Gmail API service object.
    """
    creds = None
    # The file token.pkl stores the user's access and refresh tokens.
    if os.path.exists('token.pkl'):
        with open('token.pkl', 'rb') as f:
            creds = pickle.load(f)

    # If there are no (valid) credentials available, let the user log in.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            # credentials.json is obtained from the Google Cloud Console.
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        # Save the credentials for the next run
        with open('token.pkl', 'wb') as f:
            pickle.dump(creds, f)

    return build('gmail', 'v1', credentials=creds)


def get_sender_folder(headers):
    """
    Extracts the sender's name and email from the 'From' header to create a folder name.
    
    Args:
        headers (list): List of header dictionaries from the Gmail message.
        
    Returns:
        str: A sanitized string in 'Name_Email' format or just 'Email'.
    """
    # Find the 'From' header value
    sender = next((h['value'] for h in headers if h['name'] == 'From'), 'Unknown')
    name, email = parseaddr(sender)
    
    # Create a folder name like "John Doe_john@example.com"
    folder = sanitize(f"{name}_{email}") if name else sanitize(email)
    return folder or 'Unknown'


def get_subject(headers):
    """
    Extracts and sanitizes the email subject.
    
    Args:
        headers (list): List of header dictionaries.
        
    Returns:
        str: The sanitized subject line, truncated to 80 characters.
    """
    subject = next((h['value'] for h in headers if h['name'] == 'Subject'), 'No_Subject')
    return sanitize(subject)[:80]  # Cap length to ensure it fits in filesystem limits


def get_date(headers):
    """
    Extracts the 'Date' header and returns a short sanitized version.
    
    Args:
        headers (list): List of header dictionaries.
        
    Returns:
        str: A string representing the date (usually first 16 chars).
    """
    date = next((h['value'] for h in headers if h['name'] == 'Date'), '')
    return sanitize(date[:16]) if date else ''


def classify_file(filename):
    """
    Determines which category folder a file should be placed in based on its extension.
    
    Args:
        filename (str): The name of the attachment file.
        
    Returns:
        str: The name of the category folder (e.g., 'CV', 'Images', 'Others').
    """
    ext = os.path.splitext(filename.lower())[1]
    if ext in CV_EXTS:
        return 'CV'
    if ext in IMAGE_EXTS:
        return 'Images'
    if ext in SPREADSHEET_EXTS:
        return 'Spreadsheets'
    if ext in PRESENTATION_EXTS:
        return 'Presentations'
    if ext in ARCHIVE_EXTS:
        return 'Archives'
    if ext in TEXT_EXTS:
        return 'TextFiles'
    return 'Others'


def save_attachment(service, msg_id, att_id, save_path, filename):
    """
    Calls the Gmail API to download the attachment data and saves it to a file.
    Includes logic to avoid overwriting existing files by appending a counter.
    
    Args:
        service: Gmail API service object.
        msg_id (str): The ID of the message containing the attachment.
        att_id (str): The ID of the specific attachment.
        save_path (str): The directory where the file should be saved.
        filename (str): The intended filename.
    """
    # Fetch the attachment data from Gmail API
    attachment = service.users().messages().attachments().get(
        userId='me', messageId=msg_id, id=att_id).execute()
    
    # The data is base64url encoded
    data = base64.urlsafe_b64decode(attachment['data'])
    
    os.makedirs(save_path, exist_ok=True)
    filepath = os.path.join(save_path, filename)
    
    # Collision management: if file exists, rename to file_1.ext, file_2.ext, etc.
    if os.path.exists(filepath):
        base, ext = os.path.splitext(filename)
        counter = 1
        while os.path.exists(filepath):
            filepath = os.path.join(save_path, f"{base}_{counter}{ext}")
            counter += 1
            
    with open(filepath, 'wb') as f:
        f.write(data)
    print(f"    💾 Saved: {os.path.relpath(filepath)}")


def decode_body(data):
    """
    Decodes the base64url-encoded string from Gmail message bodies.
    
    Args:
        data (str): The encoded string.
        
    Returns:
        str: The decoded UTF-8 string, or an empty string on failure.
    """
    try:
        # Pad the data if necessary and decode
        return base64.urlsafe_b64decode(data + '==').decode('utf-8', errors='replace')
    except Exception:
        return ''


def extract_body(payload):
    """
    Recursively drills into the email payload to find the text/plain and text/html parts.
    
    Args:
        payload (dict): The Gmail message payload or part.
        
    Returns:
        tuple: (plain_text_body, html_body)
    """
    plain, html = '', ''
    mime = payload.get('mimeType', '')

    # Check the current part's MIME type
    if mime == 'text/plain':
        data = payload.get('body', {}).get('data', '')
        if data:
            plain = decode_body(data)

    elif mime == 'text/html':
        data = payload.get('body', {}).get('data', '')
        if data:
            html = decode_body(data)

    # Recurse into sub-parts (common in multipart messages)
    for part in payload.get('parts', []):
        p, h = extract_body(part)
        plain = plain or p
        html  = html  or h

    return plain, html


def process_parts(service, payload, msg_id, base_path):
    """
    Iterates through all parts of an email payload to find and download attachments.
    
    Args:
        service: Gmail API service object.
        payload (dict): The message payload.
        msg_id (str): The ID of the message.
        base_path (str): The root folder for this sender.
    """
    parts = payload.get('parts', [])

    # Special case: handle single-part messages that are just one attachment
    if not parts:
        filename = payload.get('filename', '')
        body = payload.get('body', {})
        if filename and 'attachmentId' in body:
            folder = os.path.join(base_path, classify_file(filename))
            save_attachment(service, msg_id, body['attachmentId'], folder, filename)
        return

    # Standard multipart processing
    for part in parts:
        filename = part.get('filename', '')
        body = part.get('body', {})

        # If a child part has an attachmentId, it's a file
        if filename and 'attachmentId' in body:
            folder = os.path.join(base_path, classify_file(filename))
            save_attachment(service, msg_id, body['attachmentId'], folder, filename)

        # Recurse if this part is an inner multipart container
        if 'parts' in part:
            process_parts(service, part, msg_id, base_path)


def save_email_body(base_path, subject, date, plain, html):
    """
    Saves the text content of the email to an 'Emails' subfolder.
    Preferentially saves the plain text version.
    
    Args:
        base_path (str): Sender's root folder.
        subject (str): Email subject.
        date (str): Email date.
        plain (str): Plain text content.
        html (str): HTML content (used only if plain text is missing).
    """
    email_folder = os.path.join(base_path, 'Emails')
    os.makedirs(email_folder, exist_ok=True)

    # Construct a name like "2024-01-01_Job Application"
    safe_name = f"{date}_{subject}" if date else subject
    safe_name = safe_name[:100]  # Limit length for OS compatibility

    if plain:
        txt_path = os.path.join(email_folder, f"{safe_name}.txt")
        if not os.path.exists(txt_path):
            with open(txt_path, 'w', encoding='utf-8') as f:
                f.write(plain)

    # Save HTML only as a fallback to ensure we have some text representation
    if html and not plain:
        html_path = os.path.join(email_folder, f"{safe_name}.html")
        if not os.path.exists(html_path):
            with open(html_path, 'w', encoding='utf-8') as f:
                f.write(html)


def fetch_all_message_ids(service):
    """
    Crawls through the entire inbox using pagination to get every single message ID.
    
    Args:
        service: Gmail API service object.
        
    Returns:
        list: A list of dicts, each containing 'id' and 'threadId'.
    """
    ids = []
    page_token = None
    page = 1
    while True:
        # Fetch a block of 500 messages
        kwargs = {'userId': 'me', 'maxResults': 500}
        if page_token:
            kwargs['pageToken'] = page_token
            
        response = service.users().messages().list(**kwargs).execute()
        batch = response.get('messages', [])
        ids.extend(batch)
        
        print(f"  📄 Page {page}: fetched {len(batch)} message IDs (total so far: {len(ids)})")
        
        # Check if there's another page of results
        page_token = response.get('nextPageToken')
        page += 1
        if not page_token:
            break
            
    return ids


def main():
    """
    Entry point for the script.
    Coordinates authentication, fetching emails, and processing their content.
    """
    print("🔐 Authenticating with Gmail…")
    service = authenticate()
    print("✅ Authenticated.\n")

    print("📬 Fetching all message IDs (this may take a moment)…")
    messages = fetch_all_message_ids(service)
    total = len(messages)
    print(f"\n📊 Total emails to process: {total}\n")

    # Name of the root folder where all data will be archived
    archive_root = "Archive"

    # Iterate through every email found
    for idx, msg_ref in enumerate(messages, 1):
        try:
            # Fetch the full detail of the message (headers, body, attachment metadata)
            msg_data = service.users().messages().get(
                userId='me', id=msg_ref['id'], format='full').execute()

            # Metadata extraction
            headers = msg_data['payload']['headers']
            sender_folder = get_sender_folder(headers)
            subject       = get_subject(headers)
            date          = get_date(headers)

            # Create path: Archive/Sender_Name/
            base_path = os.path.join(archive_root, sender_folder)
            os.makedirs(base_path, exist_ok=True)

            print(f"[{idx}/{total}] 📧 {sender_folder} | {subject[:50]}")

            # Step 1: Browse MIME parts and save any files attached
            process_parts(service, msg_data['payload'], msg_ref['id'], base_path)

            # Step 2: Extract text body and save to 'Emails' subfolder
            plain, html = extract_body(msg_data['payload'])
            if plain or html:
                save_email_body(base_path, subject, date, plain, html)

        except Exception as e:
            # Robustness: log the error and continue with the next message
            print(f"  ⚠️  Skipped message {msg_ref['id']}: {e}")

    print("\n✅ All done! Archive is complete.")


if __name__ == "__main__":
    main()
