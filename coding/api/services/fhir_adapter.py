"""FHIR R4 DocumentReference and direct encounter payload adapter."""
import base64
import binascii
from datetime import date, datetime, timezone
from typing import Any

class FeedError(ValueError):
    pass

def _date(value: Any):
    if not value: return None
    try: return date.fromisoformat(str(value)[:10])
    except ValueError as exc: raise FeedError(f"Invalid date: {value}") from exc

def parse_encounter_feed(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict): raise FeedError("JSON object required")
    if payload.get("resourceType") == "Bundle":
        entries = payload.get("entry") or []
        if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
            raise FeedError("Bundle entry must be a list of objects")
        docs = [e.get("resource", {}) for e in entries if isinstance(e.get("resource"), dict) and e["resource"].get("resourceType") == "DocumentReference"]
        if not docs: raise FeedError("Bundle has no DocumentReference")
        payload = docs[0]
    if payload.get("resourceType") == "DocumentReference":
        subject_data = payload.get("subject") or {}
        context = payload.get("context") or {}
        if not isinstance(subject_data, dict) or not isinstance(context, dict): raise FeedError("DocumentReference subject and context must be objects")
        subject = subject_data.get("reference", "")
        period = context.get("period") or {}
        if not isinstance(period, dict): raise FeedError("DocumentReference context.period must be an object")
        authors = payload.get("author") or [{}]
        if not isinstance(authors, list) or any(not isinstance(x, dict) for x in authors): raise FeedError("DocumentReference author must be a list of objects")
        author = authors[0] if authors else {}
        display = author.get("display", "") if isinstance(author, dict) else ""
        role = "physician" if any(x in display.lower() for x in ("physician", "doctor", "md")) else "other"
        pieces = []
        contents = payload.get("content", [])
        if not isinstance(contents, list) or any(not isinstance(x, dict) for x in contents): raise FeedError("DocumentReference content must be a list of objects")
        for content in contents:
            attachment = content.get("attachment", {})
            if not isinstance(attachment, dict): raise FeedError("DocumentReference attachment must be an object")
            if attachment.get("data"):
                try: pieces.append(base64.b64decode(attachment["data"], validate=True).decode("utf-8"))
                except (binascii.Error, UnicodeDecodeError, ValueError) as exc: raise FeedError("Invalid base64 note content") from exc
            elif attachment.get("url"):
                pieces.append(str(attachment["url"]))
        note_text = "\n".join(pieces)
        encounter = {"patient_ref": subject, "setting": "inpatient" if period.get("end") else "outpatient", "admit_date": _date(period.get("start")), "discharge_date": _date(period.get("end")), "dos": _date(period.get("start") or payload.get("date")), "payer": "unknown"}
        notes = [{"author_role": role, "text": note_text, "signed_at": payload.get("date")}]
    else:
        encounter = dict(payload.get("encounter", payload))
        notes = payload.get("notes", [])
        for key in ("dos", "admit_date", "discharge_date"):
            encounter[key] = _date(encounter.get(key))
    required = ("patient_ref", "setting", "dos", "payer")
    if any(not encounter.get(k) for k in required): raise FeedError("Missing encounter fields")
    if not isinstance(notes, list): raise FeedError("notes must be a list")
    return {"encounter": encounter, "notes": notes}

def to_fhir_document_reference(encounter, note):
    return {"resourceType": "DocumentReference", "status": "current", "subject": {"reference": encounter.patient_ref}, "date": note.signed_at.isoformat(), "context": {"period": {"start": encounter.admit_date.isoformat() if encounter.admit_date else encounter.dos.isoformat(), "end": encounter.discharge_date.isoformat() if encounter.discharge_date else None}}, "content": [{"attachment": {"contentType": "text/plain", "data": base64.b64encode(note.text.encode()).decode()}}]}
