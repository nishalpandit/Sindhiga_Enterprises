const AM_PM_RE = /^(\d{1,2}):(\d{2})(?::\d{2})?\s*(AM|PM)$/i;
const H24_RE = /^(\d{1,2}):(\d{2})(?::\d{2})?$/;

export function to24Hour(raw: string): string {
    const s = raw.trim();
    if (!s) return '';
    const ampm = AM_PM_RE.exec(s);
    if (ampm) {
        let h = Number(ampm[1]);
        const m = Number(ampm[2]);
        const mer = ampm[3].toUpperCase();
        if (h < 1 || h > 12 || m < 0 || m > 59) return '';
        if (mer === 'AM') h = h === 12 ? 0 : h;
        else h = h === 12 ? 12 : h + 12;
        return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
    }
    const h24 = H24_RE.exec(s);
    if (h24) {
        const h = Number(h24[1]);
        const m = Number(h24[2]);
        if (h < 0 || h > 23 || m < 0 || m > 59) return '';
        return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
    }
    return '';
}

export function to12Hour(raw: string): string {
    const s = raw.trim();
    if (!s) return '';
    const t24 = to24Hour(s);
    if (!t24) return s;
    const [hh, mm] = t24.split(':').map(Number);
    const mer = hh >= 12 ? 'PM' : 'AM';
    const h12 = hh % 12 || 12;
    return `${String(h12).padStart(2, '0')}:${mm.toString().padStart(2, '0')} ${mer}`;
}

export function stripSlotTimeRange(label: string): string {
    return label
        .replace(/\(\s*\d{1,2}:\d{2}(?:\s*(?:AM|PM))?\s*[-–]\s*\d{1,2}:\d{2}(?:\s*(?:AM|PM))?\s*\)/gi, '')
        .replace(/\b\d{1,2}:\d{2}(?:\s*(?:AM|PM))?\s*[-–]\s*\d{1,2}:\d{2}(?:\s*(?:AM|PM))?\b/gi, '')
        .replace(/\s+/g, ' ')
        .trim();
}

export function buildSlotLabel(nameInput: string, start24: string, end24: string): string {
    const start12 = to12Hour(start24);
    const end12 = to12Hour(end24);
    const base = stripSlotTimeRange(nameInput);
    if (!start12 || !end12) return base;
    return base ? `${base} (${start12} - ${end12})` : `${start12} - ${end12}`;
}
