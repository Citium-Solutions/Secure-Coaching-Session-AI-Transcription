# What changed

## 1.0.8-alpha.2 (test version)
- Setup copes better with a short break in the internet connection while it downloads the speech models. It waits and carries on from where the download stopped, instead of stopping with an unexpected error. If the internet stays down, it says so in plain words.
- Windows now fit on smaller screens, such as a laptop with its display set to 150%. Before, the bottom of some windows could be hidden behind the taskbar, including the Next button on the first screens. When a window is too short for everything in it, the contents scroll and the buttons stay in view.
- The speech models window no longer cuts off the descriptions of the optional models.

## 1.0.8-alpha.1 (test version)
The first version shared for testing, and the first under the new name.
- The app is now called **Secure Coaching Session AI Transcription** (it was Private Coaching Transcriber). Setup moves an existing installation, with its sessions, settings and speech models, to the new name, and renames the firewall rule.
- A classic menu bar: File, Session, Tools and Help. Settings, the privacy check, the guide and About are there now, with keyboard shortcuts (Ctrl+N to add a recording, Ctrl+L to lock, F1 for the guide).
- When the app is already installed, Setup asks whether to update it or uninstall it.
- Check for updates, in the Help menu and each time the app starts (you can turn the start-up check off in Settings). A small separate program asks GitHub whether a newer version is out; it sends nothing about you or your sessions, and never installs anything. Test versions are offered newer test versions too.
- The "Languages your sessions are in" setting is gone. When you add a recording, the languages you have used before are listed first, and the one you used last is chosen for you.
- Removed the count of questions the coach asked, which relied on question marks and was often wrong.
- Setup shows the Citium Solutions logo in white.

## Earlier private versions
### 1.0.7
- Setup no longer pauses at the very end. It used to measure the install folder by opening every file, and antivirus software checked each one; the size is now read without opening files.
- The Citium Solutions logo, with "Created by Panos Malakoudis", in Setup and in the app: on the About screen, the first welcome screen and the unlock screen.
- Links in the app use the app's own colour.

### 1.0.6
- A session now runs through five steps, shown across the top: Transcribe, Check and correct, Translate, Anonymised copy (optional, and not an ICF requirement) and Share files.
- Labels for sessions, shown in the list and found by Search.
- Clearer editing: the column header and a pencil show that any line can be corrected, and the footer confirms that changes are saved and encrypted.
- Files saved outside the app are marked as not encrypted, listed in the Share files step, and can be deleted from there.
- A graphical Setup with the usual Windows uninstall from Settings > Apps.
- The author's name in the app, Setup and the guide.

### 1.0.5
- The word being spoken is highlighted as the recording plays, and the transcript scrolls to follow it. Ctrl+click a word to play from there.
- Clearer statistics at the bottom of a session, and a clearer anonymised copy.
- The model manager offers updates when a version of the app is tested with a newer model.

### 1.0.4
- Fixed: after the app locked itself and was unlocked, clicking a session could do nothing.

### 1.0.3
- An installer that explains each step, with sizes, and asks before each download; a computer check and speed test with recommendations.
- Plain-English explanations of what "offline", "encrypted" and "based on ICF guidance" mean.
- Several session languages, guidance on how long to keep recordings, and time estimates for each transcription.
