"""Tests for HTML rendering and the complete site build."""

import base64
import contextlib
import dataclasses
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

WEBSITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBSITE))

from build import LANG_DIR, OUTPUT_MARKER, asset_version, build_site, detect_build_info, main  # noqa: E402
from i18n import TranslationError, load_catalog  # noqa: E402
from lessons import LessonError, load_lesson, load_site_config  # noqa: E402
from render import (  # noqa: E402
    ADSENSE_SCRIPT,
    ANALYTICS_SCRIPT,
    GOOGLE_TAG_MANAGER,
    MAX_OUTPUT_LINES,
    BuildInfo,
    SiteContext,
    block_markdown,
    content_security_policy,
    inline_markdown,
    plain_text,
    render_lesson,
)

REPO_ROOT = WEBSITE.parent
CONFIG_PATH = WEBSITE / "site.toml"
COMMIT = "0123456789abcdef0123456789abcdef01234567"
DATE = "2026-01-02"
VOID_ELEMENTS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class PageParser(HTMLParser):
    """Collects structure, ids, links, and scripts, and records unbalanced tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.errors: list[str] = []
        self.ids: list[str] = []
        self.links: list[str] = []
        self.language = ""
        self.meta: dict[str, str] = {}
        self.canonical = ""
        self.alternates: dict[str, str] = {}
        self.inline_scripts: list[str] = []
        self.data_blocks: list[str] = []
        self.external_scripts = 0
        self.csp = ""
        self.inline_styles = 0
        self.event_handlers = 0
        self._script: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        attributes = {key: value or "" for key, value in attrs}
        if tag not in VOID_ELEMENTS:
            self.stack.append(tag)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        self.links += [attributes[key] for key in ("href", "src", "data-href") if attributes.get(key)]
        if tag == "html":
            self.language = attributes["lang"]
        if tag == "meta" and "content" in attributes:
            self.meta[attributes.get("name") or attributes.get("property", "")] = attributes["content"]
        if tag == "link" and attributes.get("rel") == "canonical":
            self.canonical = attributes["href"]
        if tag == "link" and attributes.get("rel") == "alternate":
            self.alternates[attributes["hreflang"]] = attributes["href"]
        self.inline_styles += "style" in attributes
        self.event_handlers += any(name.startswith("on") for name in attributes)
        if tag == "meta" and attributes.get("http-equiv") == "Content-Security-Policy":
            self.csp = attributes["content"]
        self.external_scripts += tag == "script" and "src" in attributes
        if tag == "script" and "src" not in attributes:
            # JSON data blocks never run, so the Content-Security-Policy does not need to allow them.
            self._script = self.data_blocks if attributes.get("type") == "application/json" else self.inline_scripts
            self._script.append("")

    def handle_endtag(self, tag):
        self._script = None
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.errors.append(f"unexpected </{tag}> while {self.stack[-3:]} are open")

    def handle_data(self, data):
        if self._script is not None:
            self._script[-1] += data


def parse(path: Path) -> PageParser:
    return parse_text(path.read_text(encoding="utf-8"))


def parse_text(page: str) -> PageParser:
    parser = PageParser()
    parser.feed(page)
    parser.close()
    return parser


def sha256(text: str) -> str:
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


class InlineMarkdownTest(unittest.TestCase):
    def test_html_is_escaped_outside_and_inside_code(self):
        self.assertEqual(inline_markdown("<b> & `a<b>`"), "&lt;b&gt; &amp; <code>a&lt;b&gt;</code>")

    def test_code_spans_are_literal(self):
        self.assertEqual(inline_markdown("`**x**` and **y**"), "<code>**x**</code> and <strong>y</strong>")
        self.assertEqual(inline_markdown("`` a`b ``"), "<code>a`b</code>")

    def test_links_allow_https_fragments_and_relative_paths(self):
        self.assertEqual(
            inline_markdown("[`x`](https://e.com/?a=1&b=2)"), '<a href="https://e.com/?a=1&amp;b=2"><code>x</code></a>'
        )
        self.assertEqual(inline_markdown("[up](#top)"), '<a href="#top">up</a>')
        self.assertEqual(inline_markdown("[next](rot47.html)"), '<a href="rot47.html">next</a>')
        self.assertEqual(inline_markdown("[w](https://w.org/Fold_(f))."), '<a href="https://w.org/Fold_(f)">w</a>.')

    def test_dangerous_link_targets_are_rejected(self):
        targets = (
            "javascript:alert(1)",
            "data:text/html,x",
            "//evil.example",
            "http://plain.example",
            "\x01javascript:x",
        )
        for target in targets:
            with self.subTest(target=target), self.assertRaises(LessonError):
                inline_markdown(f"[x]({target})")

    def test_code_spans_cannot_break_out_of_attributes(self):
        with self.assertRaisesRegex(LessonError, "code"):
            inline_markdown('See [the docs](`" ping="https://evil.example/log" x="`) now')
        self.assertEqual(inline_markdown('`"x"`'), "<code>&quot;x&quot;</code>")
        with self.assertRaisesRegex(LessonError, "private-use"):
            inline_markdown("\ue0000\ue001")

    def test_plain_text_strips_markup(self):
        self.assertEqual(plain_text("Use `std::map` and **[docs](https://e.com)**  now"), "Use std::map and docs now")


class BlockMarkdownTest(unittest.TestCase):
    def test_paragraphs_lists_and_code(self):
        rendered = block_markdown("First line\ncontinues.\n\n- one\n- `two`\n\n```cpp\nint x = 1'000;\n```\n")
        self.assertIn("<p>First line continues.</p>", rendered)
        self.assertIn("<ul><li>one</li><li><code>two</code></li></ul>", rendered)
        self.assertIn('<span class="n">1\'000</span>', rendered)
        self.assertIn('class="language-cpp"', rendered)
        self.assertIn('dir="ltr" translate="no"', rendered)

    def test_unterminated_fence_is_an_error(self):
        with self.assertRaisesRegex(LessonError, "unterminated"):
            block_markdown("```cpp\nint x;\n")


class LessonPageTest(unittest.TestCase):
    def setUp(self):
        self.context = SiteContext(load_site_config(CONFIG_PATH), load_catalog(LANG_DIR))
        self.lesson = load_lesson(REPO_ROOT / "rot47", self.context.config)

    def render(self, **context: object) -> str:
        fields = {"config": self.context.config, "catalog": self.context.catalog, **context}
        return render_lesson(SiteContext(**fields), self.lesson, None, None)

    def test_long_output_is_truncated_and_note_is_shown(self):
        self.lesson.output = "".join(f"line {number}\n" for number in range(MAX_OUTPUT_LINES + 20))
        page = self.render()
        self.assertIn(f"line {MAX_OUTPUT_LINES - 1}<", page)
        self.assertNotIn(f"line {MAX_OUTPUT_LINES}<", page)
        self.assertIn("... (20 more lines)", page)
        self.assertIn('class="callout"', page)

    def test_output_section_is_omitted_without_captured_output(self):
        self.assertNotIn('id="output"', self.render())

    def test_footer_shows_the_version_only_when_it_is_known(self):
        page = self.render(build=BuildInfo(DATE, COMMIT))
        self.assertIn(f'<time datetime="{DATE}">{DATE}</time>', page)
        self.assertIn(f'/commit/{COMMIT}"><code>{COMMIT[:7]}</code></a>', page)
        self.assertRegex(page, r'<p class="version" data-i18n="footer.version">Version: <span data-i18n-slot="version"')
        self.assertNotIn('class="version"', self.render())

    def test_asset_urls_carry_the_asset_version(self):
        page = self.render(asset_version="abc123")
        for asset in ("style.css", "site.js", "favicon.svg"):
            self.assertIn(f"../assets/{asset}?v=abc123", page)
        self.assertNotIn("?v=", self.render())

    def test_head_script_loads_every_script_under_the_matching_policy(self):
        for client in ("", "ca-pub-0123456789012345"):
            with self.subTest(adsense=bool(client)):
                config = dataclasses.replace(self.context.config, adsense_client=client)
                page = parse_text(self.render(config=config, asset_version="abc123"))
                self.assertEqual(page.external_scripts, 0)
                (script,) = page.inline_scripts
                self.assertIn(f"'sha256-{sha256(script)}'", page.csp)
                self.assertIn(json.dumps("../assets/site.js?v=abc123"), script)
                self.assertIn(json.dumps(ANALYTICS_SCRIPT), script)
                self.assertEqual(json.dumps(f"{ADSENSE_SCRIPT}?client={client}") in script, bool(client))
                if client:
                    # Google's strict policy for AdSense: scripts are trusted through the hash, nothing else is limited.
                    self.assertIn("'strict-dynamic'", page.csp)
                    self.assertNotIn("default-src", page.csp)
                else:
                    self.assertIn("default-src 'none'", page.csp)
                    self.assertIn(GOOGLE_TAG_MANAGER, page.csp)

    def test_lesson_text_is_english_and_code_stays_left_to_right(self):
        page = self.render()
        self.assertIn('<h1 lang="en" dir="ltr">', page)
        self.assertIn("/edit/main/rot47/lesson.toml", page)
        for pre in re.findall(r"<pre [^>]*>", page):
            self.assertIn('dir="ltr" translate="no"', pre)


class SiteBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.output = Path(cls.tmp.name) / "site"
        cls.pages = build_site(
            root=REPO_ROOT,
            output=cls.output,
            config_path=CONFIG_PATH,
            base_url="https://example.github.io/project",
            commit=COMMIT,
            date=DATE,
        )
        cls.html_files = sorted(cls.output.rglob("*.html"))
        cls.parsed = {path: parse(path) for path in cls.html_files}
        cls.catalog = load_catalog(LANG_DIR)
        cls.adsense = bool(load_site_config(CONFIG_PATH).adsense_client)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_expected_files_exist(self):
        examples = sorted(path.parent.name for path in REPO_ROOT.glob("*/lesson.toml"))
        self.assertEqual(sorted(path.stem for path in (self.output / "examples").glob("*.html")), examples)
        for name in (
            "index.html",
            "404.html",
            "sitemap.xml",
            "assets/style.css",
            "assets/site.js",
            "assets/favicon.svg",
        ):
            self.assertTrue((self.output / name).is_file(), name)

    def test_language_files_are_published_minified(self):
        published = sorted(path.name for path in (self.output / "lang").glob("*.json"))
        self.assertEqual(published, sorted(path.name for path in LANG_DIR.glob("*.json")))
        for name in published:
            with self.subTest(language=name):
                text = (self.output / "lang" / name).read_text(encoding="utf-8")
                self.assertNotIn("\n", text)
                self.assertEqual(json.loads(text), json.loads((LANG_DIR / name).read_text(encoding="utf-8")))

    def test_pages_are_well_formed_with_unique_ids(self):
        for path, page in self.parsed.items():
            with self.subTest(page=path.name):
                self.assertEqual(page.errors, [])
                self.assertEqual(page.stack, [])
                duplicates = {item for item in page.ids if page.ids.count(item) > 1}
                self.assertEqual(duplicates, set())

    def test_internal_links_and_fragments_resolve(self):
        ids = {path.resolve(): set(page.ids) for path, page in self.parsed.items()}
        for path, page in self.parsed.items():
            for link in page.links:
                parts = urlsplit(link)
                if parts.scheme in ("http", "https"):
                    continue
                with self.subTest(page=path.name, link=link):
                    self.assertEqual(parts.scheme, "")
                    if parts.path.startswith("/"):
                        target = self.output / parts.path.removeprefix("/project/").lstrip("/")
                    else:
                        target = (path.parent / parts.path) if parts.path else path
                    if parts.path.endswith("/"):
                        target /= "index.html"
                    self.assertTrue(target.is_file(), f"missing {target}")
                    if parts.fragment:
                        self.assertIn(parts.fragment, ids[target.resolve()])

    def test_every_asset_url_carries_the_same_version(self):
        versions = set()
        for path, page in self.parsed.items():
            for link in page.links:
                if "assets/" in link:
                    with self.subTest(page=path.name, link=link):
                        self.assertRegex(link, r"\?v=[0-9a-f]{12}$")
                        versions.add(link.rsplit("=", 1)[1])
        self.assertEqual(len(versions), 1)

    def test_pages_satisfy_the_content_security_policy(self):
        for path, page in self.parsed.items():
            with self.subTest(page=path.name):
                (script,) = page.inline_scripts
                self.assertEqual(page.csp, content_security_policy(script, adsense=self.adsense))
                self.assertEqual(page.external_scripts, 0)
                self.assertEqual(page.inline_styles, 0)
                self.assertEqual(page.event_handlers, 0)

    def test_pages_embed_the_local_messages_that_site_js_needs(self):
        for path, page in self.parsed.items():
            with self.subTest(page=path):
                messages = self.catalog.english.messages | self.catalog.languages[page.language].messages
                expected = {key: value for key, value in messages.items() if key.startswith("js.")}
                self.assertEqual(len(page.data_blocks), 1)
                self.assertNotIn("<", page.data_blocks[0])
                self.assertEqual(json.loads(page.data_blocks[0]), expected)

    def test_translations_and_metadata_are_in_the_html_source(self):
        for code in ("zh-CN", "zh-TW", "ar"):
            with self.subTest(language=code):
                language = self.catalog.languages[code]
                messages = language.messages
                home = self.output / code / "index.html"
                source = home.read_text(encoding="utf-8")
                self.assertIn(f'<html lang="{code}" dir="{language.direction}">', source)
                self.assertIn(f'<h1 data-i18n="home.title">{messages["home.title"]}</h1>', source)
                self.assertEqual(self.parsed[home].meta["description"], messages["site.description"])
                self.assertIn(messages["category.oop.title"], self.parsed[home].meta["keywords"])
                lesson = self.parsed[self.output / code / "examples" / "rot47.html"]
                self.assertIn(messages["category.algorithms.title"], lesson.meta["description"])
                self.assertIn("ROT47", lesson.meta["description"])
                self.assertNotIn("`", lesson.meta["description"])
                self.assertIn("std::views::transform", lesson.meta["keywords"])

    def test_sitemap_and_canonical_links_use_the_base_url(self):
        sitemap = (self.output / "sitemap.xml").read_text()
        base = "https://example.github.io/project/"
        urls = re.findall(r"<loc>(.*?)</loc>", sitemap)
        self.assertCountEqual(urls, [self.parsed[self.output / path].canonical for path in self.pages])
        self.assertNotIn(f"{base}404.html", urls)
        for path in ("index.html", "examples/rot47.html"):
            suffix = "" if path == "index.html" else path
            alternates = {code: f"{base}{code}/{suffix}" for code in self.catalog.languages}
            alternates["en"] = alternates["x-default"] = base + suffix
            for language in self.catalog.ordered():
                root = self.output if language.code == "en" else self.output / language.code
                page = self.parsed[root / path]
                with self.subTest(path=root / path):
                    self.assertEqual(page.canonical, alternates[language.code])
                    self.assertEqual(page.alternates, alternates)
                    self.assertEqual(page.meta["og:url"], page.canonical)
                    self.assertEqual(page.meta["og:description"], page.meta["description"])
        missing = self.parsed[self.output / "404.html"]
        self.assertEqual(missing.meta["robots"], "noindex")
        self.assertFalse(missing.canonical or missing.alternates)
        self.assertRegex((self.output / "404.html").read_text(), r'href="/project/assets/style\.css\?v=[0-9a-f]+"')

    def test_home_page_has_one_card_per_lesson(self):
        index = (self.output / "index.html").read_text()
        card_links = re.findall(r'<li class="card"[^>]*><h4[^>]*><a href="([^"]+)">', index)
        self.assertCountEqual(card_links, [path for path in self.pages if path.startswith("examples/")])

    def test_every_page_shows_the_version(self):
        for path in self.html_files:
            with self.subTest(page=path.name):
                self.assertIn(f'/commit/{COMMIT}"><code>{COMMIT[:7]}</code>', path.read_text(encoding="utf-8"))


class BuildInfoTest(unittest.TestCase):
    def test_explicit_commit_and_date_do_not_need_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = detect_build_info(Path(tmp), COMMIT, DATE)
        self.assertEqual(info, BuildInfo(DATE, COMMIT))
        assert info is not None
        self.assertEqual(info.label, f"{DATE} (0123456)")

    def test_values_are_validated(self):
        for commit, date, option in (
            ("main; rm -rf /", "", "--commit"),
            ("ABCDEF1", "", "--commit"),
            ("", "2026-1-2", "--date"),
        ):
            with self.subTest(commit=commit, date=date), self.assertRaisesRegex(LessonError, option):
                detect_build_info(REPO_ROOT, commit, date)

    def test_without_git_there_is_no_version_unless_a_commit_needs_a_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(detect_build_info(Path(tmp)))
            with self.assertRaisesRegex(LessonError, "--date is required"):
                detect_build_info(Path(tmp), COMMIT)

    @unittest.skipUnless(shutil.which("git") and (REPO_ROOT / ".git").exists(), "needs a git checkout")
    def test_reads_the_commit_and_its_date_from_git(self):
        head = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        info = detect_build_info(REPO_ROOT)
        assert info is not None
        self.assertEqual(info.commit, head)
        self.assertRegex(info.date, r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(detect_build_info(REPO_ROOT, date="2000-01-01"), BuildInfo("2000-01-01", head))


class AssetVersionTest(unittest.TestCase):
    def test_version_changes_when_any_file_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp)
            (assets / "style.css").write_text("a")
            first = asset_version(assets, {"lang/en.json": "{}"})
            self.assertRegex(first, r"^[0-9a-f]{12}$")
            self.assertEqual(asset_version(assets, {"lang/en.json": "{}"}), first)
            self.assertNotEqual(asset_version(assets, {"lang/en.json": "{ }"}), first)
            (assets / "style.css").write_text("b")
            self.assertNotEqual(asset_version(assets, {"lang/en.json": "{}"}), first)


class TranslationCheckTest(unittest.TestCase):
    def build(self, lang_dir: Path, config_path: Path = CONFIG_PATH) -> str:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()) as stderr:
            build_site(
                root=REPO_ROOT,
                output=Path(tmp) / "out",
                config_path=config_path,
                lang_dir=lang_dir,
                commit=COMMIT,
                date=DATE,
            )
        return stderr.getvalue()

    def test_missing_translations_are_reported_as_warnings(self):
        english = json.loads((LANG_DIR / "en.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            lang_dir = Path(tmp)
            shutil.copy(LANG_DIR / "en.json", lang_dir)
            german = {"meta": {"name": "Deutsch", "dir": "ltr"}, "messages": {"site.title": "C++-Übungen"}}
            (lang_dir / "de.json").write_text(json.dumps(german), encoding="utf-8")
            warnings = self.build(lang_dir)
        missing = len(english["messages"]) - 1
        self.assertIn(f"warning: lang/de.json does not translate {missing} message(s): ", warnings)

    def test_every_category_needs_english_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = Path(tmp) / "site.toml"
            config = CONFIG_PATH.read_text(encoding="utf-8")
            config_path.write_text(config.replace('"concurrency"]', '"concurrency", "networking"]'), encoding="utf-8")
            with self.assertRaisesRegex(TranslationError, "category.networking.description, category.networking.title"):
                self.build(LANG_DIR, config_path)


class BuildSafetyTest(unittest.TestCase):
    def test_refuses_to_replace_a_directory_it_did_not_create(self):
        with tempfile.TemporaryDirectory() as tmp:
            keep = Path(tmp) / "keep.txt"
            keep.write_text("important")
            with self.assertRaisesRegex(LessonError, "refusing to overwrite"):
                build_site(root=REPO_ROOT, output=Path(tmp), config_path=CONFIG_PATH)
            self.assertTrue(keep.exists())

    def test_rebuilds_its_own_output_and_validates_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "site"
            build_site(root=REPO_ROOT, output=output, config_path=CONFIG_PATH)
            (output / "stale.html").write_text("old")
            build_site(root=REPO_ROOT, output=output, config_path=CONFIG_PATH)
            self.assertFalse((output / "stale.html").exists())
            self.assertTrue((output / OUTPUT_MARKER).exists())
            self.assertEqual(parse(output / "index.html").canonical, "https://doctorlai.github.io/cpp-coding-exercise/")
            self.assertTrue((output / "sitemap.xml").is_file())
            for invalid in ("example.com", "https://example.com/?q=x", "https://example.com/#topic"):
                with self.assertRaisesRegex(LessonError, "--base-url"):
                    build_site(root=REPO_ROOT, output=output, config_path=CONFIG_PATH, base_url=invalid)

    def test_command_line_reports_errors_with_exit_status(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(main(["--root", tmp, "--output", str(Path(tmp) / "out")]), 1)
            self.assertEqual(main(["--output", str(Path(tmp) / "out"), "--date", "tomorrow"]), 1)
        self.assertIn("error: no examples found", stderr.getvalue())
        self.assertIn("error: --date must have the form YYYY-MM-DD", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
