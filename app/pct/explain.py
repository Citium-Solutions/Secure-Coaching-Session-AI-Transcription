"""Plain-English explanations shown in the first-run wizard, in the app (Help > How the app protects your
sessions) and in the guide. One source, so the three always say the same thing.

Each section is a list of blocks: ("p", text), ("h", heading) or ("ul", [items]).
"""

from __future__ import annotations

import html as _html

OFFLINE = {
    "key": "offline",
    "title": "What 'offline' means",
    "tab": "Offline",
    "summary": "Transcription and translation run on this computer. Nothing about your sessions is sent "
               "anywhere, and the AI does not learn from them.",
    "blocks": [
        ("p", "Everything the app does with your sessions happens on this computer. Recordings, transcripts "
              "and translations are never sent to a server, a company or an online AI service."),
        ("h", "How the AI works here"),
        ("ul", [
            "The AI models are files on this computer: Whisper (by OpenAI) for speech, M2M100 (by Meta) for "
            "translation, and two small models that find speech and tell voices apart. Your processor runs "
            "them. No internet connection is involved.",
            "The models cannot learn from your sessions. They are fixed files: using them does not change "
            "them, and they keep no memory of what they heard. Each recording is processed, the result is "
            "saved in your encrypted vault, and the model is cleared from memory.",
            "Nothing goes back to the companies that made the models. They published them for anyone to "
            "use, and they never see what you use them for.",
        ]),
        ("h", "Nothing is shared with anyone"),
        ("ul", [
            "No account, no sign-in, no usage statistics and no crash reports. The app does not know who you "
            "are, and it never updates itself: it only tells you when a newer version is out.",
            "Session content leaves the app only when you save files in the Share files step, or an "
            "anonymised copy. Those copies are not encrypted: they are "
            "ordinary files, and you decide where they go.",
        ]),
        ("h", "How this is enforced"),
        ("ul", [
            "A built-in network lock: when the app starts, it switches off its own ability to connect to the "
            "internet, so any attempt fails. The Privacy check, in the Tools menu, tests this each time you open it.",
            "An optional Windows Firewall rule: a second, separate lock that Windows enforces (see 'The "
            "firewall rule').",
            "You can check it yourself: turn off Wi-Fi and the app still does everything.",
        ]),
        ("h", "When the internet is used"),
        ("p", "Only by separate programs, never by the transcriber itself:"),
        ("ul", [
            "The setup program and the model manager download the app's libraries and models when you ask them "
            "to. Files come in; nothing about you or your sessions goes out. Each download is checked against a "
            "published fingerprint (SHA-256), so a changed or damaged file is refused.",
            "The update check asks GitHub, where the app is published, whether a newer version is out: when the "
            "app starts, and when you choose Help > Check for updates. It sends nothing about you or your "
            "sessions, and it never downloads or installs anything: the app tells you, and you decide. You can "
            "turn off the check at start-up in Tools > Settings > Privacy and storage.",
        ]),
        ("p", "These sites see an ordinary request from your computer, as they would from a web browser."),
    ],
}

FIREWALL = {
    "key": "firewall",
    "title": "The firewall rule",
    "tab": "Firewall",
    "summary": "An optional second lock, enforced by Windows, that stops this app's program from reaching the "
               "internet.",
    "blocks": [
        ("p", "The transcriber already blocks itself from the internet, from the inside. The firewall rule "
              "adds a second lock that Windows enforces: Windows Firewall refuses any internet connection from "
              "the app's program file (pythonw.exe, in the app's folder)."),
        ("ul", [
            "Why have both: if a fault or a future change ever made the app try to connect, Windows would "
            "still stop it. It is also something you can show a client or an IT team.",
            "What it affects: only this app. Your browser, email, Zoom and other programs are not affected. "
            "The model manager and the update check use a separate program file (python.exe), so the model "
            "manager can still download models when you ask it to, and the update check can still ask GitHub "
            "for the newest version.",
            "What it needs: administrator permission, because firewall rules apply to the whole computer. On "
            "a work computer, your IT team may need to add it.",
            "It is optional. You can add it from Tools > Privacy check in the app, and uninstalling the app "
            "removes it.",
        ]),
    ],
}

ENCRYPTION = {
    "key": "encryption",
    "title": "What 'encrypted' means",
    "tab": "Encryption",
    "summary": "Your sessions are scrambled on disk and can only be opened with your passphrase or recovery "
               "key. No one else can open them or reset your passphrase.",
    "blocks": [
        ("p", "Encryption scrambles a file so that it cannot be read without the right key. The app encrypts "
              "everything it keeps about your sessions before writing it to disk: recordings, transcripts, "
              "translations, consent records, session names and your coach name."),
        ("h", "In practice"),
        ("ul", [
            "Someone who copies the files, takes the laptop or gets into a backup sees only scrambled data.",
            "The key is a random number made on this computer when you set up the app. It is locked with your "
            "passphrase and, separately, with your recovery key. Neither is stored anywhere, so no one, "
            "including the people who made the app, can open your sessions or reset your passphrase. If you "
            "lose both, your sessions cannot be recovered.",
            "If a file is altered or damaged, the app notices and refuses to open it, rather than showing "
            "changed content.",
            "When the app locks (when you press Lock, close it, or leave it unused for the time you chose), "
            "it discards the key, and your passphrase is needed again.",
        ]),
        ("h", "The technical detail"),
        ("p", "AES-256 in GCM mode, the kind of encryption that protects most web traffic. Your passphrase is "
              "turned into a key with scrypt, which makes guessing passphrases slow."),
        ("h", "What encryption does not cover"),
        ("ul", [
            "Copies you save (Word, text and audio files) are ordinary files. Store them carefully and delete "
            "them when you no longer need them.",
            "Your original recording (for example in your Zoom folder) is not changed. After adding it, the "
            "app offers to delete it for you.",
            "While the app is unlocked, anyone at your computer can see your sessions. Lock it when you step "
            "away.",
            "Preferences (such as your usual languages and how long to keep recordings) and technical logs are "
            "not encrypted. They contain nothing about your clients: no names, no transcript text.",
            "Encryption cannot protect against harmful software already running on your computer while the "
            "app is unlocked. Keep Windows up to date, and turn on Windows device encryption (BitLocker) as a "
            "further layer.",
        ]),
    ],
}

SOURCES = {
    "key": "sources",
    "title": "What this app is based on",
    "tab": "ICF and the law",
    "summary": "Designed around the ICF Code of Ethics, ICF's guidance on AI, ICF's credentialing rules for "
               "transcripts and data protection law. Not endorsed by ICF.",
    "blocks": [
        ("p", "These are the sources the app was designed around, and what each one contributed. Some "
              "features follow a specific requirement; others are good practice or the app's own design "
              "choices. The app is not made, endorsed or certified by the International Coaching Federation "
              "(ICF)."),
        ("h", "1. The ICF Code of Ethics (in effect since 1 April 2025)"),
        ("p", "Its standards on agreements, confidentiality and records are the basis of the privacy design:"),
        ("ul", [
            "1.1 and 2.2: agree with your client on confidentiality, and on what information is exchanged and "
            "how. In the app: the consent record for each session.",
            "2.1: keep the strictest level of confidentiality. In the app: everything stays on this computer "
            "and nothing is shared.",
            "2.4: keep, store and dispose of records, including electronic files, in a way that protects "
            "confidentiality, security and privacy and complies with the law. In the app: encryption, "
            "automatic deletion and secure deletion.",
            "2.5: meet your ethical and legal obligations through any technology you use, including AI. In the "
            "app: the AI runs offline, and you check every transcript.",
        ]),
        ("p", "The Code does not set rules for recording or transcribing sessions. The sources below fill that "
              "gap."),
        ("h", "2. ICF guidance on using AI in coaching practice (October 2026)"),
        ("p", "ICF says coaches may use AI for tasks such as note-taking, as long as its role is explained to "
              "the client, agreed in the coaching agreement with the client's consent, protected for privacy "
              "and overseen by the coach, who remains responsible. In the app: the consent record, transcripts "
              "you review and correct, and processing that never leaves your computer. ICF's more detailed "
              "Acceptable Use of AI and Client Protection Guidelines are available to ICF members."),
        ("h", "3. ICF credentialing requirements for recordings and transcripts"),
        ("p", "These are not part of the Code of Ethics. They are ICF's rules for recordings submitted for a "
              "credential: the client's written permission before recording, kept on file; a word-for-word "
              "transcript in Word format naming the speaker (coach or client) for each statement, with "
              "timestamps; the session's language, plus an English translation when ICF does not assess in "
              "that language; first names only; and limits on the audio's format, length and size. The ICF "
              "files feature checks these. From 1 April 2027, ACC and PCC Portfolio applicants no longer "
              "submit a performance evaluation (their mentor coaching includes observed sessions instead); "
              "MCC applicants still do."),
        ("h", "4. The ICF AI Coaching Framework and Standards (2024)"),
        ("p", "Written for AI systems that coach people directly, so most of it does not apply to a "
              "transcription tool. The app follows two of its technical expectations: encryption of stored "
              "data, and consent for data processing."),
        ("h", "5. Data protection law"),
        ("p", "Recordings and transcripts of identifiable people are personal data. Laws such as the UK GDPR and "
              "the EU GDPR ask you to keep personal data secure, collect only what you need and keep it no "
              "longer than necessary. In the app: encryption, the anonymise feature and automatic deletion. "
              "As the person who decides why and how recordings are used, you are normally responsible for "
              "meeting these laws."),
        ("h", "6. The app's own design choices"),
        ("p", "Some protections go further than any of the above: no internet connection at all while the app "
              "runs, the optional firewall rule, no account or usage data, and a recovery key instead of a "
              "password reset."),
        ("p", "The app gives you tools; it does not make you compliant on its own. As ICF's guidance also says, "
              "you remain responsible for your ethical and legal obligations."),
    ],
}

RETENTION = {
    "key": "retention",
    "title": "How long to keep recordings",
    "tab": "Keeping recordings",
    "summary": "You decide how long to keep recordings, and that choice is your responsibility. The law sets "
               "no fixed number of days.",
    "blocks": [
        ("p", "You decide how long to keep recordings and transcripts, and you are responsible for that "
              "choice. No law sets a fixed number of days for coaching recordings. Data protection laws such "
              "as the UK GDPR and the EU GDPR say to keep personal data no longer than you need it for the "
              "purpose you collected it for, and to be able to explain why. The ICF Code of Ethics (standard "
              "2.4) asks you to store and dispose of records securely and lawfully, without setting a period."),
        ("h", "Which country's rules apply?"),
        ("ul", [
            "Start with where you are based. Data protection law normally applies to the person who decides "
            "why and how recordings are used (the 'controller'): usually you, the coach. A coach based in the "
            "UK follows the UK GDPR, and a coach based in the EU follows the EU GDPR, wherever their clients "
            "are.",
            "Then consider where your clients are. If you offer coaching to people in the UK or the EU, the "
            "UK GDPR or EU GDPR can apply to you even if you are based elsewhere. Some countries also have "
            "rules on recording conversations; in some places everyone on a call must agree to it.",
            "Contracts can decide for you. A sponsoring organisation, or a coaching platform you work "
            "through, may set how long you may keep material, or require deletion at the end of a "
            "programme.",
            "Where several apply, follow the strictest, and write your period into your coaching agreement so "
            "that your client knows it.",
        ]),
        ("h", "Periods coaches often use (suggestions, not legal advice)"),
        ("ul", [
            "Your own reflection: until you have checked the transcript, for example 30 days.",
            "Mentor coaching or supervision: until that piece of work is finished, for example 3 to 6 "
            "months.",
            "An ICF credential application: until your credential is awarded. ICF asks applicants to keep a "
            "copy of what they submit. The client's written permission is not kept in this app: keep it with "
            "your client records.",
            "Transcripts carry the content of the session too. Consider deleting whole sessions after a "
            "period as well (Tools > Settings > Privacy and storage).",
        ]),
        ("p", "This is general information, not legal advice. If you are unsure, ask your data protection "
              "regulator (in the UK, the Information Commissioner's Office) or a lawyer."),
    ],
}

SECTIONS = [OFFLINE, ENCRYPTION, FIREWALL, SOURCES, RETENTION]
BY_KEY = {s["key"]: s for s in SECTIONS}


def to_html(section: dict, heading: bool = False, ink: str = "#1f2430", muted: str = "#5b6170") -> str:
    """Rich text for Qt labels and text browsers."""
    e = _html.escape
    parts = [f"<div style='color:{ink}'>"]
    if heading:
        parts.append(f"<p style='margin:16px 0 8px 0; font-size:13pt; font-weight:600'>{e(section['title'])}</p>")
    for kind, val in section["blocks"]:
        if kind == "p":
            parts.append(f"<p style='margin:0 0 10px 0'>{e(val)}</p>")
        elif kind == "h":
            parts.append(f"<p style='margin:12px 0 6px 0'><b>{e(val)}</b></p>")
        elif kind == "ul":
            parts.append("<ul style='margin:0 0 10px 0; -qt-list-indent:1'>"
                         + "".join(f"<li style='margin:0 0 6px 0'>{e(i)}</li>" for i in val) + "</ul>")
    parts.append("</div>")
    return "".join(parts)
