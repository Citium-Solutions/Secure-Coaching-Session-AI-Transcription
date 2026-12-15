# What changed

## 1.0.8-alpha.7 (test version)
- Setup closes the app for an update instead of asking you to. An idle app locks its vault and closes by itself. If the app is in the middle of a transcription or another job, or a window in it is open and perhaps not saved, Setup waits on a "Closing the app" page and carries on as soon as that is finished. Setup never ends the app by force. The installed app has to understand the request, so this starts working when updating from this version to the next one.
- Setup's pictures are sharp at the usual display scales (100%, 125%, 150%, 175% and 200%). They used to be resized by Windows' plainest method, which made the credit line and the Citium Solutions logo look ragged. The version line at the bottom of each Setup page is plain text now, instead of the engraved style that looked blurred.

## 1.0.8-alpha.6 (test version)
- One Session menu instead of File and Session: New session (Ctrl+N) at the top, the open session's commands, then Lock (Ctrl+L) and Exit.
- Deleting a session now says that your original recording file, if it is still on this computer, is not touched.

## 1.0.8-alpha.5 (test version)
- The same as alpha 4, rebuilt. Windows Defender wrongly flagged alpha 4's Setup file as a threat (a machine-learning guess, with nothing behind it: the same code built again is not flagged), so alpha 4 was withdrawn before anyone installed it. Every Setup is now scanned with Windows Defender before it is published.

## 1.0.8-alpha.4 (test version, withdrawn)
- On the New session page, the box now collects what you drop or choose, and nothing happens until you press Next. So for Zoom's two files, one per person, drop or choose one, then the other: no need to pick both at once. The link under the button is gone.
- Two small privacy improvements. The app no longer remembers the folder you last saved files to between runs, because that is kept in an unencrypted file and a folder can be named after a client. When something goes wrong, the app's log now records only what kind of error it was and where in the app it happened, never the error's wording, which could name a file.
- For developers: the quick code check is now ruff, and every change on GitHub is checked automatically on a Windows machine.

## 1.0.8-alpha.3 (test version)
- The app opens on a new, empty session instead of a home page. Drop a recording anywhere on it, or use the Choose a recording button. New session, at the top of the list of sessions, leads back to it from any session. Before, there was no way back to the first page once a session was open.
- To add the coach's and the client's recordings separately, as Zoom can save them, drop both files together, pick both with the Choose a recording button (hold Ctrl to pick the second), or use the link under that button to add them one at a time.
- The Lock button is now at the bottom of the window, next to "Vault unlocked".
- In Files for ICF, when no written permission for ICF assessment is recorded, the window now says what to tick in the consent record and where to find it. A button opens the consent record there and then, and the check updates as soon as it's saved. In the consent record, the tick for the client's written permission is always shown.
- Citium Solutions Limited is now shown as the publisher, in Settings > Apps, and as the copyright holder.
- Setup's log now notes each short break in the internet connection that it rode out while downloading the speech models.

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
