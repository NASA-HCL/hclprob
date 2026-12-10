"""Explainable triage and evidence-ranked retrieval for a small IT help desk."""
import re
import os
from textwrap import shorten
from collections import Counter
from functools import lru_cache
from pathlib import Path

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


SERVICES = {
    "VPN": ("vpn", "remote access", "branch tunnel", "anyconnect"),
    "Email": ("email", "outlook", "webmail", "mailbox", "exchange online"),
    "Printing": ("printer", "print queue", "printing"),
    "Access": ("account locked", "locked out", "mfa", "authenticator", "shared folder", "sign-in screen",
               "okta", "active directory", "aws console", "snowflake"),
    "Wi-Fi": ("wi-fi", "wifi", "wireless", "access point"),
    "Files": ("cloud drive", "sync client", "cloud storage", "drive client"),
    "Database": ("database", "postgres", "postgresql", "redis", "sqlalchemy", "queuepool"),
    "ERP / Finance": ("sap", "abap", "s/4hana"),
    "Cloud Infrastructure": ("kubernetes", "aws ec2", "api gateway", "nginx", "kafka", "customer portal", "catalog search", "field dispatch"),
    "CI/CD & DevOps": ("jenkins", "github actions", "docker desktop"),
    "Collaboration": ("jira", "slack", "microsoft teams", "zoom", "confluence"),
    "Endpoint / Hardware": ("docking station", "bitlocker", "laptop battery"),
    "HR Portal": ("workday", "hr portal"),
    "ITSM": ("servicenow",),
    "Network": ("sftp", "vpc firewall", "network firewall"),
    "Data Platform": ("airflow", "power bi", "data pipeline"),
}
CATEGORIES = {"VPN": "Network access", "Wi-Fi": "Network access", "Email": "Collaboration",
              "Printing": "Workplace devices", "Access": "Identity and permissions", "Files": "Storage"}
CATEGORIES.update({s: s for s in SERVICES if s not in CATEGORIES})


def canonical_service(row):
    app_map = {"Aruba Wi-Fi": "Wi-Fi", "Print Server": "Printing"}
    service_map = {"Email & Messaging": "Email", "Corporate VPN": "VPN", "SSO / IAM": "Access"}
    return app_map.get(row["application"], service_map.get(row["affected_service"], row["affected_service"]))
SYMPTOMS = {
    "password change": ("password change", "changed my password", "password reset", "reset my password", "new password",
                        "changed the password", "password was changed", "password has changed"),
    "repeated prompts": ("keeps asking", "keeps prompting", "repeatedly asks", "repeated sign-in", "prompts for credentials",
                         "sign in repeatedly", "sign in again and again", "sign in loop", "sign in over and over"),
    "outage": ("everyone", "entire branch", "whole office", "whole branch", "all users", "entire office"),
    "expired certificate": ("certificate expired", "expired certificate", "certificate has expired", "certificate is expired"),
    "quota": ("quota", "mailbox is full", "storage is full", "drive is full"),
    "offline mode": ("working offline", "work offline", "offline mode"),
    "stalled queue": ("stuck in the print queue", "stuck in queue", "jobs stuck", "stalled job", "print queue is stuck"),
    "paper jam": ("paper jam", "blocked paper path", "paper is jammed"),
    "address change": ("address changed", "address has changed", "address was changed", "address change", "new ip address"),
    "lockout": ("account locked", "locked out", "too many failed attempts", "account is locked"),
    "mfa device": ("new phone", "replaced my phone", "replaced their phone", "replacement phone"),
    "permission": ("access denied", "permission denied", "missing permission"),
    "sync paused": ("sync paused", "sync is paused", "paused sync"),
    "connection pool exhaustion": ("too many clients", "connection pool exhausted", "queuepool", "no db connections available"),
}
CUTOFF = 55


def hits(text, phrases):
    return any(re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", text, re.I) for p in phrases)


def signals(text):
    # Sign-in, sign in and sign‑in describe the same action in user reports.
    normalized = re.sub(r"(?i)\bsign[\-‐‑– ]in\b", "sign in", text)
    clues = {label for label, phrases in SYMPTOMS.items()
             if hits(normalized, (phrase.replace("sign-in", "sign in") for phrase in phrases))}
    codes = re.findall(r"\b(?:aadsts\d+|(?:error|http)\s+\d{3,5}|[a-z]+_[a-z]+(?:_[a-z]+)+)\b", text, re.I)
    return clues | {c.lower() for c in codes}


def display_title(ticket):
    return ticket["title"] or shorten(ticket["description"], width=80, placeholder="…") or "IT issue"


def triage(title, description, scope="Unknown", work="Unknown"):
    text = title + " " + description
    named = [s for s, phrases in SERVICES.items() if hits(title, phrases)]
    if not named:
        named = [s for s, phrases in SERVICES.items() if hits(description, phrases)]
    if set(named) == {"Email", "Access"} and hits(text, ("outlook", "webmail", "mailbox", "exchange online")):
        named = ["Email"]
    service = named[0] if len(named) == 1 else "Unknown"
    if scope == "Unknown":
        if hits(text, SYMPTOMS["outage"]):
            scope = "Multiple people"
        elif hits(text, ("just me", "only me", "only my laptop")):
            scope = "One person"
    if work == "Unknown":
        if hits(text, ("can't work", "cannot work", "can't start", "cannot start", "work is blocked", "no workaround")):
            work = "Blocked"
        elif hits(text, ("can still work", "can use the web portal", "have a workaround")):
            work = "Workaround available"
    levels = {("Multiple people", "Blocked"): "High", ("One person", "Blocked"): "Medium",
              ("Multiple people", "Workaround available"): "Medium", ("One person", "Workaround available"): "Low"}
    priority = levels.get((scope, work), "Urgency unknown")
    return {"service": service, "category": CATEGORIES.get(service, "Needs review"),
            "classification_confidence": "High" if service != "Unknown" else "Low",
            "priority": priority, "reason": f"Affected users: {scope}. Work impact: {work}.",
            "symptoms": sorted(signals(text))}


MODEL = "sentence-transformers/all-MiniLM-L6-v2"
CACHE = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".cache") / "HCLTicketAssistant" / "models"


@lru_cache(maxsize=1)
def encoder():
    if (CACHE / "ready").exists():
        try:
            from fastembed import TextEmbedding
            return TextEmbedding(model_name=MODEL, cache_dir=str(CACHE), local_files_only=True, threads=2)
        except (ImportError, OSError, ValueError, RuntimeError):
            return None
    return None


@lru_cache(maxsize=512)
def embedding(text):
    return next(encoder().embed([text]))


def diagnostic_phrases(text):
    words = re.findall(r"[\w-]+", text.lower())
    return {f"{a} {b}" for a, b in zip(words, words[1:])
            if a not in ENGLISH_STOP_WORDS and b not in ENGLISH_STOP_WORDS}


def rank(title, description, assessment, history, feedback=None):
    if not history:
        return []
    query = (title + " " + description).strip()
    documents = [" ".join(filter(None, (r["title"], r["description"], r.get("details", {}).get("symptoms"))))
                 for r in history]
    vect = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, strip_accents="unicode")
    matrix = vect.fit_transform(documents)
    lexical = cosine_similarity(vect.transform([query]), matrix)[0]
    semantic = None
    if encoder() is not None:
        semantic = cosine_similarity([embedding(query)], [embedding(d) for d in documents])[0]
    found = []
    query_signals = set(assessment["symptoms"])
    phrases = [diagnostic_phrases(document) for document in documents]
    frequencies = Counter(p for case in phrases for p in case)
    # A product name (e.g. "remote access") already counts as service evidence.
    service_phrases = {p for names in SERVICES.values() for name in names for p in diagnostic_phrases(name)}
    query_phrases = diagnostic_phrases(query) - service_phrases
    for i, row in enumerate(history):
        same_service = assessment["service"] == row["service"] != "Unknown"
        shared = sorted(query_signals & signals(documents[i]))
        rare = sorted(p for p in query_phrases & phrases[i] if frequencies[p] <= max(1, len(history) // 20))
        # A rare phrase supports a case only when it also matches the identified service.
        if same_service:
            shared.extend(p for p in rare[:2] if p not in shared)
        words = float(lexical[i])
        similarity = words if semantic is None else (words + max(0, float(semantic[i]))) / 2
        votes = (feedback or {}).get(row["id"], 0)
        # When no app was named, two independent symptom clues can support a
        # tentative match. Rare wording alone never earns this bonus.
        context_points = 27 if same_service else 0
        if assessment["service"] == "Unknown" and len(shared) >= 2:
            context_points = 18
        score = round(context_points + 40 * bool(shared) + 33 * similarity + max(-6, min(6, votes)))
        if score < CUTOFF or (not same_service and assessment["service"] != "Unknown"):
            continue
        reasons = ([row["service"]] if same_service else []) + shared
        found.append({"source": row["id"], "external_id": row.get("external_id"), "score": min(100, score), "title": display_title(row),
                      "service": row["service"], "excerpt": row["resolution"],
                      "why": ", ".join(reasons) or "Issue wording matches", "description": row["description"],
                      "symptoms": row.get("details", {}).get("symptoms", "")})
    return sorted(found, key=lambda item: (-item["score"], item["source"]))[:3]
