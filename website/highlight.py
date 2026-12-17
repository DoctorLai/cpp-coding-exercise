"""Build-time syntax highlighting for C++ and shell snippets.

The highlighter is intentionally small and dependency-free. It produces one HTML
string per source line; token spans never cross line boundaries so pages can
number and anchor individual lines.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable, Iterator

Token = tuple[str | None, str]

CPP_KEYWORDS = frozenset(
    """
    alignas alignof and and_eq asm bitand bitor break case catch class compl concept const
    consteval constexpr constinit const_cast continue co_await co_return co_yield decltype default
    delete do dynamic_cast else enum explicit export extern final for friend goto if import inline
    module mutable namespace new noexcept not not_eq operator or or_eq override private protected
    public register reinterpret_cast requires return sizeof static static_assert static_cast struct
    switch template this thread_local throw try typedef typeid typename union using virtual volatile
    while xor xor_eq
    """.split()
)

CPP_CONSTANTS = frozenset({"true", "false", "nullptr"})

CPP_BUILTIN_TYPES = frozenset(
    """
    auto bool char char8_t char16_t char32_t double float int long short signed unsigned void wchar_t
    size_t ssize_t ptrdiff_t intptr_t uintptr_t intmax_t uintmax_t max_align_t nullptr_t
    int8_t int16_t int32_t int64_t uint8_t uint16_t uint32_t uint64_t
    """.split()
)

STD_TYPES = frozenset(
    """
    array atomic bad_function_call basic_string byte condition_variable default_delete deque
    errc exception function future ifstream invalid_argument istream jthread list lock_guard
    logic_error map memory_order mt19937 mt19937_64 multimap mutex nullopt_t ofstream optional
    ostream out_of_range pair queue random_device runtime_error scoped_lock set shared_lock
    shared_mutex shared_ptr span stack string string_view thread tuple uniform_int_distribution
    uniform_real_distribution unique_lock unique_ptr unordered_map unordered_set variant vector
    weak_ptr
    """.split()
)

_CPP_TOKEN = re.compile(
    r"""
      (?P<c>//[^\n]*|/\*.*?(?:\*/|\Z))
    | (?P<p>^[ \t]*\#[ \t]*[A-Za-z_]\w*)
    | (?P<s>(?:u8|[uUL])?R"(?P<delim>[^ ()\\\t\n"]{0,16})\(.*?\)(?P=delim)"
          | (?:u8|[uUL])?"(?:[^"\\\n]|\\.)*"(?:[A-Za-z_]\w*)?
          | (?:u8|[uUL])?'(?:[^'\\\n]|\\.)+')
    | (?P<a>\[\[[^\n]*?\]\])
    | (?P<n>(?:0[xX][0-9a-fA-F](?:'?[0-9a-fA-F])*
              | 0[bB][01](?:'?[01])*
              | (?:\d(?:'?\d)*(?:\.(?:\d(?:'?\d)*)?)? | \.\d(?:'?\d)*)(?:[eE][+-]?\d(?:'?\d)*)?)
             (?:[A-Za-z_]\w*)?)
    | (?P<id>[A-Za-z_]\w*)
    | (?P<ws>[ \t\r\f\v]+|\n)
    """,
    re.VERBOSE | re.DOTALL | re.MULTILINE,
)

_HEADER_NAME = re.compile(r'([ \t]*)(<[^>\n]*>|"[^"\n]*")')
_CALL = re.compile(r"[ \t]*\(")
_MACRO_NAME = re.compile(r"[A-Z][A-Z0-9_]+")

SHELL_KEYWORDS = frozenset(
    "if then else elif fi for while until do done case esac in function return exit set local export shift".split()
)
SHELL_COMMANDS = frozenset("awk cd echo g++ g++-14 git grep make printf sed sudo apt test".split())

_SHELL_TOKEN = re.compile(
    r"""
      (?P<c>(?:^|(?<=[ \t;]))\#[^\n]*)
    | (?P<s>'[^']*'|"(?:[^"\\]|\\.)*")
    | (?P<v>\$\{[^}\n]*\}|\$[A-Za-z_]\w*|\$[0-9@#?*!$-])
    | (?P<id>[A-Za-z_][\w+-]*)
    | (?P<ws>[ \t]+|\n)
    """,
    re.VERBOSE | re.MULTILINE,
)


def _classify_cpp_identifier(source: str, start: int, end: int) -> str | None:
    word = source[start:end]
    if word in CPP_KEYWORDS:
        return "k"
    if word in CPP_CONSTANTS:
        return "n"
    if word in CPP_BUILTIN_TYPES:
        return "t"
    if source.startswith("::", end):
        return "q"
    if _CALL.match(source, end):
        return "f"
    if source.endswith("std::", 0, start) and (word in STD_TYPES or source.startswith("<", end)):
        return "t"
    if _MACRO_NAME.fullmatch(word):
        return "m"
    if word[0].isupper():
        return "t"
    return None


def cpp_tokens(source: str) -> Iterator[Token]:
    """Split C++ source into ``(css_class, text)`` tokens that cover every character."""
    position = 0
    length = len(source)
    while position < length:
        match = _CPP_TOKEN.match(source, position)
        if match is None:
            yield None, source[position]
            position += 1
            continue
        kind = match.lastgroup
        text = match.group(0)
        if kind == "id":
            yield _classify_cpp_identifier(source, match.start(), match.end()), text
        elif kind == "ws":
            yield None, text
        else:
            yield kind, text
        position = match.end()
        if kind == "p" and text.rstrip().endswith(("include", "import")):
            header = _HEADER_NAME.match(source, position)
            if header:
                yield None, header.group(1)
                yield "s", header.group(2)
                position = header.end()


def shell_tokens(source: str) -> Iterator[Token]:
    """Split a shell script into ``(css_class, text)`` tokens that cover every character."""
    position = 0
    length = len(source)
    while position < length:
        match = _SHELL_TOKEN.match(source, position)
        if match is None:
            yield None, source[position]
            position += 1
            continue
        kind = match.lastgroup
        text = match.group(0)
        if kind == "id":
            kind = "k" if text in SHELL_KEYWORDS else "f" if text in SHELL_COMMANDS else None
        elif kind == "ws":
            kind = None
        yield kind, text
        position = match.end()


def tokens_to_lines(tokens: Iterable[Token]) -> list[str]:
    """Render tokens as escaped HTML, one string per source line."""
    lines: list[list[str]] = [[]]
    for css_class, text in tokens:
        for index, part in enumerate(text.split("\n")):
            if index:
                lines.append([])
            if not part:
                continue
            escaped = html.escape(part, quote=False)
            lines[-1].append(f'<span class="{css_class}">{escaped}</span>' if css_class else escaped)
    if len(lines) > 1 and not lines[-1]:
        lines.pop()
    return ["".join(parts) for parts in lines]


def highlight(source: str, language: str) -> list[str]:
    """Return highlighted HTML lines for ``source`` in ``language`` (cpp, shell, or text)."""
    if language in ("cpp", "c++", "h", "hpp"):
        return tokens_to_lines(cpp_tokens(source))
    if language in ("bash", "sh", "shell"):
        return tokens_to_lines(shell_tokens(source))
    if language in ("text", ""):
        return tokens_to_lines([(None, source)])
    raise ValueError(f"unsupported language: {language!r}")
