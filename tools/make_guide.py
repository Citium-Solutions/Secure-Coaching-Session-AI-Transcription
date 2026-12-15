"""Builds Guide.pdf for Secure Coaching Session AI Transcription (reportlab, Carlito font)."""

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)
import html as _html
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "app"))
from pct import explain, retention_rules  # noqa: E402  the same words the app shows

OUT = str(REPO / "Guide.pdf")
ICON = str(REPO / "app" / "pct" / "resources" / "app.png")
# Carlito (Linux: fonts-crosextra-carlito), or Calibri on Windows, which has the same letter widths.
_FONTS = [("/usr/share/fonts/truetype/crosextra/", ("Carlito-Regular.ttf", "Carlito-Bold.ttf", "Carlito-Italic.ttf",
                                                    "Carlito-BoldItalic.ttf")),
          (os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts") + os.sep,
           ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"))]
F, NAMES = next(((d, n) for d, n in _FONTS if all(os.path.exists(d + f) for f in n)), (None, None))
if F is None:
    sys.exit("The guide needs the Carlito font (Linux) or Calibri (Windows).")
pdfmetrics.registerFont(TTFont("Body", F + NAMES[0]))
pdfmetrics.registerFont(TTFont("Body-Bold", F + NAMES[1]))
pdfmetrics.registerFont(TTFont("Body-Italic", F + NAMES[2]))
pdfmetrics.registerFont(TTFont("Body-BoldItalic", F + NAMES[3]))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body-Italic", boldItalic="Body-BoldItalic")

ACCENT = colors.HexColor("#22645F")
INK = colors.HexColor("#1B2430")
MUTED = colors.HexColor("#5B6472")
SOFT = colors.HexColor("#EEF4F3")

body = ParagraphStyle("body", fontName="Body", fontSize=11, leading=15.5, textColor=INK, spaceAfter=7, alignment=TA_LEFT)
lead = ParagraphStyle("lead", parent=body, fontSize=12.5, leading=17.5, textColor=MUTED, spaceAfter=10)
h1 = ParagraphStyle("h1", fontName="Body-Bold", fontSize=26, leading=30, textColor=INK, spaceAfter=2)
sub = ParagraphStyle("sub", fontName="Body", fontSize=14, leading=18, textColor=ACCENT, spaceAfter=14)
h2 = ParagraphStyle("h2", fontName="Body-Bold", fontSize=15.5, leading=20, textColor=ACCENT, spaceBefore=12, spaceAfter=6)
h3 = ParagraphStyle("h3", fontName="Body-Bold", fontSize=11.5, leading=15.5, textColor=INK, spaceBefore=4, spaceAfter=2)
quote = ParagraphStyle("quote", parent=body, fontName="Body-Italic", textColor=INK, leftIndent=0, spaceAfter=0)
small = ParagraphStyle("small", parent=body, fontSize=9.5, leading=13, textColor=MUTED)

story = []


def P(text, style=body):
    story.append(Paragraph(text, style))


def H(text):
    story.append(Paragraph(text, h2))


def step(title, text):
    story.append(KeepTogether([Paragraph(title, h3), Paragraph(text, body)]))


bullet_style = ParagraphStyle("bullet", parent=body, leftIndent=14, bulletIndent=3, spaceAfter=4)


def bullets(items, markup=False):
    """Plain-text items are escaped; markup=True keeps simple tags such as <b>."""
    for t in items:
        story.append(Paragraph(t if markup else _html.escape(t), bullet_style, bulletText="•"))
    story.append(Spacer(1, 4))


def section(sec, title=None):
    """One of the app's own explanations (pct/explain.py), so the guide and the app always agree."""
    H(title or sec["title"])
    for kind, val in sec["blocks"]:
        if kind == "p":
            P(_html.escape(val))
        elif kind == "h":
            story.append(Paragraph(_html.escape(val), h3))
        elif kind == "ul":
            bullets(val)


def boxed(paragraphs, bg=SOFT):
    t = Table([[p] for p in paragraphs], colWidths=[16.0 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LEFTPADDING", (0, 0), (-1, -1), 12),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (0, 0), 10),
                           ("BOTTOMPADDING", (0, -1), (-1, -1), 10), ("ROUNDEDCORNERS", [6, 6, 6, 6])]))
    story.append(Spacer(1, 4))
    story.append(t)
    story.append(Spacer(1, 10))


# ----------------------------------------------------------------------------- title
head = Table([[Image(ICON, width=1.6 * cm, height=1.6 * cm),
               [Paragraph("Secure Coaching Session AI Transcription", h1),
                Paragraph("A guide for coaches. Created by Panos Malakoudis, Citium Solutions", sub)]]],
             colWidths=[2.1 * cm, 13.9 * cm])
head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
story.append(head)
P("Turn recordings of your coaching sessions into transcripts on your own Windows computer. Nothing is sent "
  "online, everything is encrypted, and the transcripts follow the layout ICF asks for.", lead)

H("What it does")
P("The app listens to a recording of a session and writes down what was said. It labels each line Coach or "
  "Client and puts a timestamp at every change of speaker. You listen back, correct what it got wrong, and save "
  "the transcript as a Word document. For sessions in other languages it can also make an English translation, "
  "line by line, beside the original.")
P("Nothing about your sessions goes online. The speech recognition runs on your computer's own processor, the "
  "transcriber is blocked from the internet, and everything it keeps is encrypted with a passphrase that only you "
  "know. No recording or transcript is ever sent to a cloud service, and the people who made the app cannot see your "
  "sessions. The only thing that goes online is a check for a newer version of the app, which sends nothing about "
  "you or your sessions; you can turn it off.")

H("What you need")
P("A Windows 10 or 11 computer (64-bit). 8 GB of memory is enough for the Standard model and English translation; "
  "16 GB is more comfortable for the Highest accuracy model; with 4 to 6 GB, use the Light model. Disk space: about "
  "2.2 GB, or 7.1 GB with every optional model. You need an internet connection once, during setup, to download "
  "the app's libraries (about 185 MB) and the models (1.7 GB, plus up to 4.8 GB of optional ones). After that the "
  "app works without an internet connection.")

H("How long a transcript takes")
P("It depends on your computer, so the app measures it. During setup it times the main speech model on a short test "
  "clip and tells you how long an hour of recording will take on your computer: typically 10 to 30 minutes with the "
  "Standard model on a recent laptop, two to three times longer with Highest accuracy, and quicker with Light. Other "
  "languages take a little longer than English.")
P("When you add a recording, the app shows an estimate before it starts. While it works, it shows how far it has got "
  "and about how long is left. It learns from each transcript, so its estimates improve.")

H("Using the computer while it works")
P("The computer does not freeze, but it will be slower than usual: transcribing uses about half of the processor and "
  "2.5 to 5 GB of memory, depending on the model. The app gives your other programs priority, so you can keep "
  "working on email or documents. Avoid video calls until it has finished, because they may stutter, and start long "
  "transcriptions when you have a break.")
bullets(["Keep the app open: closing it stops the work, and you would need to start that transcription again.",
         "The app keeps the computer awake while it works. If you close the lid of a laptop, it sleeps anyway, and "
         "the work carries on when it wakes.",
         "On a laptop, plug in the charger if you can: transcribing uses a lot of power, and the app reminds you when "
         "it is running on battery."])

H("Installing")
step("Step 1. Run Setup",
     "Double-click the Setup file you downloaded (SecureCoachingTranscription-Setup, followed by the version number). "
     "Windows may show a blue box saying it protected your PC, because the app is not yet code-signed: choose More "
     "info, then Run anyway. Setup needs no administrator rights. It installs the app just for you, in your own "
     "Windows profile.")
step("Step 2. Read what Setup will do",
     "The first pages explain what Setup downloads, where from and how much (about 1.9 GB, or up to 6.7 GB with every "
     "optional model), and what it changes on your computer. Every download is checked against a published "
     "fingerprint before it is used, and nothing about you or your sessions is sent anywhere.")
step("Step 3. This computer and your languages",
     "Setup shows your computer's processor, memory, free disk space and Windows version, and what that means for "
     "the speech models. Tell it whether your sessions are all in English or also in other languages.")
step("Step 4. Choose what to install",
     "Setup ticks what it recommends for you and your computer: the Highest accuracy model (3.1 GB) and English "
     "translation (1.3 GB) if you coach in other languages and the computer can run them, and the Light model "
     "(0.5 GB) for computers with little memory or a slow processor. Each choice shows its size and what it does. "
     "You can also add a desktop shortcut and the Windows Firewall rule, explained below. You can add or remove "
     "models later, in the app, under Tools > Speech models.")
step("Step 5. Let it install",
     "Setup downloads and checks everything, showing what it is doing and how long is left. You can keep using the "
     "computer. If you stop Setup, or the connection drops, what was downloaded is kept: run Setup again and it "
     "carries on from where it stopped. At the end it measures how fast your computer runs the main model and tests "
     "everything offline, then shows how long an hour of recording will take on your computer.")
step("Updating",
     "When the app starts, it checks whether a newer version is out, and shows a notice at the top of the window if "
     "there is one; Help > Check for updates checks whenever you ask. The check sends nothing about you or your "
     "sessions, and you can turn off the check at start-up in Tools > Settings > Privacy and storage. To update, open "
     "the download page from the notice, download Setup, then run Setup and choose Update. Setup closes the app for "
     "you. If a transcription or another job is running, or a window is open in the app, it waits until that is "
     "finished. It installs "
     "over the old version and keeps your sessions, settings and speech models, and only downloads what has changed. "
     "Before version 1.0.8 the app was called Private Coaching Transcriber: Setup moves an installation under that "
     "name, with your sessions and models, to the new name.")

H("The first time you open it")
P("Three short screens explain, in plain English, what 'offline' and 'encrypted' mean, and what the app "
  "is based on. The same explanations are in this guide and in the app, under Help > How the app protects your "
  "sessions.")
P("Then the app asks you to choose a passphrase. You will type it each time you open the app. A short sentence you "
  "can remember works well. Nobody can reset it for you, including the people who made the app.")
P("Next it shows a recovery key: six groups of five letters and numbers. It is the only other way into your sessions "
  "if you forget your passphrase. Keep it away from the computer, printed and filed, or in a password manager.")
P("Finally, choose how long to keep recordings (Help me choose explains what to consider), when the app should "
  "lock itself if you leave it open, and whether it checks for a newer version when it starts.")

H("Models and updates")
P("Each model is pinned to the exact version tested with your version of the app, and checked against its "
  "published fingerprint when it is downloaded. The model manager (Tools > Speech models) never fetches an untested "
  "'latest' version: a new model can change how transcripts come out, so it arrives with a new version of the app, "
  "and the model manager and the installer then offer it as an update. As of December 2026, Whisper large-v3 turbo "
  "(the Standard model) is still the newest Whisper model that OpenAI has released to run on your own computer; its "
  "newer transcription models only run on OpenAI's servers, so they cannot be used offline.")

H("Languages")
P("The app transcribes 100 languages: the 99 that the Whisper speech models know, with Cantonese as a separate "
  "choice. Accuracy is best in widely spoken languages, such as English, Spanish, French, German, Italian, Portuguese "
  "and Greek, and lower in languages with less training material. For languages other than English, the Highest "
  "accuracy model is noticeably better.")
P("English translation works from 85 of those languages with the translation model. For the other 14 (Assamese, "
  "Basque, Faroese, Hawaiian, Latin, Maltese, Māori, Sanskrit, Shona, Tajik, Tatar, Telugu, Tibetan and Turkmen), the "
  "app can translate from the recording with the Highest accuracy or Light speech model instead, with lower quality. "
  "The app's own screens are in English.")

H("Adding a recording")
P("The app opens on a new, empty session. Drop the recording onto it, or choose Choose a file, then press Next. To "
  "start another session later, choose New session at the top of the list of sessions. The app reads most formats, including Zoom "
  "and Teams recordings, phone voice memos, MP3, M4A, WAV and MP4. If the file has video in it, only the sound is "
  "kept.")
P("The app then asks you to record consent: that your client agreed to the recording, that they know you will "
  "transcribe it with AI that runs on your own computer, and what you will use it for. If the recording is for an ICF "
  "credential application, it also asks you to confirm that you have the client's written permission, as ICF "
  "requires. This record is kept, encrypted, with the session.")
P("<b>Choose the language spoken.</b> The languages you have used before are at the top of the list, and the one "
  "you used last is already chosen. Choosing it yourself gives a more accurate transcript than letting the app guess. For languages other than English, Highest accuracy usually gives a noticeably better result, if you "
  "installed it. Say how many people speak (leave it at two for one-to-one coaching) and give the session a name. "
  "Use initials or a code rather than the client's name. The app shows how long the transcript will take on your "
  "computer before you start.")
P("If you record on Zoom, its recording settings have an option to save a separate audio file for each participant. "
  "Add the coach's and the client's files and the speaker labels will be right every time: drop or choose one, "
  "then the other, and press Next. The next page shows which file is which.")
P("When the transcript is ready, the original file is still where you saved it. The app keeps its own encrypted "
  "copy and offers to delete the original. Zoom saves recordings in your Documents folder, which is often synced to "
  "OneDrive, so this is worth doing. OneDrive can keep earlier versions and deleted files for a while, so also "
  "empty its recycle bin if the recording was synced.")

H("The five steps of a session")
P("When you open a session, a row of five steps runs across the top. Each shows whether it is done. Click a step to "
  "see what to do there:")
bullets(["<b>1. Transcribe</b>: the app writes down what was said. You can name the speakers or transcribe again.",
         "<b>2. Check and correct</b>: listen to the recording and correct the transcript, then mark it as checked.",
         "<b>3. Translate</b>: for sessions in other languages, make and check the English version. English sessions "
         "skip this step.",
         "<b>4. Anonymised copy</b>: optional, and not something ICF asks for. See below.",
         "<b>5. Share files</b>: save the files for ICF or a mentor coach, and see the copies you have saved."],
        markup=True)
P("Everything else is in the menus at the top of the window. <b>Session</b>: New session (Ctrl+N), the open "
  "session's commands, such as naming the speakers, transcribing again or deleting it, then Lock (Ctrl+L) and "
  "Exit. <b>Tools</b>: Settings, the speech models and the privacy check. <b>Help</b>: this guide (F1), the "
  "explanations of how the app protects your sessions, Check for updates, and About. Lock is also at the bottom of "
  "the window.")

H("Naming and labelling sessions")
P("Next to each session's name is a label: a few words you will recognise it by, such as For my PCC application or "
  "Mentor coaching. Click <b>Add a label</b> (or the label itself) to change the name and the label, or right-click "
  "the session in the list. The label shows under the name in the list, and Search finds it. Names and labels are "
  "stored encrypted, with the session. Initials or a code are safer than a client's full name.")

H("Checking and correcting the transcript")
P("Automatic transcripts always need some correcting, and ICF needs a word-for-word transcript. Go to step 2 and work "
  "through the transcript with the recording playing. <b>To correct a line, double-click it</b>, or select it and "
  "start typing; a pencil appears at the end of a line when you point at it. Press Enter to keep the change or Esc "
  "to cancel. Changes are saved straight away, and the bottom of the window confirms it. Double-click a time to hear "
  "that moment. Ctrl+Space plays and pauses, and Ctrl+Left and Ctrl+Right jump five seconds back or forward.")
P("<b>Following along.</b> As the recording plays, the word being spoken is highlighted, and the transcript scrolls "
  "to keep it about a third of the way down the window, so you can see what is coming. If you scroll yourself, the "
  "Follow button switches off so the page stays where you put it; press play or Follow to pick up again. "
  "Ctrl+click any word to play from that word. Transcripts made with version 1.0.5 or later know when each word was "
  "spoken; in older ones the app estimates it within each line, so the highlight can run a little ahead or behind.")
P("The app works out which voice is the coach, because the coach usually asks more questions and speaks less, and "
  "asks you to confirm. If it has them the wrong way round, choose Swap Coach and Client in step 2. To fix a single "
  "line, double-click its speaker. Right-click a line to join it with the one above, add a line or delete one. Find "
  "(Ctrl+F) highlights every line that contains a word.")
P("The line at the bottom is for your own reflection and for mentor coaching. <b>Share of the words spoken</b> "
  "shows how the talking was shared out, counted in words (the coloured bar shows the same); if the numbers look the "
  "wrong way round, check that Coach and Client are not swapped. When you have checked the whole transcript, choose "
  "<b>Mark as checked</b>.")

H("English translations")
P("ICF asks for a transcript in the language of the session. If ICF does not assess in that language, it also asks "
  "for an English transcript. A mentor coach who does not speak the language will need one too.")
P("For a session in another language, go to step 3 and choose <b>Translate to English</b> once you have checked "
  "the transcript. A "
  "translation model on your computer translates the transcript line by line, as you corrected it, and the English "
  "appears beside each line with the same times and speakers. An hour's session usually takes a few minutes. If you did "
  "not install the translation model, open Tools > Speech models.")
P("Check the English as carefully as the original, and correct it where needed. Machine translation can turn names "
  "into English ones (Μαρία may become Mary), so put those back if you want the original. If you change a line of "
  "the original after it was translated, the English for that line turns amber; right-click it and choose Translate "
  "this line again. When you are happy with it, choose <b>Mark the English as checked</b>.")

H("Anonymised copy (optional)")
P("This is not an ICF requirement: ICF needs the word-for-word transcript. An anonymised copy is for sharing a "
  "session more widely, for example with a supervisor or for training. In step 4, <b>Make an anonymised copy</b> "
  "saves the transcript as a file with names and other details that could identify your client replaced: for "
  "example Maria becomes [name] and an email address becomes [email]. The app suggests the names and places it "
  "noticed and shows an example; you tick what to replace and can add your own words, such as the client's employer. "
  "Your transcript in the app is not changed. Read the copy before you share it.")

H("Sharing files with ICF or a mentor coach")
P("Step 5, <b>Files for ICF or a mentor coach</b>, checks the session against ICF's published rules for performance "
  "evaluations, then saves what ICF asks for: the recording, sound only, as one MP3 under 95 MB; the word-for-word "
  "transcript as a Word document, with Coach and Client on separate lines and a timestamp at every change of speaker; "
  "and the English transcript if you include it. It tells you plainly what is not ready yet, such as a recording "
  "outside 20 to 60 minutes, a transcript you have not checked, or no written permission on record. If you have the "
  "client's written permission but haven't recorded it, choose Update the consent record under that line, tick "
  "Written permission from the client for ICF assessment is on file, and save. A mentor coach needs the same files.")
P("<b>Other formats</b> saves other kinds of copy: the transcript as plain text, the English translation, both side "
  "by side, or the recording as an MP3. File names use only letters and numbers, as ICF asks.")
P("<b>Files you save are not encrypted.</b> Inside the app everything is encrypted. Files you save in step 5 (or an "
  "anonymised copy) are ordinary files outside the app, so anyone who can open that folder can read them. The app "
  "says so each time, and step 5 lists the copies you have saved, with <b>Show in folder</b> and <b>Delete these "
  "copies</b>, which overwrites them before deleting. Delete copies once they have been submitted or reviewed. The app "
  "warns you if you choose a folder that is synced to OneDrive, Dropbox, Google Drive or iCloud.")
P("ICF's requirements change from time to time, so check them before you submit. From 1 April 2027 ICF no longer "
  "asks ACC and PCC portfolio applicants for recordings, because a mentor coaching review replaces them. MCC "
  "applicants still submit recordings, and mentor coaches still observe recorded sessions.")

section(explain.OFFLINE)
section(explain.FIREWALL)
section(explain.ENCRYPTION)
section(explain.SOURCES)
section(explain.RETENTION)
P("<b>The main rules, by region.</b> In the app, Help me choose (next to the retention setting) shows these for "
  "where you and your clients are:")
bullets([f"{name}: {rule}" for _k, name, rule in retention_rules.REGIONS if _k != "other"])

H("Wording you could add to your coaching agreement")
P("Clients find it reassuring to know in plain words what happens to a recording. You could adapt this:")
boxed([Paragraph("“With your agreement, I may record some of our sessions for my own development, for mentor "
                 "coaching or supervision, or for an ICF credential application. I transcribe recordings with AI "
                 "software that runs on my own computer: it sends nothing about our sessions over the internet, the AI "
                 "does not learn from our sessions, and everything is stored encrypted. I delete "
                 "recordings after [90 days], or sooner if you ask. I will not share a recording or transcript with "
                 "anyone without your written agreement for that specific purpose.”", quote)])
P("Replace [90 days] with the period you chose in the app.", small)

H("When something goes wrong")
step("I forgot my passphrase", "On the unlock screen choose Use my recovery key instead, then set a new passphrase. "
     "Without the passphrase or the recovery key, nobody can open your sessions.")
step("Transcription is slow", "The app shows how long is left. Long sessions on older computers can take more than "
     "an hour: leave the app open and the laptop plugged in. The Light model takes about half the time but is less "
     "accurate. Tools > Settings > Models shows this computer's measured speed for each model.")
step("The speakers are muddled", "Use Swap Coach and Client, or change single lines. If the number of people was "
     "wrong, choose Transcribe again from the menu with three dots. Separate files from Zoom avoid the problem.")
step("The language was wrong", "Choose Transcribe again from the menu with three dots and pick the right language.")
step("There is no sound", "Check the computer's volume and which speakers or headphones Windows is using.")
step("Setup will not run, or stops", "If Windows says it protected your PC, choose More info, then Run anyway. Some "
     "work computers block installers, PowerShell or downloads: ask your IT team. Setup downloads, once, from "
     "python.org, pypi.org and files.pythonhosted.org, github.com, and Hugging Face (huggingface.co and its download "
     "servers at hf.co). If it stops part way, run it again: it carries on from where it stopped. It keeps a log, "
     "setup-log.txt, in the app's folder.")
step("Uninstalling", "Open Windows Settings, then Apps, then Installed apps, and choose Uninstall for Secure Coaching "
     "Session AI Transcription, or run Setup again and choose Uninstall. You choose whether to keep your encrypted sessions, so they are still there if you install the "
     "app again, or delete them for good. Files you saved outside the app are not touched. If you added the firewall "
     "rule, Windows asks for permission to remove it.")

H("Credits")
P("Secure Coaching Session AI Transcription was created by Panos Malakoudis, Citium Solutions "
  "(<a href='https://www.citiumsolutions.co.uk'>www.citiumsolutions.co.uk</a>).", small)
P("Built on open-source software and models: OpenAI's Whisper speech models and Meta's M2M100 translation model, "
  "run through faster-whisper and CTranslate2; speech detection and speaker separation with Silero VAD, pyannote and "
  "NVIDIA NeMo TitaNet, run through sherpa-onnx; and Qt for the interface. Full details are under About and "
  "licences in the app.", small)


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Body", 9)
    canvas.setFillColor(MUTED)
    canvas.drawString(2.5 * cm, 1.3 * cm, "Secure Coaching Session AI Transcription: a guide for coaches. Panos Malakoudis, "
                                          "www.citiumsolutions.co.uk")
    canvas.drawRightString(A4[0] - 2.5 * cm, 1.3 * cm, f"Page {doc.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=2.5 * cm, rightMargin=2.5 * cm, topMargin=2.2 * cm,
                        bottomMargin=2.2 * cm, title="Secure Coaching Session AI Transcription: a guide for coaches",
                        author="Panos Malakoudis", subject="Installing and using Secure Coaching Session AI Transcription")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
