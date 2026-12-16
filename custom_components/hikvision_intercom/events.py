"""What the door station reports on its alarm channel, as the events of the entities."""

from __future__ import annotations

from typing import Any

from aiohikvision.sdk.alarms import (
    DeviceAlarm,
    DocumentAlarm,
    IntercomNotice,
    IntercomRecord,
    NoticeCode,
    PortAlarm,
    RawAlarm,
    RecordCode,
)

from .const import (
    EVENT_DISMISS,
    EVENT_MOTION,
    EVENT_RING,
    EVENT_TAMPER,
    EVENT_UNLOCK,
)

CALL_ENDED_STATUSES = ("hangup", "end", "idle", "ended", "dismiss", "cancel")
CALL_ANSWERED_STATUSES = ("oncall", "talking", "answer")


def event_of(alarm: PortAlarm) -> dict[str, Any] | None:
    """Return the event an alarm is for the entities; None for one they do not show."""
    match alarm:
        case IntercomNotice(code=NoticeCode.RINGING):
            return {"event": EVENT_RING}
        case IntercomNotice(code=NoticeCode.CALL_DISMISSED):
            return {"event": EVENT_DISMISS}
        case IntercomNotice(code=NoticeCode.TAMPER | NoticeCode.MODULE_TAMPER):
            return {"event": EVENT_TAMPER}
        case IntercomRecord(code=RecordCode.UNLOCKED):
            return {"event": EVENT_UNLOCK, "door": alarm.door}
        case DeviceAlarm(type="vmd"):
            return {"event": EVENT_MOTION}
        case DeviceAlarm(type="tamperdetection"):
            return {"event": EVENT_TAMPER}
        case DocumentAlarm() if alarm.event.is_active:
            return _event_of_document(alarm)
    return None


def describe(alarm: PortAlarm) -> str:
    """Name an alarm for the log, without its content: it may hold a name, a card or a face."""
    match alarm:
        case DocumentAlarm() | DeviceAlarm():
            detail = alarm.type
        case IntercomNotice() | IntercomRecord() | RawAlarm():
            detail = f"code {alarm.code:#x}"
        case _:
            detail = f"code {alarm.major:#x}/{alarm.minor:#x}"
    return f"{type(alarm).__name__} ({detail})"


def _event_of_document(alarm: DocumentAlarm) -> dict[str, Any] | None:
    """Return the event of an ISAPI document, by the words in its type: they vary by firmware."""
    kind = alarm.type.lower()
    if any(word in kind for word in ("call", "ring", "sip", "doorbell")):
        status = (_find(alarm.event.document, "status") or "").lower()
        if status in CALL_ENDED_STATUSES or status in CALL_ANSWERED_STATUSES:
            return {"event": EVENT_DISMISS}
        return {"event": EVENT_RING}
    if "motion" in kind or kind == "vmd":
        return {"event": EVENT_MOTION}
    if "tamper" in kind or "dismant" in kind:
        return {"event": EVENT_TAMPER}
    if "unlock" in kind or "door" in kind:
        door = _find(alarm.event.document, "doorNo")
        return {"event": EVENT_UNLOCK, "door": int(door) if door and door.isdecimal() else None}
    return None


def _find(document: Any, key: str) -> str | None:
    """Return the first value of a key, at any depth of a JSON or XML document."""
    if isinstance(document, dict):
        if key in document and not isinstance(document[key], dict | list):
            return str(document[key])
        children = list(document.values())
    elif isinstance(document, list):
        children = document
    elif hasattr(document, "walk"):
        return next((node.value for node in document.walk(key) if node.value), None)
    else:
        return None
    return next((found for child in children if (found := _find(child, key)) is not None), None)
