"""Allowlist-based HTML rendering for author-written educational articles."""

from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit
import re


ALLOWED_TAGS = {
    'a', 'aside', 'b', 'blockquote', 'br', 'caption', 'code', 'details',
    'div', 'em', 'figcaption', 'figure', 'h2', 'h3', 'h4', 'hr', 'i',
    'iframe', 'img', 'li', 'ol', 'p', 'pre', 'section', 'source', 'span',
    'strong', 'summary', 'table', 'tbody', 'td', 'th', 'thead', 'tr',
    'audio', 'video', 'ul', 'sup', 'sub',
}
VOID_TAGS = {'br', 'hr', 'img', 'source'}
SUPPRESSED_TAGS = {'script', 'style', 'svg', 'math'}
ALLOWED_ATTRIBUTES = {
    '*': {'class', 'title', 'role', 'aria-label'},
    'a': {'href', 'target', 'rel', 'download'},
    'audio': {'controls', 'preload', 'src'},
    'div': {'data-notation-mode'},
    'iframe': {'src', 'title', 'loading', 'allow', 'allowfullscreen', 'referrerpolicy', 'sandbox'},
    'img': {'src', 'alt', 'width', 'height', 'loading'},
    'source': {'src', 'type'},
    'table': {'data-responsive'},
    'th': {'scope'},
    'video': {'controls', 'preload', 'src', 'poster'},
    'figure': {'data-chord', 'data-fingering', 'data-markers'},
}
YOUTUBE_HOSTS = {
    'youtube.com', 'www.youtube.com',
    'youtube-nocookie.com', 'www.youtube-nocookie.com',
}
VIDEO_ID = re.compile(r'^/embed/[a-zA-Z0-9_-]{6,20}$')
VIMEO_VIDEO = re.compile(r'^/video/[0-9]+$')
CHORD_FINGERING = re.compile(r'^[xX0-9]{6}$')
FRET_MARKERS = re.compile(
    r'^(?:[1-6]:(?:0|[1-9]|1[0-9]|2[0-4])(?::[A-Za-z0-9#b+-]{1,12})?)'
    r'(?:\|[1-6]:(?:0|[1-9]|1[0-9]|2[0-4])(?::[A-Za-z0-9#b+-]{1,12})?)*$'
)
BOOLEAN_ATTRIBUTES = {'allowfullscreen', 'controls', 'download'}


def _clean_attribute(tag: str, attribute: str, value: str | None) -> str | None:
    if value is None:
        return '' if attribute in BOOLEAN_ATTRIBUTES else None
    value = value.strip()

    if attribute == 'class':
        return value[:500] if re.fullmatch(r'[A-Za-z0-9 _-]{1,500}', value) else None

    if tag == 'figure' and attribute == 'data-fingering':
        return value.lower() if CHORD_FINGERING.fullmatch(value) else None

    if tag == 'figure' and attribute == 'data-markers':
        return value if len(value) <= 500 and FRET_MARKERS.fullmatch(value) else None

    if tag == 'figure' and attribute == 'data-chord':
        chord_pattern = r'[A-G](?:#|b)?(?:m|maj|min|dim|aug|sus[24]?|add[0-9]+|[0-9]+)*(?:/[A-G](?:#|b)?)?'
        return value[:32] if re.fullmatch(chord_pattern, value, re.I) else None

    if attribute in {'href', 'src', 'poster'}:
        try:
            parsed = urlsplit(value)
            parsed_port = parsed.port
        except ValueError:
            return None
        if value.startswith('//') or parsed.username or parsed.password:
            return None

        if tag == 'iframe' and attribute == 'src':
            host = (parsed.hostname or '').lower()
            if parsed.scheme != 'https' or parsed_port not in (None, 443):
                return None
            if host in YOUTUBE_HOSTS and VIDEO_ID.fullmatch(parsed.path):
                return value
            if host == 'player.vimeo.com' and VIMEO_VIDEO.fullmatch(parsed.path):
                return value
            return None

        if tag in {'img', 'audio', 'source', 'video'} and attribute in {'src', 'poster'}:
            if parsed.scheme not in {'', 'https'}:
                return None

        if parsed.scheme and parsed.scheme not in {'https', 'http', 'mailto'}:
            return None
        if parsed.scheme == 'mailto' and attribute != 'href':
            return None
        return value

    if tag == 'iframe' and attribute == 'referrerpolicy':
        return 'strict-origin-when-cross-origin' if value == 'strict-origin-when-cross-origin' else None

    if tag == 'iframe' and attribute == 'loading':
        return 'lazy' if value == 'lazy' else None

    if tag == 'iframe' and attribute == 'sandbox':
        allowed = {'allow-scripts', 'allow-same-origin', 'allow-presentation'}
        parts = set(value.split())
        return ' '.join(sorted(parts)) if parts and parts <= allowed else None

    if tag == 'audio' and attribute == 'preload':
        return value if value in {'none', 'metadata', 'auto'} else None

    if tag == 'source' and attribute == 'type':
        return value if value in {'audio/mpeg', 'audio/ogg', 'audio/wav', 'audio/webm'} else None

    if attribute == 'target':
        return value if value in {'_blank', '_self'} else None

    if attribute == 'scope':
        return value if value in {'row', 'col', 'rowgroup', 'colgroup'} else None

    if tag == 'div' and attribute == 'data-notation-mode':
        return value if value in {'score', 'tab'} else None

    return value


class _ArticleHTMLSanitizer(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.output: list[str] = []
        self.stack: list[str] = []
        self.suppressed: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if self.suppressed:
            if tag in SUPPRESSED_TAGS:
                self.suppressed.append(tag)
            return
        if tag in SUPPRESSED_TAGS:
            self.suppressed.append(tag)
            return
        if tag not in ALLOWED_TAGS:
            return

        allowed = ALLOWED_ATTRIBUTES.get(tag, set()) | ALLOWED_ATTRIBUTES.get('*', set())
        cleaned = {}
        for attribute, value in attrs:
            attribute = attribute.lower()
            if attribute in allowed and attribute not in cleaned:
                sanitized_value = _clean_attribute(tag, attribute, value)
                if sanitized_value is not None:
                    cleaned[attribute] = sanitized_value

        if tag == 'iframe' and not cleaned.get('src'):
            return
        if tag == 'iframe' and cleaned.get('src'):
            cleaned.setdefault('title', 'Embedded video')
            cleaned.setdefault('loading', 'lazy')
            cleaned.setdefault('referrerpolicy', 'strict-origin-when-cross-origin')
            cleaned.setdefault('sandbox', 'allow-presentation allow-same-origin allow-scripts')
        if tag == 'a' and cleaned.get('target') == '_blank':
            rel_values = set(cleaned.get('rel', '').split()) | {'noopener', 'noreferrer'}
            cleaned['rel'] = ' '.join(sorted(rel_values))

        serialized = ''.join(
            f' {name}' if name in BOOLEAN_ATTRIBUTES and value == ''
            else f' {name}="{escape(value, quote=True)}"'
            for name, value in cleaned.items()
        )
        self.output.append(f'<{tag}{serialized}>')
        if tag not in VOID_TAGS:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self.suppressed:
            if tag == self.suppressed[-1]:
                self.suppressed.pop()
            return
        if tag not in self.stack:
            return
        while self.stack:
            current = self.stack.pop()
            self.output.append(f'</{current}>')
            if current == tag:
                break

    def handle_data(self, data: str) -> None:
        if not self.suppressed:
            self.output.append(escape(data, quote=False))

    def handle_comment(self, data: str) -> None:
        return

    def result(self) -> str:
        while self.stack:
            self.output.append(f'</{self.stack.pop()}>')
        return ''.join(self.output)


def clean_article_html(value: str | None) -> str:
    """Escape text and retain only explicitly supported, safe article markup."""
    sanitizer = _ArticleHTMLSanitizer()
    sanitizer.feed(value or '')
    sanitizer.close()
    return sanitizer.result()
