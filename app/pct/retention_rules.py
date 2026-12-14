"""General information to help a coach choose how long to keep recordings. Not legal advice.

No data protection law sets a fixed number of days for coaching recordings, so the suggestion is based on
what the recordings are for. Where the coach and their clients are decides which rules to read.
"""

from __future__ import annotations

# (key, name, what applies there)
REGIONS = [
    ("uk", "United Kingdom",
     "UK GDPR and the Data Protection Act 2018; the regulator is the Information Commissioner's Office "
     "(ico.org.uk). There is no fixed period: keep personal data no longer than you need it, and be able to "
     "explain why."),
    ("eu", "A country in the EU or EEA",
     "The EU GDPR, plus each country's own data protection law (in Greece, for example, Law 4624/2019); the "
     "regulator is your national data protection authority. There is no fixed period: keep personal data no "
     "longer than necessary for its purpose."),
    ("ch", "Switzerland",
     "The Federal Act on Data Protection (revised in 2023); the regulator is the FDPIC. Personal data must be "
     "destroyed or anonymised once it is no longer needed."),
    ("us", "United States",
     "There is no single national privacy law. Some states have their own, mostly for larger businesses. Laws "
     "on recording calls differ from state to state, and some require everyone on the call to agree."),
    ("ca", "Canada",
     "PIPEDA, and provincial laws such as Quebec's Law 25: keep personal information only as long as it is "
     "needed for its purpose, then destroy, erase or anonymise it."),
    ("au", "Australia",
     "The Privacy Act 1988 (the Australian Privacy Principles): destroy or de-identify personal information "
     "you no longer need. Many small businesses are exempt from the Act, but its principles are still good "
     "practice."),
    ("nz", "New Zealand",
     "The Privacy Act 2020: do not keep personal information for longer than it is needed (principle 9); the "
     "regulator is the Office of the Privacy Commissioner."),
    ("other", "Somewhere else",
     "Check your country's data protection law and regulator. Most countries now have one, and they generally "
     "say to keep personal data no longer than needed."),
]
NAMES = {k: n for k, n, _ in REGIONS}
RULES = {k: r for k, _, r in REGIONS}

# What the recording is for -> (days to suggest, why)
PURPOSES = [
    ("reflection", "My own reflection and development", 30,
     "for your own reflection, a recording is rarely needed once you have checked the transcript"),
    ("mentor", "Mentor coaching or supervision", 90,
     "for mentor coaching or supervision, keep it until that piece of work is finished (longer if it runs "
     "longer)"),
    ("icf", "An ICF credential application", 365,
     "for an ICF credential application, keep it until your credential is awarded: ICF asks applicants to keep "
     "a copy of what they submit"),
]


def notes(coach: str, clients: list[str]) -> list[str]:
    """What to look at, given where the coach and the clients are."""
    out = []
    if coach:
        out.append(f"Where you are ({NAMES.get(coach, coach)}): {RULES.get(coach, '')}")
    others = [c for c in clients if c and c != coach]
    if "uk" in others:
        out.append("Because you coach clients in the United Kingdom, the UK GDPR can apply to you too, even "
                   "though you are based elsewhere.")
    if "eu" in others:
        out.append("Because you coach clients in the EU or EEA, the EU GDPR can apply to you too, even though "
                   "you are based elsewhere.")
    if "ch" in others:
        out.append("Switzerland's law also covers processing that affects people in Switzerland when it is done "
                   "from abroad.")
    if "us" in clients:
        out.append("For clients in the United States, check the recording rules in their state as well as "
                   "yours: some states require everyone on the call to agree.")
    rest = [c for c in others if c in ("ca", "au", "nz", "other")]
    if rest:
        out.append("For clients in " + ", ".join(NAMES[c] if c != "other" else "other countries" for c in rest)
                   + ", check whether their local rules on data protection and on recording conversations "
                   "apply to you.")
    out.append("A sponsoring organisation or a coaching platform you work through may also set the period in "
               "its contract. Where several rules apply, follow the strictest.")
    return out


def suggest(purposes: list[str]) -> tuple[int, str]:
    """The suggested number of days and the reason, from what the recordings are used for."""
    chosen = [p for p in PURPOSES if p[0] in purposes]
    if not chosen:
        return 90, "a common starting point; choose what fits your own practice"
    days = max(p[2] for p in chosen)
    reasons = [p[3] for p in chosen if p[2] == days]
    return days, reasons[0]
