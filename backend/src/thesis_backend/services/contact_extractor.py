import re

from thesis_backend.schemas.extraction import SourceDocument

EMAIL = re.compile(r"(?i)(?<![\w.+-])[\w.+-]+@[\w.-]+\.[a-z]{2,}(?![\w.-])")
PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d().\s-]{6,}\d)(?!\w)")
URL = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>{}\[\]]+")
LINKEDIN = re.compile(r"(?i)\b(?:https?://)?(?:www\.)?linkedin\.com/in/[^\s<>{}\[\]]+")


def _unique(values):
    result = []
    for value in values:
        cleaned = value.rstrip(".,;:)")
        if cleaned and cleaned not in result:
            result.append(cleaned)
    return result


def extract_contacts(document: SourceDocument) -> dict:
    lines = [
        line.text
        for page in document.pages
        for line in sorted(page.lines, key=lambda item: item.reading_order)
    ]
    header = "\n".join(lines[:20])
    emails = _unique(EMAIL.findall(header))

    phones = []
    for value in PHONE.findall(header):
        cleaned = value.strip()

        # A CV date range is not a telephone number.
        if re.fullmatch(
            r"(?:19|20)\d{2}\s*[-–—]\s*(?:19|20)\d{2}",
            cleaned,
        ):
            continue

        digits = re.sub(r"\D", "", cleaned)
        if 7 <= len(digits) <= 15:
            phones.append(cleaned)
    phones = _unique(phones)

    linkedin = _unique(LINKEDIN.findall(header))
    urls = [
        value
        for value in _unique(URL.findall(header))
        if "linkedin.com/" not in value.casefold()
    ]

    personal = {}
    if emails:
        personal["emails"] = emails
    if phones:
        personal["phones"] = phones
    if linkedin:
        personal["linkedin_url"] = linkedin[0]
    if urls:
        personal["portfolio_url"] = urls[0]
    return {"personal_information": personal} if personal else {}
