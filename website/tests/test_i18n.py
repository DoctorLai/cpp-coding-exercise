"""Tests for the translation catalog and the repository's language files."""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

WEBSITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBSITE))

from i18n import DEFAULT_LANGUAGE, Catalog, Language, TranslationError, load_catalog  # noqa: E402

LANG_DIR = WEBSITE / "lang"
# Primary language subtags written right to left.
RTL_LANGUAGES = {"ar", "ckb", "dv", "fa", "he", "ps", "sd", "ug", "ur", "yi"}
META = {"name": "Deutsch", "dir": "ltr"}
ENGLISH = {
    "meta": {"name": "English", "dir": "ltr"},
    "messages": {
        "page.title": "Welcome",
        "page.status": "Showing {shown} of {total}",
        "page.files": {"one": "{count} file", "other": "{count} files"},
        "page.source": "Built from {repository} & friends <3",
    },
}


def forms(message):
    return message.values() if isinstance(message, dict) else (message,)


class LanguageFilesTest(unittest.TestCase):
    """Checks that the build cannot make about the repository's own translations."""

    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog(LANG_DIR)

    def test_english_comes_first_and_chinese_has_both_scripts(self):
        codes = [language.code for language in self.catalog.ordered()]
        self.assertEqual(codes[0], DEFAULT_LANGUAGE)
        self.assertLessEqual({"zh-CN", "zh-TW"}, set(codes))

    def test_right_to_left_languages_are_marked(self):
        for language in self.catalog.ordered():
            with self.subTest(language=language.code):
                expected = "rtl" if language.code.split("-")[0] in RTL_LANGUAGES else "ltr"
                self.assertEqual(language.direction, expected)

    def test_right_to_left_text_keeps_cpp_readable(self):
        # Without a left-to-right mark after "C++", right-to-left text displays it as "++C".
        for language in self.catalog.ordered():
            if language.direction != "rtl":
                continue
            for key, message in language.messages.items():
                for form in forms(message):
                    with self.subTest(language=language.code, key=key):
                        self.assertNotRegex(form, r"C\+\+(?!\u200e)")

    def test_messages_are_plain_text(self):
        # site.js inserts translations as text, so markup would be shown literally.
        for language in self.catalog.ordered():
            for key, message in language.messages.items():
                for form in forms(message):
                    with self.subTest(language=language.code, key=key):
                        self.assertNotRegex(form, r"</?[A-Za-z]")

    def test_site_js_uses_only_known_messages(self):
        source = (WEBSITE / "assets" / "site.js").read_text(encoding="utf-8")
        used = set(re.findall(r'translate\("([a-z0-9_.]+)"', source))
        self.assertTrue(used)
        self.assertLessEqual(used, set(self.catalog.english.messages))


class CatalogValidationTest(unittest.TestCase):
    def load(self, files: dict[str, object]) -> Catalog:
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in files.items():
                text = data if isinstance(data, str) else json.dumps(data)
                (Path(tmp) / name).write_text(text, encoding="utf-8")
            return load_catalog(Path(tmp))

    def assert_invalid(self, german: object, message: str, name: str = "de.json") -> None:
        with self.assertRaisesRegex(TranslationError, message):
            self.load({"en.json": ENGLISH, name: german})

    def test_translations_may_omit_messages_and_the_count(self):
        german = {
            "meta": META,
            "messages": {"page.title": "Willkommen", "page.files": {"one": "eine Datei", "other": "{count} Dateien"}},
        }
        catalog = self.load({"en.json": ENGLISH, "de.json": german})
        self.assertEqual([language.code for language in catalog.ordered()], ["en", "de"])
        self.assertEqual(catalog.missing("de"), ["page.source", "page.status"])
        localized = Catalog(catalog.languages, "de")
        self.assertEqual(localized.text("page.files", count=1), "eine Datei")
        self.assertEqual(localized.text("page.status", shown=1, total=2), "Showing 1 of 2")

    def test_english_is_required(self):
        with self.assertRaisesRegex(TranslationError, "en.json is missing"):
            self.load({"de.json": {"meta": META, "messages": {}}})
        with self.assertRaisesRegex(TranslationError, "no language files"):
            self.load({})

    def test_file_structure_is_checked(self):
        cases = [
            ({"meta": META, "messages": {}}, "must be a language code", "German.json"),
            ("{", "invalid JSON", "de.json"),
            ({"messages": {}}, "exactly the keys 'meta' and 'messages'", "de.json"),
            ({"meta": {"name": "Deutsch"}, "messages": {}}, "'meta' must have exactly", "de.json"),
            ({"meta": {"name": " ", "dir": "ltr"}, "messages": {}}, "meta.name", "de.json"),
            ({"meta": {"name": "Deutsch", "dir": "up"}, "messages": {}}, "meta.dir", "de.json"),
            ({"meta": META, "messages": []}, "'messages' must be an object", "de.json"),
        ]
        for data, message, name in cases:
            with self.subTest(message=message):
                self.assert_invalid(data, message, name)

    def test_messages_are_checked(self):
        cases = [
            ({"Page.Title": "x"}, "invalid message key"),
            ({"page.title": " "}, "is empty"),
            ({"page.title": 3}, "must be a string or an object"),
            ({"page.files": {"one": "eine"}}, "needs an 'other' form"),
            ({"page.files": {"other": "x", "plenty": "y"}}, "needs an 'other' form"),
            ({"page.files": {"other": ""}}, "has an empty form"),
            ({"page.subtitle": "x"}, "unknown message key 'page.subtitle'"),
            ({"page.title": {"other": "x"}}, "must be a single string"),
            ({"page.files": "Dateien"}, "must be plural forms"),
            ({"page.status": "{shown} von {all}"}, "must use the placeholders"),
            ({"page.status": "{shown} angezeigt"}, "must use the placeholders"),
        ]
        for messages, message in cases:
            with self.subTest(messages=messages):
                self.assert_invalid({"meta": META, "messages": messages}, message)


class CatalogRenderingTest(unittest.TestCase):
    def setUp(self):
        english = Language("en", "English", "ltr", ENGLISH["messages"])
        self.catalog = Catalog({"en": english})

    def test_text_fills_parameters_and_picks_english_plurals(self):
        self.assertEqual(self.catalog.text("page.status", shown=1200, total=2), "Showing 1,200 of 2")
        self.assertEqual(self.catalog.text("page.files", count=1), "1 file")
        self.assertEqual(self.catalog.text("page.files", count=0), "0 files")
        with self.assertRaisesRegex(TranslationError, "needs a 'count'"):
            self.catalog.text("page.files")
        with self.assertRaisesRegex(TranslationError, "no message 'page.nope'"):
            self.catalog.text("page.nope")

    def test_markup_escapes_text_and_inserts_slots(self):
        link = '<a data-i18n-slot="repository" href="https://e.com">repo</a>'
        self.assertEqual(
            self.catalog.markup("page.source", {"repository": link}), f"Built from {link} &amp; friends &lt;3"
        )
        with self.assertRaisesRegex(TranslationError, "must carry data-i18n-slot"):
            self.catalog.markup("page.source", {"repository": "<a>repo</a>"})
        with self.assertRaisesRegex(TranslationError, "needs a value for '{total}'"):
            self.catalog.markup("page.status", shown=1)

    def test_attributes_let_the_script_find_messages(self):
        self.assertEqual(self.catalog.attrs("page.title"), ' data-i18n="page.title"')
        self.assertEqual(
            self.catalog.attrs("page.files", count=2),
            ' data-i18n="page.files" data-i18n-params="{&quot;count&quot;:2}"',
        )
        self.assertEqual(
            self.catalog.attribute({"aria-label": "page.title"}),
            ' aria-label="Welcome" data-i18n-attr="aria-label=page.title"',
        )
        with self.assertRaisesRegex(TranslationError, "missing the message.*page.nope"):
            self.catalog.require(["page.title", "page.nope"])


if __name__ == "__main__":
    unittest.main()
