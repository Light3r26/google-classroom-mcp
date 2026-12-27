"""Interactive OAuth setup, deliberately separate from the MCP protocol."""
import argparse
import os
from pathlib import Path
import stat
import tempfile

SCOPES = (
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.courseworkmaterials.readonly",
)


def token_path() -> Path:
    return Path(os.environ.get("CLASSROOM_MCP_TOKEN", "~/.config/classroom-mcp/token.json")).expanduser()


def save_token(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=".token-", dir=path.parent)
    try:
        os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load_credentials():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request

    path = token_path()
    if not path.is_file():
        raise RuntimeError("Autenticazione mancante: esegui classroom-mcp-login.")
    credentials = Credentials.from_authorized_user_file(str(path), SCOPES)
    granted = set(credentials.granted_scopes or credentials.scopes or ())
    if granted != set(SCOPES):
        raise RuntimeError("Scope OAuth non conformi: esegui nuovamente classroom-mcp-login.")
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
        save_token(path, credentials.to_json())
    if not credentials.valid:
        raise RuntimeError("Autenticazione scaduta: esegui nuovamente classroom-mcp-login.")
    return credentials


def main():
    from google_auth_oauthlib.flow import InstalledAppFlow

    parser = argparse.ArgumentParser(description="Autorizza Google Classroom dal browser locale")
    parser.add_argument("client_secret", help="JSON OAuth client Desktop scaricato da Google Cloud")
    args = parser.parse_args()
    flow = InstalledAppFlow.from_client_secrets_file(args.client_secret, SCOPES)
    credentials = flow.run_local_server(host="localhost", port=0, open_browser=True, authorization_prompt_message="Apri questo indirizzo nel browser: {url}", success_message="Autorizzazione completata. Puoi chiudere questa scheda.")
    granted = set(credentials.granted_scopes or ())
    if granted != set(SCOPES):
        raise SystemExit("Permessi concessi diversi da quelli richiesti; token non salvato.")
    save_token(token_path(), credentials.to_json())
    print("Autorizzazione salvata localmente.")


if __name__ == "__main__":
    main()
