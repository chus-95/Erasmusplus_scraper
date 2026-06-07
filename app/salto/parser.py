from __future__ import annotations

import html
import re
from datetime import date
from urllib.parse import parse_qs, unquote, urljoin, urlparse

from app.salto.models import TrainingOffer, TrainingPage


MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}


def parse_training_list(content: str, base_url: str = "https://www.salto-youth.net") -> TrainingPage:
    total = _int_match(r"We found\s+(\d+)\s+training offers", content)
    blocks = _result_blocks(content)
    offers = [_parse_result_block(block, base_url) for block in blocks]
    return TrainingPage(total=total, next_offset=_next_offset(content), offers=[offer for offer in offers if offer.external_id])


def parse_training_detail(content: str, url: str = "") -> TrainingOffer:
    lines = _text_lines(content)
    title = _first_tag_text(content, "h1")
    canonical_url = url
    external_id = _training_id(url) or _first_match(r"trainings\.salto-youth\.net/(\d+)", content)
    apply_url = _first_match(r'href="([^"]*application-procedure/[^"]+)"', content)
    if apply_url:
        apply_url = urljoin("https://www.salto-youth.net", html.unescape(apply_url))

    date_place = _line_matching(lines, r"\d{1,2}.*\d{4}\s+\|\s+")
    date_raw, place = _split_date_place(date_place)
    start_date, end_date = parse_activity_dates(date_raw)
    city, country = _split_place(place)
    deadline_raw = _near_date(lines, "Application deadline")
    selection_raw = _near_date(lines, "Date of selection")
    groups, countries = _eligibility_from_content(content)
    costs = _section_after(lines, "Costs", ["back to top"])

    return TrainingOffer(
        external_id=external_id,
        title=title,
        canonical_url=canonical_url,
        activity_type=_detail_activity_type(lines),
        date_raw=date_raw,
        activity_start_date=start_date,
        activity_end_date=end_date,
        place=place,
        activity_city=city,
        activity_country=country,
        summary=_detail_summary(lines, title, date_place),
        description=_detail_description(lines),
        objectives=_section_after(lines, "Objectives:", ["Outcomes:", "For whom:", "Practical details:", "Disclaimer!"]),
        for_whom=_section_after(lines, "For whom:", ["Practical details:", "Disclaimer!", "Your kind of training?", "Apply now!"]),
        application_deadline_raw=deadline_raw,
        application_deadline_date=parse_display_date(deadline_raw),
        selection_date=parse_display_date(selection_raw),
        eligible_participant_groups=groups,
        eligible_countries=countries,
        recommended_for=_list_after(lines, "and recommended for", ["Working language(s):", "Organiser:"]),
        working_languages=_split_values(_value_after(lines, "Working language(s):")),
        participant_count=_participant_count(lines),
        organiser=_value_after(lines, "Organiser:"),
        coorganisers=_list_after(lines, "Co-organiser(s):", ["Contact for questions:", "E-Mail:", "Costs"]),
        contact_name=_value_after(lines, "Contact for questions:"),
        contact_email=_line_matching(lines, r"^[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}$"),
        costs=costs,
        participation_fee=_cost_subsection(costs, "Participation fee"),
        accommodation_and_food=_cost_subsection(costs, "Accommodation and food"),
        travel_reimbursement=_cost_subsection(costs, "Travel reimbursement"),
        application_url=apply_url,
        application_method="external" if apply_url and "application-procedure" in apply_url else "",
        raw={"detail_text": "\n".join(lines[:400])},
    )


def parse_activity_dates(value: str) -> tuple[str, str]:
    text = _normalise_space(value)
    if not text:
        return "", ""
    match = re.search(r"(\d{1,2})\s*-\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text)
    if match:
        start_day, end_day, month, year = match.groups()
        month_num = MONTHS.get(month.lower())
        if month_num:
            return _iso(int(year), month_num, int(start_day)), _iso(int(year), month_num, int(end_day))
    match = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s*-\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text)
    if match:
        start_day, start_month, end_day, end_month, year = match.groups()
        start_month_num = MONTHS.get(start_month.lower())
        end_month_num = MONTHS.get(end_month.lower())
        if start_month_num and end_month_num:
            return _iso(int(year), start_month_num, int(start_day)), _iso(int(year), end_month_num, int(end_day))
    match = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text)
    if match:
        day, month, year = match.groups()
        month_num = MONTHS.get(month.lower())
        if month_num:
            value = _iso(int(year), month_num, int(day))
            return value, value
    return "", ""


def parse_display_date(value: str) -> str:
    match = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", value or "")
    if not match:
        return ""
    day, month, year = match.groups()
    month_num = MONTHS.get(month.lower())
    if not month_num:
        return ""
    return _iso(int(year), month_num, int(day))


def _parse_result_block(block: str, base_url: str) -> TrainingOffer:
    url = _first_match(r'<a[^>]+href="([^"]*/tools/european-training-calendar/training/[^"]+)"', block)
    canonical_url = urljoin(base_url, html.unescape(url))
    title = _normalise_space(_strip_tags(_first_match(r'<h2[^>]*class="[^"]*tool-item-name[^"]*"[^>]*>(.*?)</h2>', block)))
    activity_type = _normalise_space(_strip_tags(_first_match(r'<span[^>]*class="[^"]*tool-item-category[^"]*"[^>]*>(.*?)</span>', block)))
    description = _first_match(r'<div[^>]*class="[^"]*tool-item-description[^"]*"[^>]*>(.*?)</div>\s*<div', block)
    h5s = [_normalise_space(_strip_tags(item)) for item in re.findall(r'<p[^>]*class="[^"]*h5[^"]*"[^>]*>(.*?)</p>', description, flags=re.S)]
    date_raw = h5s[0] if h5s else ""
    summary = h5s[-1] if len(h5s) > 1 else ""
    place = _normalise_space(_strip_tags(_first_match(r'<p[^>]*class="[^"]*microcopy[^"]*"[^>]*>(.*?)</p>', description)))
    deadline_raw = _normalise_space(_strip_tags(_first_match(r"Application deadline.*?</p>\s*<p[^>]*>(.*?)</p>", description)))
    groups, countries = _eligibility_from_content(block)
    start_date, end_date = parse_activity_dates(date_raw)
    city, country = _split_place(place)
    return TrainingOffer(
        external_id=_training_id(canonical_url),
        title=title,
        canonical_url=canonical_url,
        activity_type=activity_type,
        date_raw=date_raw,
        activity_start_date=start_date,
        activity_end_date=end_date,
        place=place,
        activity_city=city,
        activity_country=country,
        summary=summary,
        application_deadline_raw=deadline_raw,
        application_deadline_date=parse_display_date(deadline_raw),
        eligible_participant_groups=groups,
        eligible_countries=countries,
        raw={"browse_card": _normalise_space(_strip_tags(block))[:3000]},
    )


def _result_blocks(content: str) -> list[str]:
    return [
        match.group(1)
        for match in re.finditer(
            r'(<li[^>]*class="[^"]*result-container[^"]*"[\s\S]*?)(?=<li[^>]*class="[^"]*result-container|<ol[^>]*class="[^"]*pagination|</ul>)',
            content,
        )
    ]


def _next_offset(content: str) -> int | None:
    match = re.search(r'class="[^"]*next-page[^"]*"[^>]+href="([^"]+)"', content)
    if not match:
        return None
    query = parse_qs(urlparse(html.unescape(match.group(1))).query)
    values = query.get("b_offset") or []
    return int(values[0]) if values and values[0].isdigit() else None


def _eligibility_from_content(content: str) -> tuple[list[str], list[str]]:
    groups: list[str] = []
    countries: list[str] = []
    overview = _first_match(r'<div[^>]*class="[^"]*tool-item-short-overview[^"]*"[^>]*>(.*?)</div>', content)
    source = overview or content
    for image_title in re.findall(r'<img[^>]+title="([^"]+)"', source, flags=re.S):
        countries.extend(_split_values(html.unescape(image_title)))
    text = _normalise_space(_strip_tags(re.sub(r"<img[^>]+>", " ", source)))
    for group in [
        "Erasmus+ Youth Programme countries",
        "Partner Countries Neighbouring the EU",
        "Eastern Partnership countries",
        "Southern Mediterranean countries",
        "Western Balkan countries",
        "Other countries in the world",
    ]:
        if group in text:
            groups.append(group)
    direct = re.sub(r"This activity is for participants from", "", text, flags=re.I).strip(" ,")
    for part in _split_values(direct):
        if part and "countries" not in part.lower() and part not in groups:
            countries.append(part)
    return _dedupe(groups), _dedupe(countries)


def _text_lines(content: str) -> list[str]:
    text = re.sub(r"<(br|p|div|li|h[1-6]|tr|td|ul)\b[^>]*>", "\n", content, flags=re.I)
    text = re.sub(r"</(p|div|li|h[1-6]|tr|td|ul)>", "\n", text, flags=re.I)
    text = _strip_tags(text)
    return [_normalise_space(line) for line in text.splitlines() if _normalise_space(line)]


def _detail_activity_type(lines: list[str]) -> str:
    for value in ["Training Course", "Study Visit", "Partnership-building Activity", "Seminar", "E-learning", "Conference"]:
        if value in lines:
            return value
    return ""


def _detail_summary(lines: list[str], title: str, date_place: str) -> str:
    skip = {title, _detail_activity_type(lines), date_place}
    for line in lines:
        if line in skip or len(line) < 40:
            continue
        if line.endswith(":"):
            continue
        return line
    return ""


def _detail_description(lines: list[str]) -> str:
    stop_markers = {"Disclaimer!", "Your kind of training?", "Apply now!", "Training overview", "Costs"}
    selected: list[str] = []
    collecting = False
    for line in lines:
        if line == "Training Course" or re.search(r"\d{4}\s+\|", line):
            collecting = True
            continue
        if line in stop_markers:
            break
        if collecting and line not in {"Objectives:", "Outcomes:", "For whom:", "Practical details:"}:
            selected.append(line)
    return "\n".join(selected).strip()


def _section_after(lines: list[str], marker: str, stops: list[str]) -> str:
    values: list[str] = []
    collecting = False
    for line in lines:
        if line == marker:
            collecting = True
            continue
        if collecting and any(line == stop or line.startswith(stop) for stop in stops):
            break
        if collecting:
            values.append(line)
    return "\n".join(values).strip()


def _cost_subsection(costs: str, marker: str) -> str:
    lines = [line.strip() for line in costs.splitlines() if line.strip()]
    stops = {"Participation fee", "Accommodation and food", "Travel reimbursement"}
    values: list[str] = []
    collecting = False
    for line in lines:
        if line == marker:
            collecting = True
            continue
        if collecting and line in stops:
            break
        if collecting:
            values.append(line)
    return "\n".join(values).strip()


def _list_after(lines: list[str], marker: str, stops: list[str]) -> list[str]:
    section = _section_after(lines, marker, stops)
    return _split_values(section.replace("\n", ", "))


def _value_after(lines: list[str], marker: str) -> str:
    for index, line in enumerate(lines):
        if line == marker and index + 1 < len(lines):
            return lines[index + 1]
    return ""


def _near_date(lines: list[str], marker: str) -> str:
    for index, line in enumerate(lines):
        if marker in line:
            same_line = parse_display_date(line)
            if same_line:
                return re.search(r"\d{1,2}\s+[A-Za-z]+\s+\d{4}", line).group(0)  # type: ignore[union-attr]
            for candidate in lines[index + 1 : index + 5]:
                parsed = parse_display_date(candidate)
                if parsed:
                    return re.search(r"\d{1,2}\s+[A-Za-z]+\s+\d{4}", candidate).group(0)  # type: ignore[union-attr]
    return ""


def _participant_count(lines: list[str]) -> int | None:
    joined = " ".join(lines)
    match = re.search(r"\bfor\s+(\d+)\s+participants\b", joined, flags=re.I)
    if match:
        return int(match.group(1))
    match = re.search(r"\b(\d+)\s+participants\b", joined, flags=re.I)
    return int(match.group(1)) if match else None


def _split_date_place(value: str) -> tuple[str, str]:
    if "|" not in value:
        return value, ""
    left, right = value.split("|", 1)
    return left.strip(), right.strip()


def _split_place(value: str) -> tuple[str, str]:
    if "," not in value:
        return "", value.strip()
    city, country = value.rsplit(",", 1)
    return city.strip(), country.strip()


def _split_values(value: str) -> list[str]:
    parts = re.split(r",|\band\b|;", value or "")
    return _dedupe([part.strip() for part in parts if part.strip()])


def _dedupe(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        key = value.lower()
        if key and key not in seen:
            seen.add(key)
            result.append(value)
    return result


def _first_tag_text(content: str, tag: str) -> str:
    return _normalise_space(_strip_tags(_first_match(rf"<{tag}[^>]*>(.*?)</{tag}>", content)))


def _line_matching(lines: list[str], pattern: str) -> str:
    for line in lines:
        if re.search(pattern, line):
            return line
    return ""


def _first_match(pattern: str, content: str) -> str:
    match = re.search(pattern, content, flags=re.S | re.I)
    return html.unescape(match.group(1)).strip() if match else ""


def _int_match(pattern: str, content: str) -> int:
    match = re.search(pattern, content, flags=re.I)
    return int(match.group(1)) if match else 0


def _training_id(url: str) -> str:
    match = re.search(r"\.(\d+)/?$", unquote(url or ""))
    return match.group(1) if match else ""


def _strip_tags(value: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", value or ""))


def _normalise_space(value: str) -> str:
    return " ".join(html.unescape(value or "").split())


def _iso(year: int, month: int, day: int) -> str:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""
