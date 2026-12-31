"""Korean Wiktionary, MediaWiki Action API. Return plain text, never remote HTML."""
import html
import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def resolve_links(text):
    text = re.sub(r"\[\[(?:file|파일|그림):[^\]]*\]\]", "", text, flags=re.I)
    text = re.sub(r"<ref\b.*?(?:/>|</ref>)", "", text, flags=re.I)
    return re.sub(r"\[\[(?:[^\[\]|]*\|)?([^\[\]]+)\]\]", r"\1", text)


def clean(text):
    text = resolve_links(text)
    text = re.sub(r"<[^>]+>|\{\{[^{}]*\}\}|'{2,}", "", text)
    return html.unescape(text).strip()


def example(line):
    # A pipe in [[target|label]] belongs to the link, not the example template.
    raw = resolve_links(line.lstrip("#:* "))
    template = re.search(r"\{\{(?:예문|ux|uxi|usex)\|en\|([^|{}]+)\|([^|{}]+)", raw)
    if template:
        return tuple(clean(t) for t in template.groups())
    raw = re.sub(r"\{\{lang\|en\|([^{}]+)\}\}",r"\1 ",raw)
    value = re.sub(r"^\([^()]*[가-힣][^()]*\)\s*", "", clean(raw))
    if len(value) > 600 or not re.match(r"""[A-Za-z"'“]""",value):
        return None
    # Some dialogues alternate the two languages, others group them.
    segments = value.split(" / ")
    if len(segments) > 1 and all(re.search("[가-힣]", s) for s in segments):
        pairs = [example(s) for s in segments]
        if all(pairs):
            return tuple(" / ".join(parts) for parts in zip(*pairs))
    # Some entries separate a translation by a colon, others by spaces.
    parts = re.match(r"""^([^가-힣]*?[.?!]["'”]?)\s*:?\s*((?:[\[(“"']?\s*|\d+\s*)[가-힣].*)?$""",value)
    if not parts:
        parts = re.match(r"^([^가-힣]+?):\s*([가-힣].*)$",value)
    if not parts:
        parts = re.match(r"^([^가-힣]+?)\s*[,;]?\s+([가-힣].*)$",value)
    if parts and " " in parts[1] and not re.search(r"\[\[|https?://|\{\{",value):
        return parts[1].strip(), parts[2] or ""
    return None


def parse(source):
    match = re.search(r"^==\s*영어\s*==\s*$", source, re.M)
    if not match:
        return []
    section = re.split(r"^==[^=]", source[match.end():], maxsplit=1, flags=re.M)[0]
    result = []
    current = None
    for line in section.splitlines():
        line = line.strip()
        if line.startswith("==="):
            current = None
            continue
        definition = re.match(r"^(?:#+(?![#:*])|:*\*\s*'{2,}\d{1,3}(?:[-.]\d+)*\.?'{2,})\s*(.*)", line)
        if definition:
            meaning = clean(definition[1])
            current = None
            if re.search("[가-힣]", meaning) and len(meaning) <= 400 and "{{" not in meaning:
                current = dict(meaning=meaning, en="", ko="", wiki=True)
                result.append(current)
        elif current and not current["ko"] and re.match(r"^(?::|#+[:*])", line):
            pair = example(line)
            if pair and all(len(part) <= 600 for part in pair) and (pair[1] or not current["en"]):
                current.update(en=pair[0], ko=pair[1])
    return result


def request_pages(titles):
    query = urlencode(dict(action="query", titles="|".join(titles), prop="revisions", rvprop="content",
                           rvslots="main", format="json", formatversion=2, redirects=1))
    req = Request("https://ko.wiktionary.org/w/api.php?" + query, headers={
        "User-Agent": "EnLearn/1.0 (Personal English learning app)"})
    with urlopen(req, timeout=5) as resp:
        data = json.loads(resp.read(1500000))
    return data["query"]["pages"]


def fetch(word):
    titles = list(dict.fromkeys([word, word.capitalize(), word.title(), word.upper()]))
    result = []
    for page in request_pages(titles):
        if "missing" not in page:
            for item in parse(page["revisions"][0]["slots"]["main"]["content"]):
                result.append(dict(item, source=page["title"]))
    return result


def search(word, catalog):
    word = " ".join(word.lower().split())
    items = list(catalog.get(word, []))
    try:
        items.extend(fetch(word))
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return dict(items=items, failed=True)
    return dict(items=items, failed=False)
