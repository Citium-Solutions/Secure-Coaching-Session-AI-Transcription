"""Secure Coaching Session AI Transcription (called Private Coaching Transcriber before 1.0.8).

Transcribes coaching session recordings on the coach's own Windows PC, with
no internet connection, and keeps everything in an encrypted vault.
"""

APP_NAME = "Secure Coaching Session AI Transcription"
APP_ID = "SecureCoachingTranscription"          # folder and registry name
OLD_APP_IDS = ("PrivateCoachingTranscriber",)   # earlier names: their folders are moved to APP_ID, once
__version__ = "1.0.8-alpha.6"
PRERELEASE = "-" in __version__                 # an alpha or beta: shown as such in the app
AUTHOR = "Panos Malakoudis"
WEBSITE = "www.citiumsolutions.co.uk"
WEBSITE_URL = "https://www.citiumsolutions.co.uk"
REPO = "Citium-Solutions/Secure-Coaching-Session-AI-Transcription"   # where new versions are published (GitHub)
RELEASES_URL = f"https://github.com/{REPO}/releases"
FIREWALL_RULE = f"{APP_NAME} - block internet"
OLD_FIREWALL_RULE = "Private Coaching Transcriber - block internet"


def version_label() -> str:
    """'1.0.8 (alpha 1)' for a test version, '1.0.8' for a release."""
    from .versions import label
    return label(__version__)
