"""Render the website's HTML pages from validated lessons."""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from string import Template
from urllib.parse import urlsplit
from xml.sax.saxutils import escape as xml_escape

from highlight import highlight
from i18n import DEFAULT_LANGUAGE, Catalog
from lessons import LEVELS, STANDARDS, Lesson, LessonError, SiteConfig, compiler_explorer_url

# Prefix for every localStorage key, so that settings never collide with other sites on the same origin.
STORAGE_PREFIX = "cpp-coding-exercise:"
# Google Analytics through the Google tag that every doctorlai.github.io site shares. It loads Google Tag Manager over
# HTTPS only, so local previews are not counted. The Content Security Policy allows the hosts that Google Analytics
# uses: https://developers.google.com/tag-platform/security/guides/csp
ANALYTICS_ORIGIN = "https://doctorlai.github.io"
ANALYTICS_SCRIPT = f"{ANALYTICS_ORIGIN}/ga.js"
GOOGLE_TAG_MANAGER = "https://www.googletagmanager.com"
GOOGLE_ANALYTICS_HOSTS = "https://*.google-analytics.com https://*.google.com https://*.g.doubleclick.net"
# Google AdSense, enabled and configured by the [adsense] table in site.toml.
ADSENSE_SCRIPT = "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js"
MAX_OUTPUT_LINES = 80
TEMPLATE = Template((Path(__file__).parent / "templates" / "page.html").read_text(encoding="utf-8"))

_CODE_SPAN = re.compile(r"(`+)(.+?)\1", re.DOTALL)
_LINK = re.compile(r"\[([^\]\n]+)\]\(((?:[^()\s]|\([^()\s]*\))+)\)")
_STRONG = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
# inline_markdown stands in for each code span with these private-use characters while it renders the rest.
_PLACEHOLDER = re.compile("\ue000(\\d+)\ue001")
_URL_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
# Browsers drop these characters from URLs, so they could hide a scheme such as "javascript:".
_URL_INVISIBLE = re.compile(r"[\x00-\x20\x7f]")
ICON_GLOBE = (
    '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="2"/>'
    '<path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3Z" '
    'fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'
    "</svg>"
)
ICON_MOON = (
    '<svg class="icon icon-moon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z" '
    'fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'
    "</svg>"
)
ICON_SUN = (
    '<svg class="icon icon-sun" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="2"/>'
    '<path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'
    "</svg>"
)
# Attributes for English lesson content, which stays left-to-right inside translated and right-to-left pages.
ENGLISH = ' lang="en" dir="ltr"'


def localized_path(code: str, path: str) -> str:
    """Keep the original English URLs and put other languages in their own directories."""
    return path if code == DEFAULT_LANGUAGE else f"{code}/{path}"


def _page_url(root: str, path: str) -> str:
    if path == "index.html" or path.endswith("/index.html"):
        path = path.removesuffix("index.html")
    return root + path or "./"


@dataclass(frozen=True)
class BuildInfo:
    """The commit that a build comes from, shown as the site's version."""

    date: str
    commit: str

    @property
    def label(self) -> str:
        return f"{self.date} ({self.commit[:7]})"


@dataclass(frozen=True)
class SiteContext:
    config: SiteConfig
    catalog: Catalog
    base_url: str = ""
    build: BuildInfo | None = None
    # Hash of the static files, appended to their URLs so that a new deployment is never mixed with cached files.
    asset_version: str = ""

    def site_root(self, root: str) -> str:
        """Go from the language's home directory to the shared site root."""
        return root if self.catalog.language.code == DEFAULT_LANGUAGE else root + "../"

    def asset_url(self, root: str, name: str) -> str:
        query = f"?v={self.asset_version}" if self.asset_version else ""
        return f"{self.site_root(root)}assets/{name}{query}"

    def blob_url(self, path: str) -> str:
        return f"{self.config.repository}/blob/{self.config.branch}/{path}"

    def tree_url(self, path: str) -> str:
        return f"{self.config.repository}/tree/{self.config.branch}/{path}"

    def edit_url(self, path: str) -> str:
        return f"{self.config.repository}/edit/{self.config.branch}/{path}"


@dataclass(frozen=True)
class ExternalScript:
    """A script that the inline head script loads."""

    src: str
    module: bool = False
    cross_origin: bool = False


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def _js_string(text: str) -> str:
    """Return a JavaScript string literal that is also safe inside an HTML <script> element."""
    return json.dumps(text).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def head_script(catalog: Catalog, scripts: tuple[ExternalScript, ...] = ()) -> str:
    """Return the inline script that applies the saved theme and language before the page is painted.

    It also loads the page's other scripts. A strict Content Security Policy, which AdSense requires, trusts only this
    script, by its hash, and through 'strict-dynamic' the scripts that it adds to the page.
    """
    languages = [language for language in catalog.ordered() if language.code != DEFAULT_LANGUAGE]
    codes = json.dumps([language.code for language in languages], separators=(",", ":"))
    rtl = json.dumps([language.code for language in languages if language.direction == "rtl"], separators=(",", ":"))
    loads = "".join(
        f"f({_js_string(script.src)},{int(script.module)},{int(script.cross_origin)});" for script in scripts
    )
    return (
        "(function(){try{var d=document.documentElement,s=localStorage,"
        f'p="{STORAGE_PREFIX}",t=s.getItem(p+"theme"),l=s.getItem(p+"language");'
        'if(t==="light"||t==="dark")d.setAttribute("data-theme",t);'
        f'if(d.lang==="{DEFAULT_LANGUAGE}"&&l&&{codes}.indexOf(l)>=0){{d.lang=l;'
        f'if({rtl}.indexOf(l)>=0)d.dir="rtl";d.classList.add("i18n-pending")}}'
        "}catch(e){}"
        'function f(u,m,c){var e=document.createElement("script");if(m)e.type="module";else e.async=true;'
        'if(c)e.crossOrigin="anonymous";e.src=u;document.head.appendChild(e)}'
        f"{loads}}})();"
    )


def content_security_policy(script: str, *, adsense: bool = False) -> str:
    """Return the Content Security Policy of a page whose only inline script is ``script``."""
    digest = base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")
    if adsense:
        # AdSense supports only a strict policy, because the domains that its code uses change over time:
        # https://support.google.com/adsense/answer/16283098. Browsers that support 'strict-dynamic' ignore
        # 'unsafe-inline', https:, and http:, which only keep older browsers working.
        return "; ".join(
            [
                "object-src 'none'",
                f"script-src 'sha256-{digest}' 'strict-dynamic' 'unsafe-inline' 'unsafe-eval' https: http:",
                "base-uri 'none'",
            ]
        )
    return "; ".join(
        [
            "default-src 'none'",
            f"script-src 'self' 'sha256-{digest}' {ANALYTICS_ORIGIN} {GOOGLE_TAG_MANAGER}",
            "style-src 'self'",
            f"img-src 'self' {GOOGLE_TAG_MANAGER} {GOOGLE_ANALYTICS_HOSTS}",
            f"connect-src 'self' {GOOGLE_TAG_MANAGER} {GOOGLE_ANALYTICS_HOSTS}",
            f"frame-src {GOOGLE_TAG_MANAGER}",
            "base-uri 'self'",
            "form-action 'none'",
        ]
    )


def _checked_url(url: str) -> str:
    if _URL_INVISIBLE.search(url):
        raise LessonError(f"link target {url!r} must not contain spaces or control characters")
    if url.startswith(("https://", "#")):
        return url
    if url.startswith("//") or _URL_SCHEME.match(url):
        raise LessonError(f"unsupported link target '{url}': use https://, #fragment, or a relative path")
    return url


def inline_markdown(text: str) -> str:
    """Render `code`, **bold**, and [label](url) with every other character escaped."""
    if "\ue000" in text or "\ue001" in text:
        raise LessonError("lesson text must not contain the private-use characters U+E000 and U+E001")
    spans: list[str] = []

    def stash(match: re.Match[str]) -> str:
        code = match.group(2)
        if len(code) > 2 and code[0] == code[-1] == " " and code.strip():
            code = code[1:-1]
        spans.append(f"<code>{esc(code)}</code>")
        return f"\ue000{len(spans) - 1}\ue001"

    def link(match: re.Match[str]) -> str:
        if "\ue000" in match.group(2):
            raise LessonError("link targets must not contain `code` spans")
        url = _checked_url(html.unescape(match.group(2)))
        return f'<a href="{esc(url)}">{match.group(1)}</a>'

    text = esc(_CODE_SPAN.sub(stash, text))
    text = _LINK.sub(link, text)
    text = _STRONG.sub(r"<strong>\1</strong>", text)
    return _PLACEHOLDER.sub(lambda match: spans[int(match.group(1))], text)


def plain_text(text: str) -> str:
    """Strip the inline Markdown subset, for meta descriptions and search data."""
    text = _CODE_SPAN.sub(lambda match: match.group(2), text)
    text = _LINK.sub(r"\1", text)
    text = _STRONG.sub(r"\1", text)
    return " ".join(text.split())


def code_block(source: str, language: str, *, code_id: str = "", line_prefix: str = "", numbered: bool = True) -> str:
    """Render highlighted code; line numbers come from CSS counters, so copied text stays clean."""
    lines = highlight(source, language)
    if line_prefix:
        body = "\n".join(
            f'<span class="line" id="{line_prefix}-L{number}">{line}</span>' for number, line in enumerate(lines, 1)
        )
    else:
        body = "\n".join(f'<span class="line">{line}</span>' for line in lines)
    css = "code numbered" if numbered else "code"
    id_attr = f' id="{code_id}"' if code_id else ""
    return (
        f'<pre class="{css}" tabindex="0" dir="ltr" translate="no">'
        f'<code{id_attr} class="language-{language}">{body}</code></pre>'
    )


def block_markdown(text: str) -> str:
    """Render paragraphs, ``- `` bullet lists, and fenced code blocks."""
    lines = text.strip("\n").splitlines()
    blocks: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if stripped.startswith("```"):
            language = stripped[3:].strip() or "text"
            end = index + 1
            while end < len(lines) and not lines[end].strip().startswith("```"):
                end += 1
            if end == len(lines):
                raise LessonError("unterminated ``` code fence")
            blocks.append(code_block("\n".join(lines[index + 1 : end]), language, numbered=False))
            index = end + 1
        elif not stripped:
            index += 1
        elif stripped.startswith("- "):
            items = []
            while index < len(lines) and lines[index].strip().startswith("- "):
                items.append(f"<li>{inline_markdown(lines[index].strip()[2:])}</li>")
                index += 1
            blocks.append(f"<ul>{''.join(items)}</ul>")
        else:
            paragraph = []
            while index < len(lines):
                current = lines[index].strip()
                if not current or current.startswith(("```", "- ")):
                    break
                paragraph.append(current)
                index += 1
            blocks.append(f"<p>{inline_markdown(' '.join(paragraph))}</p>")
    return "\n".join(blocks)


def element(
    catalog: Catalog,
    tag: str,
    key: str,
    attrs: str = "",
    slots: Mapping[str, str] | None = None,
    **params: object,
) -> str:
    """Render an element whose content is a translatable message."""
    return f"<{tag}{attrs}{catalog.attrs(key, **params)}>{catalog.markup(key, slots, **params)}</{tag}>"


def _code_slot(name: str, code: str) -> str:
    return f'<code data-i18n-slot="{name}" dir="ltr" translate="no">{esc(code)}</code>'


def _level_badge(catalog: Catalog, level: str) -> str:
    return element(catalog, "li", f"level.{level}", f' class="badge level level-{level}"')


def _badges(catalog: Catalog, lesson: Lesson, *extra: str) -> str:
    standard = f'<li class="badge" translate="no">{esc(lesson.standard)}</li>'
    items = [_level_badge(catalog, lesson.level), standard, *extra]
    details = catalog.attribute({"aria-label": "lesson.details"})
    return f'<ul class="badges"{details}>{"".join(items)}</ul>'


def _list(items: tuple[str, ...], tag: str = "ul", css: str = "") -> str:
    class_attr = f' class="{css}"' if css else ""
    body = "".join(f"<li>{inline_markdown(item)}</li>" for item in items)
    return f"<{tag}{class_attr}{ENGLISH}>{body}</{tag}>"


def _header(context: SiteContext, root: str, path: str | None) -> str:
    t = context.catalog
    options = []
    for language in t.ordered():
        code = language.code
        selected = " selected" if code == t.language.code else ""
        target = ""
        if path is not None:
            href = _page_url(context.site_root(root), localized_path(code, path))
            target = f' data-href="{esc(href)}"'
        options.append(f'<option value="{code}" lang="{code}"{target}{selected}>{esc(language.name)}</option>')
    return f"""<a class="skip-link" href="#main"{t.attrs("site.skip")}>{t.markup("site.skip")}</a>
<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="{root}index.html">
      <img src="{esc(context.asset_url(root, "favicon.svg"))}" alt="" width="28" height="28">
      {element(t, "span", "site.title")}
    </a>
    <nav{t.attribute({"aria-label": "site.nav"})}>
      <ul class="nav-links">
        <li>{element(t, "a", "site.topics", f' href="{root}index.html#topics"')}</li>
        <li><a href="{esc(context.config.repository)}">GitHub</a></li>
      </ul>
    </nav>
    <div class="header-tools">
      <label class="language-picker" data-language-picker hidden>
        {element(t, "span", "site.language", ' class="visually-hidden"')}
        {ICON_GLOBE}
        <select data-language-select>{"".join(options)}</select>
      </label>
      <button type="button" class="theme-toggle" data-theme-toggle aria-pressed="false" hidden>
        {ICON_MOON}
        {ICON_SUN}
        {element(t, "span", "site.dark_theme", ' class="visually-hidden"')}
      </button>
    </div>
  </div>
</header>"""


def _footer(context: SiteContext) -> str:
    t = context.catalog
    repository = context.config.repository
    paragraphs = []
    if context.build:
        commit_url = f"{repository}/commit/{context.build.commit}"
        version = (
            f'<span data-i18n-slot="version" dir="ltr" translate="no">'
            f'<time datetime="{esc(context.build.date)}">{esc(context.build.date)}</time> '
            f'(<a href="{esc(commit_url)}"><code>{esc(context.build.commit[:7])}</code></a>)</span>'
        )
        paragraphs.append(element(t, "p", "footer.version", ' class="version"', {"version": version}))
    name = urlsplit(repository).path.strip("/")
    repository_link = f'<a href="{esc(repository)}" data-i18n-slot="repository" translate="no">{esc(name)}</a>'
    paragraphs.append(element(t, "p", "footer.source", slots={"repository": repository_link}))
    links = " · ".join(
        [
            element(t, "a", "footer.contribute", f' href="{esc(context.blob_url("CONTRIBUTING.md"))}"'),
            element(t, "a", "footer.report", f' href="{esc(repository)}/issues"'),
            element(t, "a", "footer.privacy", f' href="{esc(context.blob_url("PRIVACY.md"))}"'),
        ]
    )
    paragraphs.append(f"<p>{links}</p>")
    body = "\n".join(paragraphs)
    return f'<footer class="site-footer">\n  <div class="wrap">\n{body}\n  </div>\n</footer>'


def _script_messages(catalog: Catalog) -> str:
    """Return the messages that site.js composes at run time, as JSON that is safe inside <script>."""
    messages = {key: value for key, value in catalog.messages.items() if key.startswith("js.")}
    encoded = json.dumps(messages, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return encoded.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def render_page(
    context: SiteContext,
    *,
    path: str | None,
    title: str,
    description: str,
    content: str,
    root: str,
    keywords: tuple[str, ...] = (),
    page_type: str = "website",
) -> str:
    """Wrap page content in the shared layout."""
    t = context.catalog
    site_title = t.text("site.title")
    page_title = title if title == site_title else f"{title} · {site_title}"
    meta = [f'<meta property="og:site_name" content="{esc(site_title)}">']
    meta.append(f'<meta property="og:title" content="{esc(title)}">')
    meta.append(f'<meta property="og:description" content="{esc(description)}">')
    meta.append(f'<meta property="og:type" content="{page_type}">')
    if path is None:
        meta.append('<meta name="robots" content="noindex">')
    else:
        terms = ", ".join((site_title, *keywords))
        meta.append(f'<meta name="keywords" content="{esc(terms)}">')
    if path is not None and context.base_url:
        url = _page_url(context.base_url, localized_path(t.language.code, path))
        meta.append(f'<link rel="canonical" href="{esc(url)}">')
        meta.append(f'<meta property="og:url" content="{esc(url)}">')
        for language in t.ordered():
            alternate = _page_url(context.base_url, localized_path(language.code, path))
            meta.append(f'<link rel="alternate" hreflang="{language.code}" href="{esc(alternate)}">')
        meta.append(f'<link rel="alternate" hreflang="x-default" href="{esc(_page_url(context.base_url, path))}">')
    adsense_client = context.config.adsense_client
    scripts = [ExternalScript(context.asset_url(root, "site.js"), module=True), ExternalScript(ANALYTICS_SCRIPT)]
    if adsense_client:
        scripts.append(ExternalScript(f"{ADSENSE_SCRIPT}?client={adsense_client}", cross_origin=True))
    script = head_script(context.catalog, tuple(scripts))
    return TEMPLATE.substitute(
        language=t.language.code,
        direction=t.language.direction,
        csp=content_security_policy(script, adsense=bool(adsense_client)),
        page_title=esc(page_title),
        description=esc(description),
        meta="\n".join(meta),
        favicon=esc(context.asset_url(root, "favicon.svg")),
        stylesheet=esc(context.asset_url(root, "style.css")),
        head_script=script,
        messages=_script_messages(context.catalog),
        header=_header(context, root, path),
        content=content,
        footer=_footer(context),
    )


def _card(lesson: Lesson, context: SiteContext) -> str:
    t = context.catalog
    search = " ".join(
        [
            lesson.slug,
            lesson.title,
            plain_text(lesson.summary),
            t.text(f"category.{lesson.category}.title"),
            lesson.level,
            lesson.standard,
            *lesson.tags,
        ]
    ).casefold()
    return (
        f'<li class="card" data-level="{lesson.level}" data-search="{esc(search)}">'
        f'<h4{ENGLISH}><a href="examples/{lesson.slug}.html">{esc(lesson.title)}</a></h4>'
        f"<p{ENGLISH}>{inline_markdown(lesson.summary)}</p>"
        f"{_badges(t, lesson)}"
        "</li>"
    )


def render_index(context: SiteContext, lessons: list[Lesson]) -> str:
    """Render the home page: introduction, filters, and lessons grouped by topic."""
    t = context.catalog
    used = {lesson.category for lesson in lessons}
    categories = [category for category in context.config.categories if category in used]
    standards = sorted({lesson.standard for lesson in lessons}, key=STANDARDS.index)
    standard_range = standards[0] if len(standards) == 1 else f"{standards[0]}–{standards[-1]}"  # noqa: RUF001
    topics = []
    for category in categories:
        cards = "".join(_card(lesson, context) for lesson in lessons if lesson.category == category)
        heading = element(t, "h3", f"category.{category}.title", f' id="topic-{category}-title"')
        description = element(t, "p", f"category.{category}.description", ' class="topic-description"')
        topics.append(
            f'<section class="topic" id="topic-{category}" aria-labelledby="topic-{category}-title">'
            f'{heading}{description}<ul class="cards">{cards}</ul></section>'
        )
    steps = []
    for step in ("read", "study", "run", "practice"):
        slots = {"flags": _code_slot("flags", "-Wall -Wextra -Werror")} if step == "study" else None
        steps.append(
            f"<li>{element(t, 'strong', f'home.how.{step}.title')} "
            f"{element(t, 'span', f'home.how.{step}.text', slots=slots)}</li>"
        )
    level_buttons = "".join(
        element(t, "button", f"level.{level}", f' type="button" class="chip" data-level="{level}" aria-pressed="false"')
        for level in LEVELS
    )
    all_levels = element(
        t, "button", "filter.all_levels", ' type="button" class="chip" data-level="all" aria-pressed="true"'
    )
    content = f"""
<section class="hero">
  {element(t, "p", "home.eyebrow", ' class="eyebrow"')}
  {element(t, "h1", "home.title")}
  {element(t, "p", "site.tagline", ' class="lead"')}
  <ul class="stats">
    <li><strong>{len(lessons)}</strong>{element(t, "span", "home.stats.examples")}</li>
    <li><strong>{len(categories)}</strong>{element(t, "span", "home.stats.topics")}</li>
    <li><strong translate="no">{esc(standard_range)}</strong>{element(t, "span", "home.stats.standards")}</li>
  </ul>
  <p class="actions">
    {element(t, "a", "home.start", f' class="button primary" href="examples/{lessons[0].slug}.html"')}
    {element(t, "a", "home.browse", ' class="button" href="#topics"')}
  </p>
</section>
<section class="how" aria-labelledby="how-title">
  {element(t, "h2", "home.how.title", ' id="how-title"')}
  <ol class="steps">{"".join(steps)}</ol>
</section>
<section class="topics" id="topics" aria-labelledby="topics-title">
  {element(t, "h2", "site.topics", ' id="topics-title"')}
  <div class="filters" data-filters hidden>
    <label class="search">
      {element(t, "span", "filter.search", ' class="visually-hidden"')}
      <input type="search" id="search"{t.attribute({"placeholder": "filter.placeholder"})}
             autocomplete="off" spellcheck="false">
      <kbd aria-hidden="true">/</kbd>
    </label>
    <div class="chips" role="group"{t.attribute({"aria-label": "filter.levels"})}>
      {all_levels}{level_buttons}
    </div>
    <p class="filter-status" role="status" aria-live="polite" data-filter-status></p>
  </div>
  {"".join(topics)}
  {element(t, "p", "filter.empty", ' class="empty" data-empty hidden')}
</section>
"""
    return render_page(
        context,
        path="index.html",
        title=t.text("site.title"),
        description=t.text("site.description"),
        keywords=(*standards, *(t.text(f"category.{category}.title") for category in categories)),
        content=content,
        root="",
    )


def _source_section(lesson: Lesson, context: SiteContext) -> str:
    t = context.catalog
    figures = []
    for source in lesson.sources:
        line_count = element(t, "span", "lesson.lines", ' class="file-meta"', count=len(source.text.splitlines()))
        copy = element(t, "button", "js.copy", f' type="button" class="copy" data-copy="code-{source.anchor}" hidden')
        github = esc(context.blob_url(f"{lesson.slug}/{source.name}"))
        code = code_block(source.text, "cpp", code_id=f"code-{source.anchor}", line_prefix=source.anchor)
        figures.append(
            f'<figure class="code-file" id="file-{source.anchor}"><figcaption>'
            f'<span class="filename" translate="no">{esc(source.name)}</span>{line_count}{copy}'
            f'<a class="file-link" href="{github}">GitHub</a></figcaption>{code}</figure>'
        )
    intro = ""
    if len(lesson.sources) > 1:
        names = ", ".join(
            f'<a href="#file-{source.anchor}"><code>{esc(source.name)}</code></a>' for source in lesson.sources
        )
        files = f'<span data-i18n-slot="files" dir="ltr" translate="no">{names}</span>'
        intro = element(t, "p", "lesson.split", slots={"files": files}, count=len(lesson.sources))
    return intro + "".join(figures)


def _build_section(lesson: Lesson, context: SiteContext) -> str:
    t = context.catalog
    repository = context.config.repository
    commands = [
        f"git clone {repository}.git",
        f"cd {urlsplit(repository).path.rstrip('/').split('/')[-1]}/{lesson.slug}",
        "make                # builds with AddressSanitizer by default",
        lesson.run_command,
    ]
    if lesson.test_script is not None:
        commands.append("./tests.sh          # the checks that CI runs")
    units = " ".join(source.name for source in lesson.translation_units)
    flags = " ".join(["-std=c++23", "-Wall", "-Wextra", *lesson.cxxflags])
    direct = " ".join(part for part in ["g++-14", flags, units, f"-o {lesson.slug}", *lesson.ldlibs] if part)
    extra = ""
    if lesson.cxxflags or lesson.ldlibs:
        added = ", ".join(f"<code>{esc(flag)}</code>" for flag in (*lesson.cxxflags, *lesson.ldlibs))
        extra = element(
            t,
            "p",
            "lesson.extra_flags",
            slots={
                "makefile": _code_slot("makefile", "Makefile"),
                "flags": f'<span data-i18n-slot="flags" dir="ltr" translate="no">{added}</span>',
                "common": _code_slot("common", "common.mk"),
            },
        )
    readme = f'<a href="{esc(repository)}#prerequisites" data-i18n-slot="readme" translate="no">README</a>'
    sanitizers = {
        "command": _code_slot("command", "make clean && make SANITIZE=undefined"),
        "thread": _code_slot("thread", "SANITIZE=thread"),
    }
    return (
        f"{element(t, 'p', 'lesson.requirements', slots={'readme': readme})}"
        f"{code_block(chr(10).join(commands), 'bash', numbered=False)}"
        f"{extra}"
        f"{element(t, 'p', 'lesson.direct')}"
        f"{code_block(direct, 'bash', numbered=False)}"
        f"{element(t, 'p', 'lesson.sanitizers', slots=sanitizers)}"
    )


def _output_section(lesson: Lesson, context: SiteContext) -> str:
    assert lesson.output is not None
    t = context.catalog
    lines = lesson.output.splitlines()
    hidden = len(lines) - MAX_OUTPUT_LINES
    if hidden > 0:
        lines = [*lines[:MAX_OUTPUT_LINES], f"... ({hidden} more lines)"]
    body = "\n".join(f'<span class="line">{html.escape(line, quote=False)}</span>' for line in lines)
    prompt = highlight(lesson.run_command, "bash")[0]
    note = ""
    if lesson.output_note:
        note = (
            f'<p class="callout">{element(t, "strong", "lesson.note")} '
            f"<span{ENGLISH}>{inline_markdown(lesson.output_note)}</span></p>"
        )
    return (
        f"{element(t, 'p', 'lesson.captured')}"
        '<pre class="code output" tabindex="0" dir="ltr" translate="no"><code>'
        f'<span class="line command"><span class="prompt" aria-hidden="true">$ </span>{prompt}</span>'
        f"{chr(10) if body else ''}{body}</code></pre>"
        f"{note}"
    )


def _tests_section(lesson: Lesson, context: SiteContext) -> str:
    assert lesson.test_script is not None
    t = context.catalog
    return (
        f"{element(t, 'p', 'lesson.test_script', slots={'command': _code_slot('command', 'make test')})}"
        '<figure class="code-file" id="file-tests-sh"><figcaption>'
        '<span class="filename" translate="no">tests.sh</span>'
        f'<a class="file-link" href="{esc(context.blob_url(f"{lesson.slug}/tests.sh"))}">GitHub</a></figcaption>'
        f"{code_block(lesson.test_script, 'bash', code_id='code-tests-sh', line_prefix='tests-sh')}</figure>"
    )


def render_lesson(context: SiteContext, lesson: Lesson, previous: Lesson | None, following: Lesson | None) -> str:
    """Render one lesson page."""
    t = context.catalog
    explorer_url = compiler_explorer_url(lesson, context.config.compiler_explorer)
    total_lines = sum(len(source.text.splitlines()) for source in lesson.sources)
    size_badge = (
        '<li class="badge">'
        f"{element(t, 'span', 'lesson.files', count=len(lesson.sources))} · "
        f"{element(t, 'span', 'lesson.lines', count=total_lines)}</li>"
    )

    sections: list[tuple[str, str, str]] = [
        ("learn", "section.learn", _list(lesson.learn, css="checklist")),
        ("how-it-works", "section.how", f'<div class="prose"{ENGLISH}>{block_markdown(lesson.explanation)}</div>'),
        ("source", "section.source", _source_section(lesson, context)),
        ("build", "section.build", _build_section(lesson, context)),
    ]
    if lesson.output is not None:
        sections.append(("output", "section.output", _output_section(lesson, context)))
    if lesson.test_script is not None:
        sections.append(("tests", "section.tests", _tests_section(lesson, context)))
    if lesson.pitfalls:
        sections.append(("pitfalls", "section.pitfalls", _list(lesson.pitfalls, css="pitfalls")))
    if lesson.exercises:
        sections.append(("exercises", "section.exercises", _list(lesson.exercises, tag="ol", css="exercises")))
    if lesson.references:
        links = "".join(
            f'<li><a href="{esc(reference.url)}">{inline_markdown(reference.title)}</a></li>'
            for reference in lesson.references
        )
        sections.append(("references", "section.references", f'<ul class="references"{ENGLISH}>{links}</ul>'))

    toc = "".join("<li>" + element(t, "a", key, f' href="#{anchor}"') + "</li>" for anchor, key, _ in sections)
    body = "".join(
        f'<section id="{anchor}" aria-labelledby="{anchor}-title">'
        + element(t, "h2", key, f' id="{anchor}-title"')
        + f"{html_body}</section>"
        for anchor, key, html_body in sections
    )
    pager = []
    if previous:
        pager.append(
            f'<a class="pager-prev" rel="prev" href="{previous.slug}.html">'
            f"{element(t, 'span', 'lesson.previous')}<strong{ENGLISH}>{esc(previous.title)}</strong></a>"
        )
    if following:
        pager.append(
            f'<a class="pager-next" rel="next" href="{following.slug}.html">'
            f"{element(t, 'span', 'lesson.next')}<strong{ENGLISH}>{esc(following.title)}</strong></a>"
        )
    category_key = f"category.{lesson.category}.title"
    category = t.text(category_key)
    category_link = element(t, "a", category_key, f' href="../index.html#topic-{lesson.category}"')
    edit_href = f' href="{esc(context.edit_url(f"{lesson.slug}/lesson.toml"))}"'
    run = element(t, "span", "lesson.run")
    tags = "".join(f"<li>{esc(tag)}</li>" for tag in lesson.tags)
    content = f"""
<nav class="breadcrumbs"{t.attribute({"aria-label": "lesson.breadcrumb"})}>
  <ol>
    <li>{element(t, "a", "lesson.home", ' href="../index.html"')}</li>
    <li>{category_link}</li>
    <li><span aria-current="page"{ENGLISH}>{esc(lesson.title)}</span></li>
  </ol>
</nav>
<article class="lesson">
  <header class="lesson-header">
    <h1{ENGLISH}>{esc(lesson.title)}</h1>
    <p class="lead"{ENGLISH}>{inline_markdown(lesson.summary)}</p>
    {_badges(t, lesson, size_badge)}
    <ul class="tags"{ENGLISH}{t.attribute({"aria-label": "lesson.topics"})}>{tags}</ul>
    <p class="actions">
      <a class="button primary" href="{esc(explorer_url)}" target="_blank" rel="noopener">{run}
        {element(t, "span", "lesson.new_tab", ' class="visually-hidden"')}</a>
      {element(t, "a", "lesson.github", f' class="button" href="{esc(context.tree_url(lesson.slug))}"')}
    </p>
  </header>
  <div class="lesson-layout">
    <nav class="toc"{t.attribute({"aria-label": "lesson.toc"})}>
      {element(t, "h2", "lesson.toc")}
      <ol>{toc}</ol>
    </nav>
    <div class="lesson-body">{body}
      <p class="edit-link">{element(t, "a", "lesson.edit", edit_href)}</p>
    </div>
  </div>
  <nav class="pager"{t.attribute({"aria-label": "lesson.pager"})}>{"".join(pager)}</nav>
</article>
"""
    description = plain_text(lesson.summary)
    if t.language.code != DEFAULT_LANGUAGE:
        description = f"{category} ({lesson.standard}) · {description}"
    return render_page(
        context,
        path=f"examples/{lesson.slug}.html",
        title=lesson.title,
        description=description,
        keywords=(category, lesson.standard, *lesson.tags),
        content=content,
        root="../",
        page_type="article",
    )


def render_not_found(context: SiteContext) -> str:
    """Render 404.html; links are absolute because the page is served for arbitrary paths."""
    t = context.catalog
    root = urlsplit(context.base_url).path if context.base_url else "/"
    content = f"""
<section class="hero not-found">
  <p class="eyebrow">404</p>
  {element(t, "h1", "notfound.title")}
  {element(t, "p", "notfound.text", ' class="lead"')}
  <p class="actions">{element(t, "a", "notfound.home", f' class="button primary" href="{esc(root)}index.html"')}</p>
</section>
"""
    return render_page(
        context,
        path=None,
        title=t.text("notfound.title"),
        description=t.text("notfound.text"),
        content=content,
        root=root,
    )


def render_sitemap(base_url: str, paths: list[str]) -> str:
    entries = "".join(f"  <url><loc>{xml_escape(_page_url(base_url, path))}</loc></url>\n" for path in paths)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}</urlset>\n"
    )
