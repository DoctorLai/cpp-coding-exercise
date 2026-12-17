"""Tests for the build-time syntax highlighter."""

import html
import re
import sys
import unittest
from pathlib import Path

WEBSITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEBSITE))

from highlight import cpp_tokens, highlight, shell_tokens  # noqa: E402

REPO_ROOT = WEBSITE.parent
TAG = re.compile(r"<[^>]+>")


def strip_markup(lines: list[str]) -> str:
    return "\n".join(html.unescape(TAG.sub("", line)) for line in lines)


def classified(tokens) -> list[tuple[str, str]]:
    return [(css, text) for css, text in tokens if css]


class RoundTripTest(unittest.TestCase):
    def test_every_repository_file_round_trips_line_by_line(self):
        files = [
            (path, "cpp")
            for pattern in ("*/*.cpp", "*/*.hpp", "*/*.h")
            for path in REPO_ROOT.glob(pattern)
            if not path.parts[-2].startswith(("_", "."))
        ]
        files += [(path, "bash") for path in REPO_ROOT.glob("*/tests.sh")]
        self.assertGreater(len(files), 20)
        for path, language in files:
            with self.subTest(path=path.relative_to(REPO_ROOT)):
                source = path.read_text(encoding="utf-8")
                lines = highlight(source, language)
                self.assertEqual(len(lines), len(source.splitlines()))
                self.assertEqual(strip_markup(lines), "\n".join(source.splitlines()))


class CppTokenTest(unittest.TestCase):
    def test_digit_separators_stay_inside_one_number(self):
        self.assertEqual(classified(cpp_tokens("x = 1'000'000;")), [("n", "1'000'000")])

    def test_number_suffixes_and_hex(self):
        self.assertEqual(classified(cpp_tokens("0x9e3779b97f4a7c15ULL")), [("n", "0x9e3779b97f4a7c15ULL")])
        self.assertEqual(classified(cpp_tokens("1e-9 + .5f")), [("n", "1e-9"), ("n", ".5f")])

    def test_raw_string_may_contain_quotes_and_parentheses(self):
        self.assertEqual(classified(cpp_tokens('auto s = R"x(a)"b)x";')), [("t", "auto"), ("s", 'R"x(a)"b)x"')])

    def test_character_literals_and_prefixed_strings(self):
        tokens = classified(cpp_tokens("char c = '\\n'; auto s = u8\"hi\"s;"))
        self.assertIn(("s", "'\\n'"), tokens)
        self.assertIn(("s", 'u8"hi"s'), tokens)

    def test_include_directive_highlights_header_name(self):
        self.assertEqual(classified(cpp_tokens("#include <iostream>")), [("p", "#include"), ("s", "<iostream>")])

    def test_indented_directive_after_code(self):
        tokens = classified(cpp_tokens("int x;\n  #  define TWICE(a) a"))
        self.assertIn(("p", "  #  define"), tokens)

    def test_identifier_classes(self):
        tokens = dict((text, css) for css, text in cpp_tokens("std::vector<int> v; v.size(); MyType t; MAX_SIZE;"))
        self.assertEqual(tokens["std"], "q")
        self.assertEqual(tokens["vector"], "t")
        self.assertEqual(tokens["int"], "t")
        self.assertEqual(tokens["size"], "f")
        self.assertEqual(tokens["MyType"], "t")
        self.assertEqual(tokens["MAX_SIZE"], "m")

    def test_block_comment_spans_are_closed_on_every_line(self):
        self.assertEqual(
            highlight("/* a\nb */ x", "cpp"), ['<span class="c">/* a</span>', '<span class="c">b */</span> x']
        )

    def test_markup_characters_are_escaped(self):
        line = highlight("if (a < b && c > d) {}", "cpp")[0]
        self.assertIn("&lt;", line)
        self.assertIn("&amp;&amp;", line)
        self.assertIn("&gt;", line)
        self.assertNotIn(" < ", TAG.sub("", line))


class ShellTokenTest(unittest.TestCase):
    def test_comments_strings_variables_and_keywords(self):
        tokens = classified(shell_tokens('#!/bin/bash\nif [ "$x" != "y" ]; then echo ${y} $#; fi # done'))
        self.assertEqual(tokens[0], ("c", "#!/bin/bash"))
        self.assertIn(("k", "if"), tokens)
        self.assertIn(("s", '"$x"'), tokens)
        self.assertIn(("v", "${y}"), tokens)
        self.assertIn(("v", "$#"), tokens)
        self.assertEqual(tokens[-1], ("c", "# done"))

    def test_hash_inside_word_is_not_a_comment(self):
        self.assertNotIn("c", {css for css, _ in shell_tokens("echo a#b")})


class HighlightTest(unittest.TestCase):
    def test_trailing_newline_does_not_add_an_empty_line(self):
        self.assertEqual(highlight("a\nb\n", "text"), ["a", "b"])
        self.assertEqual(highlight("a\n\nb", "text"), ["a", "", "b"])

    def test_unknown_language_is_rejected(self):
        with self.assertRaises(ValueError):
            highlight("x", "cobol")


if __name__ == "__main__":
    unittest.main()
