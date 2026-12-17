"""Validation and 12-hour formatting helpers for service arrival time slots."""

import re
from datetime import datetime, time
from django.core.exceptions import ValidationError

_TIME_TOKEN_RE = re.compile(
    r'\b\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM)?\b|\b\d{1,2}\s*(?:AM|PM)\b',
    re.IGNORECASE,
)


def parse_slot_time(raw: str) -> time:
    """Parse 12-hour (09:00 AM / 9 PM) or 24-hour (21:00 / 21:00:00) time strings."""
    cleaned = re.sub(r'\s+', ' ', (raw or '').strip())
    cleaned = re.sub(r'\s*(am|pm)\b', lambda m: ' ' + m.group(1).upper(), cleaned, flags=re.IGNORECASE)
    if not cleaned:
        raise ValidationError('Start time and end time are required.')
    for fmt in ('%I:%M %p', '%H:%M', '%H:%M:%S', '%I %p'):
        try:
            return datetime.strptime(cleaned, fmt).time().replace(second=0, microsecond=0)
        except ValueError:
            continue
    raise ValidationError(f'Invalid time "{raw}". Use HH:MM AM/PM or 24-hour HH:MM format.')


def format_slot_time(raw: str) -> str:
    """Return canonical 12-hour AM/PM representation (e.g. 21:00 -> 09:00 PM)."""
    try:
        return parse_slot_time(raw).strftime('%I:%M %p')
    except ValidationError:
        return (raw or '').strip()


def normalize_label_times(label: str) -> str:
    """Convert any 24-hour time tokens embedded inside a label to 12-hour AM/PM."""
    def _repl(match: re.Match) -> str:
        return format_slot_time(match.group(0))

    return _TIME_TOKEN_RE.sub(_repl, (label or '').strip())


def normalize_and_validate_time_slot(label: str, start_time: str, end_time: str) -> tuple[str, str, str]:
    """Validate order and label consistency, normalizing outputs to 12-hour AM/PM."""
    clean_label = re.sub(r'\s+', ' ', (label or '').strip())
    if not clean_label:
        raise ValidationError('Label is required.')

    start_t = parse_slot_time(start_time)
    end_t = parse_slot_time(end_time)
    start_fmt = start_t.strftime('%I:%M %p')
    end_fmt = end_t.strftime('%I:%M %p')

    if end_t <= start_t:
        raise ValidationError(f'End time ({end_fmt}) must be after start time ({start_fmt}).')

    matches = list(_TIME_TOKEN_RE.finditer(clean_label))
    if matches:
        parsed_tokens = [parse_slot_time(m.group(0)) for m in matches]
        if len(parsed_tokens) != 2 or parsed_tokens[0] != start_t or parsed_tokens[1] != end_t:
            raise ValidationError(
                f'Label time must match the start and end time ({start_fmt} - {end_fmt}).'
            )
        # Rebuild label with canonical 12-hour start/end strings
        out_parts = []
        cursor = 0
        for idx, match in enumerate(matches):
            out_parts.append(clean_label[cursor:match.start()])
            out_parts.append(start_fmt if idx == 0 else end_fmt)
            cursor = match.end()
        out_parts.append(clean_label[cursor:])
        clean_label = ''.join(out_parts)
    else:
        clean_label = f'{clean_label} ({start_fmt} - {end_fmt})'

    return clean_label, start_fmt, end_fmt
