"""Bounded, offline email parsing and deterministic advisory risk rules."""

from __future__ import annotations

from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses
import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit

RULESET_VERSION = "ruleset-1.0.0"
MAX_MESSAGE_BYTES = 5 * 1024 * 1024
MAX_MIME_PARTS = 100
MAX_BODY_CHARS = 1_000_000
MAX_URLS = 100
MAX_ATTACHMENTS = 50

URL_PATTERN = re.compile(r"(?i)\bhttps?://[^\s<>\"']{1,2048}")
URL_TRAILING_PUNCTUATION = ".,;:!?)]}>'\""
URGENCY_TERMS = re.compile(r"\b(urgent|immediately|act now|account suspended|final warning|within 24 hours)\b", re.I)
CREDENTIAL_TERMS = re.compile(
    r"\b(password|passcode|one[- ]time code|verify your account|sign in|login credentials|payment details)\b",
    re.I,
)
DANGEROUS_EXTENSIONS = {".exe", ".scr", ".js", ".vbs", ".bat", ".cmd", ".ps1", ".hta", ".iso", ".img"}


class EmailParseError(ValueError):
    """Raised when a message exceeds safe parsing bounds or cannot be parsed."""


@dataclass(frozen=True)
class ParsedEmail:
    sender_address: str
    subject: str
    body_text: str | None
    urls: list[str]
    safe_metadata: dict[str, Any]


@dataclass(frozen=True)
class RiskResult:
    score: int
    category: str
    evidence: list[str]
    ruleset_version: str = RULESET_VERSION


def classify_score(score: int, medium_threshold: int = 30, critical_threshold: int = 70) -> str:
    if not 0 < medium_threshold < critical_threshold <= 100:
        raise ValueError("Thresholds must satisfy 0 < medium < critical <= 100")
    bounded = min(100, max(0, score))
    return "Critical" if bounded >= critical_threshold else "Medium" if bounded >= medium_threshold else "Low"


def extract_urls(text: str | None) -> list[str]:
    if not text:
        return []
    matches: list[str] = []
    for match in URL_PATTERN.finditer(text[:MAX_BODY_CHARS]):
        value = match.group(0).rstrip(URL_TRAILING_PUNCTUATION)
        if value and value not in matches:
            matches.append(value)
        if len(matches) >= MAX_URLS:
            break
    return matches


def _addresses(header_value: str | None) -> list[str]:
    return [address[:320] for _, address in getaddresses([str(header_value or "")]) if address][:10]


def _safe_header(value: str, limit: int = 512) -> str:
    # Remove control characters except horizontal/vertical whitespace used in folded headers.
    return "".join(ch for ch in value if ch.isprintable() or ch in "\t ")[:limit]


def parse_eml(raw: bytes) -> ParsedEmail:
    if len(raw) > MAX_MESSAGE_BYTES:
        raise EmailParseError("The .eml message exceeds the 5 MB size limit.")
    try:
        message = BytesParser(policy=policy.default).parsebytes(raw, headersonly=False)
        parts = list(message.walk())
        if len(parts) > MAX_MIME_PARTS:
            raise EmailParseError("The .eml message contains too many MIME parts.")

        from_addresses = _addresses(message.get("From"))
        sender = from_addresses[0] if from_addresses else ""
        body_parts: list[str] = []
        attachments: list[dict[str, Any]] = []
        total_body_chars = 0
        for part in parts:
            if part.is_multipart():
                continue
            disposition = part.get_content_disposition()
            filename = part.get_filename()
            if disposition == "attachment" or filename:
                if len(attachments) >= MAX_ATTACHMENTS:
                    continue
                payload = part.get_payload(decode=True) or b""
                safe_name = str(filename or "attachment")
                safe_name = safe_name.replace("\\", "/").rsplit("/", 1)[-1][:255]
                attachments.append(
                    {
                        "filename": _safe_header(safe_name, 255),
                        "content_type": _safe_header(part.get_content_type(), 128),
                        "disposition": _safe_header(disposition or "inline", 32),
                        "size_bytes": min(len(payload), MAX_MESSAGE_BYTES),
                        "source": "eml.mime_attachment_metadata",
                    }
                )
                continue
            if part.get_content_type() != "text/plain":
                continue
            try:
                content = part.get_content()
            except (LookupError, UnicodeError, ValueError):
                continue
            if not isinstance(content, str):
                continue
            remaining = MAX_BODY_CHARS - total_body_chars
            if remaining <= 0:
                break
            body_parts.append(content[:remaining])
            total_body_chars += min(len(content), remaining)

        body = "\n".join(body_parts).strip() or None
        urls = extract_urls(body)
        headers: dict[str, Any] = {}
        for header_name, metadata_name in (
            ("Date", "date"),
            ("Message-ID", "message_id"),
            ("Return-Path", "return_path"),
            ("Authentication-Results", "authentication_results"),
            ("Received-SPF", "received_spf"),
        ):
            value = message.get(header_name)
            if value is not None:
                headers[metadata_name] = _safe_header(str(value))
        reply_to = _addresses(message.get("Reply-To"))
        return ParsedEmail(
            sender_address=sender,
            subject=_safe_header(str(message.get("Subject", "")), 998),
            body_text=body,
            urls=urls,
            safe_metadata={
                "source": "eml",
                "header_provenance": "eml.header",
                "subject_provenance": "eml.header.Subject",
                "body_provenance": "eml.mime.text_plain",
                "url_provenance": ["eml.mime.text_plain"] * len(urls),
                "sender_domain": sender.rsplit("@", 1)[-1].lower() if "@" in sender else None,
                "reply_to_addresses": reply_to,
                "reply_to_provenance": "eml.header.Reply-To",
                "headers": headers,
                "attachments": attachments,
            },
        )
    except EmailParseError:
        raise
    except Exception as exc:
        raise EmailParseError("The .eml message could not be parsed safely.") from exc


def _host_flags(url: str) -> list[tuple[int, str]]:
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").rstrip(".").lower()
    except ValueError:
        return [(20, "URL has an invalid authority section")]
    if not host:
        return [(20, "URL has no hostname")]
    flags: list[tuple[int, str]] = []
    if parsed.scheme.lower() == "http":
        flags.append((25, "URL uses unencrypted HTTP"))
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        flags.append((30, "URL uses a literal IP address"))
    if "xn--" in host:
        flags.append((25, "URL hostname contains an internationalized punycode label"))
    if len(host) > 60:
        flags.append((15, "URL hostname is unusually long"))
    return flags


def score_email(
    *,
    sender_address: str,
    subject: str,
    body_text: str | None,
    urls: list[str],
    safe_metadata: dict[str, Any] | None = None,
    medium_threshold: int = 30,
    critical_threshold: int = 70,
) -> RiskResult:
    """Apply one maximum-weight signal per rule family, then clamp to 0–100."""
    metadata = safe_metadata or {}
    evidence: list[str] = []
    contributions: list[int] = []
    credential_source = "subject" if CREDENTIAL_TERMS.search(subject) else "body_text" if CREDENTIAL_TERMS.search(body_text or "") else None
    if credential_source:
        contributions.append(30)
        source = metadata.get("subject_provenance" if credential_source == "subject" else "body_provenance", credential_source)
        evidence.append(f"{source}: requests account, password, code, or payment verification (credential-request rule)")
    urgency_source = "subject" if URGENCY_TERMS.search(subject) else "body_text" if URGENCY_TERMS.search(body_text or "") else None
    if urgency_source:
        contributions.append(15)
        source = metadata.get("subject_provenance" if urgency_source == "subject" else "body_provenance", urgency_source)
        evidence.append(f"{source}: uses urgent or threat-of-loss language (urgency rule)")

    sender = sender_address.rsplit("@", 1)[-1].lower().rstrip(".") if "@" in sender_address else ""
    reply_domains = [address.rsplit("@", 1)[-1].lower().rstrip(".") for address in metadata.get("reply_to_addresses", []) if "@" in address]
    if sender and reply_domains and any(domain != sender for domain in reply_domains):
        contributions.append(20)
        source = metadata.get("reply_to_provenance", "email.reply_to")
        evidence.append(f"{source}: reply domain differs from sender domain")

    sources = metadata.get("url_provenance", [])
    url_flags = [
        (weight, description, str(sources[index]) if index < len(sources) else "email.url")
        for index, url in enumerate(urls[:MAX_URLS])
        for weight, description in _host_flags(url)
    ]
    if url_flags:
        # URL characteristics overlap; the URL family contributes only its strongest signal.
        strongest = max(url_flags, key=lambda item: item[0])
        contributions.append(strongest[0])
        evidence.append(f"{strongest[2]}: {strongest[1]} (URL analysis is offline; link was not visited)")
        if len({description for _, description, _ in url_flags}) > 1:
            evidence.append("email URL: additional URL characteristics were grouped to avoid double-counting")

    attachments = metadata.get("attachments", [])
    dangerous = [item for item in attachments if str(item.get("filename", "")).lower().endswith(tuple(DANGEROUS_EXTENSIONS))]
    if dangerous:
        contributions.append(25)
        sources = sorted({str(item.get("source", "email.attachment_metadata")) for item in dangerous})
        evidence.append(f"{', '.join(sources)}: executable/script-like filename detected")

    score = min(100, max(0, sum(contributions)))
    category = classify_score(score, medium_threshold, critical_threshold)
    if not evidence:
        evidence.append("No configured phishing indicators were detected in the available content")
    return RiskResult(score=score, category=category, evidence=evidence)
