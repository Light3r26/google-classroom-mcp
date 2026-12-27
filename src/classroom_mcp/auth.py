"""Interactive OAuth setup, deliberately separate from the MCP protocol.

The token file is a local secret: it is never returned by a tool, never
printed and never sent to the agent/model provider. ``is_configured`` only
reports a boolean (used by ``get_setup_status``) and performs no network
access; ``load_credentials`` raises only generic, chain-free errors so that
paths, file contents and OAuth endpoint details cannot leak through the MCP
error channel.
"""
import argparse
import json
import os
from pathlib import Path
import stat
import tempfile

SCOPES = (
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.courseworkmaterials.readonly",
)

_MISSING = "Autenticazione mancante: esegui classroom-mcp-login."
_INVALID = "Autenticazione locale non leggibile o non valida: esegui nuovamente classroom-mcp-login."
_SCOPES_MSG = "Scope OAuth non conformi: esegui nuovamente classroom-mcp-login."


def token_path() -> Path:
    return Path(os.environ.get("CLASSROOM_MCP_TOKEN", "~/.config/classroom-mcp/token.json")).expanduser()


def save_token(path: Path, content: str) -> None:
    existed = path.parent.exists()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not existed:
        try:
            os.chmod(path.parent, 0o700)
        except OSError:
            pass
    fd, temporary = tempfile.mkstemp(prefix=".token-", dir=path.parent)
    try:
        os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _stored_scopes(path: Path):
    """Scope recorded in the token file, or None if absent/unreadable.

    ``Credentials.from_authorized_user_file(path, SCOPES)`` forces the given
    scopes and leaves ``granted_scopes`` unset, so the exact-scope check on
    a file-loaded token must compare against the scopes stored in the file
    itself; otherwise a token granted broader scopes would pass silently.
    Only the scope names are read, never any token value.
    """
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        return None
    scopes = data.get("scopes")
    if isinstance(scopes, list) and all(isinstance(scope, str) for scope in scopes):
        return set(scopes)
    return None


def _scopes_exact(path: Path, credentials) -> bool:
    if _stored_scopes(path) != set(SCOPES):
        return False
    granted = set(credentials.granted_scopes or ())
    return not granted or granted == set(SCOPES)


def is_configured() -> bool:
    """True if a locally parseable token with exactly SCOPES exists.

    "Configured" means the token file parses, records exactly the required
    scopes and is either currently valid or carries a refresh token; no
    network call is made and no value (path, account, token) is returned.
    """
    try:
        path = token_path()
        if not path.is_file():
            return False
        from google.oauth2.credentials import Credentials

        credentials = Credentials.from_authorized_user_file(str(path), SCOPES)
        if not _scopes_exact(path, credentials):
            return False
        return bool(credentials.valid or credentials.refresh_token)
    except Exception:
        return False


def load_credentials():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request

    path = token_path()
    if not path.is_file():
        raise RuntimeError(_MISSING) from None
    try:
        credentials = Credentials.from_authorized_user_file(str(path), SCOPES)
    except Exception:
        raise RuntimeError(_INVALID) from None
    if not _scopes_exact_safely(path, credentials):
        raise RuntimeError(_SCOPES_MSG) from None
    if credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
            save_token(path, credentials.to_json())
        except Exception:
            raise RuntimeError(_INVALID) from None
        if not _scopes_exact_safely(path, credentials):
            raise RuntimeError(_SCOPES_MSG) from None
    if not credentials.valid:
        raise RuntimeError("Autenticazione scaduta: esegui nuovamente classroom-mcp-login.") from None
    return credentials


def _scopes_exact_safely(path: Path, credentials) -> bool:
    try:
        return _scopes_exact(path, credentials)
    except Exception:
        # An unreadable stored-scope list is non-conforming, fail closed.
        return False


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
