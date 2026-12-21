"""Discover the repository's examples and load their lesson metadata.

Every top-level directory with a ``Makefile`` is an example (the same rule the
top-level Makefile uses). Each example describes itself in ``lesson.toml``; this
module validates that file and gathers the sources, test script, and build flags.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shlex
import subprocess
import tomllib
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LESSON_FILE = "lesson.toml"
TEST_SCRIPT = "tests.sh"
LEVELS = ("beginner", "intermediate", "advanced")
STANDARDS = ("C++98", "C++11", "C++14", "C++17", "C++20", "C++23", "C++26")
SOURCE_SUFFIXES = frozenset({".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx", ".h"})
TRANSLATION_UNIT_SUFFIXES = frozenset({".cpp", ".cc", ".cxx"})
COMPILER_EXPLORER_URL = "https://godbolt.org/clientstate/"
# Libraries that GCC links implicitly on glibc systems.
IMPLICIT_LIBRARIES = frozenset({"-lpthread", "-lm"})

_FLAG_LINE = re.compile(r"^(CXXFLAGS|LDLIBS)\s*\+=\s*([^#]*)")
_LOCAL_INCLUDE = re.compile(r'^\s*#\s*include\s*"([^"]+)"')
_CATEGORY_ID = re.compile(r"^[a-z][a-z0-9-]*$")
_ADSENSE_CLIENT = re.compile(r"^ca-pub-\d{16}$")


class LessonError(ValueError):
    """Raised when site configuration or lesson metadata is invalid."""


@dataclass(frozen=True)
class CompilerExplorerLibrary:
    id: str
    version: str


@dataclass(frozen=True)
class CompilerExplorerConfig:
    compiler: str
    options: str
    libraries: dict[str, CompilerExplorerLibrary]


@dataclass(frozen=True)
class SiteConfig:
    repository: str
    branch: str
    compiler_explorer: CompilerExplorerConfig
    categories: tuple[str, ...]
    # The Google AdSense publisher ID while ads are enabled, otherwise empty.
    adsense_client: str = ""
    base_url: str = ""


@dataclass(frozen=True)
class Reference:
    title: str
    url: str


@dataclass(frozen=True)
class SourceFile:
    name: str
    text: str

    @property
    def anchor(self) -> str:
        return re.sub(r"[^A-Za-z0-9]+", "-", self.name).strip("-").lower()


@dataclass
class Lesson:
    slug: str
    directory: Path
    title: str
    summary: str
    category: str
    level: str
    standard: str
    tags: tuple[str, ...]
    learn: tuple[str, ...]
    explanation: str
    pitfalls: tuple[str, ...]
    exercises: tuple[str, ...]
    references: tuple[Reference, ...]
    args: tuple[str, ...]
    output_note: str
    sources: tuple[SourceFile, ...]
    test_script: str | None
    cxxflags: tuple[str, ...]
    ldlibs: tuple[str, ...]
    output: str | None = None

    @property
    def run_command(self) -> str:
        return shlex.join([f"./{self.slug}", *self.args])

    @property
    def translation_units(self) -> tuple[SourceFile, ...]:
        return tuple(source for source in self.sources if Path(source.name).suffix in TRANSLATION_UNIT_SUFFIXES)


class _Table:
    """Typed accessors over a TOML table that report errors with their location."""

    def __init__(self, data: dict[str, Any], where: str) -> None:
        self.data = data
        self.where = where

    def reject_unknown(self, allowed: set[str]) -> None:
        unknown = sorted(set(self.data) - allowed)
        if unknown:
            raise LessonError(f"{self.where}: unknown key(s): {', '.join(unknown)}")

    def string(self, key: str, *, required: bool = True, default: str = "") -> str:
        value = self.data.get(key)
        if value is None:
            if required:
                raise LessonError(f"{self.where}: missing required key '{key}'")
            return default
        if not isinstance(value, str) or not value.strip():
            raise LessonError(f"{self.where}: '{key}' must be a non-empty string")
        return value.strip()

    def strings(self, key: str, *, required: bool = True, allow_empty_items: bool = False) -> tuple[str, ...]:
        value = self.data.get(key)
        if value is None:
            if required:
                raise LessonError(f"{self.where}: missing required key '{key}'")
            return ()
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise LessonError(f"{self.where}: '{key}' must be an array of strings")
        if required and not value:
            raise LessonError(f"{self.where}: '{key}' must not be empty")
        if not allow_empty_items and any(not item.strip() for item in value):
            raise LessonError(f"{self.where}: '{key}' must not contain empty strings")
        return tuple(item if allow_empty_items else item.strip() for item in value)

    def choice(self, key: str, choices: tuple[str, ...]) -> str:
        value = self.string(key)
        if value not in choices:
            raise LessonError(f"{self.where}: '{key}' must be one of {', '.join(choices)}; got '{value}'")
        return value

    def tables(self, key: str) -> list[_Table]:
        value = self.data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
            raise LessonError(f"{self.where}: '{key}' must be an array of tables")
        return [_Table(item, f"{self.where} [{key} #{index + 1}]") for index, item in enumerate(value)]


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except FileNotFoundError as error:
        raise LessonError(f"{path}: file not found") from error
    except tomllib.TOMLDecodeError as error:
        raise LessonError(f"{path}: invalid TOML: {error}") from error


def _https_url(table: _Table, key: str) -> str:
    url = table.string(key)
    if not url.startswith("https://"):
        raise LessonError(f"{table.where}: '{key}' must be an https:// URL")
    return url


def _adsense_client(table: _Table) -> str:
    """Return the AdSense publisher ID from the optional [adsense] table, or "" while ads are disabled."""
    data = table.data.get("adsense")
    if data is None:
        return ""
    if not isinstance(data, dict):
        raise LessonError(f"{table.where}: 'adsense' must be a table")
    adsense = _Table(data, f"{table.where} [adsense]")
    adsense.reject_unknown({"enabled", "client"})
    enabled = adsense.data.get("enabled")
    if not isinstance(enabled, bool):
        raise LessonError(f"{adsense.where}: 'enabled' must be true or false")
    client = adsense.string("client")
    if not _ADSENSE_CLIENT.match(client):
        raise LessonError(
            f"{adsense.where}: 'client' must be an AdSense publisher ID such as 'ca-pub-0123456789012345'"
        )
    return client if enabled else ""


def load_site_config(path: Path) -> SiteConfig:
    """Load and validate ``website/site.toml``."""
    table = _Table(_read_toml(path), str(path))
    table.reject_unknown({"repository", "base_url", "branch", "compiler_explorer", "categories", "adsense"})

    explorer_data = table.data.get("compiler_explorer")
    if not isinstance(explorer_data, dict):
        raise LessonError(f"{path}: missing [compiler_explorer] table")
    explorer = _Table(explorer_data, f"{path} [compiler_explorer]")
    explorer.reject_unknown({"compiler", "options", "libraries"})
    libraries_data = explorer.data.get("libraries", {})
    if not isinstance(libraries_data, dict):
        raise LessonError(f"{explorer.where}: 'libraries' must be a table")
    libraries = {}
    for name, value in libraries_data.items():
        if not isinstance(value, dict):
            raise LessonError(f"{explorer.where}: library '{name}' must be a table")
        library = _Table(value, f"{explorer.where} [libraries.{name}]")
        library.reject_unknown({"id", "version"})
        libraries[name] = CompilerExplorerLibrary(library.string("id"), library.string("version"))

    categories = table.strings("categories")
    if any(not _CATEGORY_ID.match(category) for category in categories):
        raise LessonError(f"{path}: category ids must be lowercase words such as 'oop' or 'data-structures'")
    if len(categories) != len(set(categories)):
        raise LessonError(f"{path}: category ids must be unique")

    return SiteConfig(
        repository=_https_url(table, "repository").rstrip("/"),
        base_url=table.string("base_url", required=False),
        branch=table.string("branch"),
        compiler_explorer=CompilerExplorerConfig(
            compiler=explorer.string("compiler"),
            options=explorer.string("options"),
            libraries=libraries,
        ),
        categories=categories,
        adsense_client=_adsense_client(table),
    )


def discover_example_dirs(root: Path) -> list[Path]:
    """Return example directories: top-level directories that contain a Makefile."""
    return sorted(path.parent for path in root.glob("*/Makefile") if not path.parent.name.startswith("."))


def parse_makefile_flags(makefile: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return the ``CXXFLAGS +=`` and ``LDLIBS +=`` additions made by an example Makefile."""
    flags: dict[str, list[str]] = {"CXXFLAGS": [], "LDLIBS": []}
    for line in makefile.splitlines():
        match = _FLAG_LINE.match(line.strip())
        if match:
            flags[match.group(1)].extend(shlex.split(match.group(2)))
    return tuple(flags["CXXFLAGS"]), tuple(flags["LDLIBS"])


def _ordered_sources(directory: Path, preferred: tuple[str, ...], where: str) -> tuple[SourceFile, ...]:
    names = sorted(path.name for path in directory.iterdir() if path.is_file() and path.suffix in SOURCE_SUFFIXES)
    if not names:
        raise LessonError(f"{where}: no C++ source files found")
    missing = [name for name in preferred if name not in names]
    if missing:
        raise LessonError(f"{where}: 'files' lists missing source file(s): {', '.join(missing)}")
    if len(preferred) != len(set(preferred)):
        raise LessonError(f"{where}: 'files' must not repeat a file")
    default_first = ("main.cpp",) if "main.cpp" in names and not preferred else ()
    order = [*preferred, *default_first]
    order += [name for name in names if name not in order]
    return tuple(SourceFile(name, (directory / name).read_text(encoding="utf-8")) for name in order)


def load_lesson(directory: Path, config: SiteConfig) -> Lesson:
    """Load and validate ``<directory>/lesson.toml`` together with the example's files."""
    path = directory / LESSON_FILE
    table = _Table(_read_toml(path), str(path))
    table.reject_unknown(
        {
            "title",
            "summary",
            "category",
            "level",
            "standard",
            "tags",
            "learn",
            "explanation",
            "pitfalls",
            "exercises",
            "references",
            "args",
            "output_note",
            "files",
        }
    )

    references = []
    for reference in table.tables("references"):
        reference.reject_unknown({"title", "url"})
        references.append(Reference(reference.string("title"), _https_url(reference, "url")))

    category = table.string("category")
    if category not in config.categories:
        known = ", ".join(config.categories)
        raise LessonError(f"{path}: 'category' must be one of {known}; got '{category}'")

    makefile = (directory / "Makefile").read_text(encoding="utf-8")
    cxxflags, ldlibs = parse_makefile_flags(makefile)
    test_script = directory / TEST_SCRIPT

    return Lesson(
        slug=directory.name,
        directory=directory,
        title=table.string("title"),
        summary=table.string("summary"),
        category=category,
        level=table.choice("level", LEVELS),
        standard=table.choice("standard", STANDARDS),
        tags=table.strings("tags"),
        learn=table.strings("learn"),
        explanation=table.string("explanation"),
        pitfalls=table.strings("pitfalls", required=False),
        exercises=table.strings("exercises", required=False),
        references=tuple(references),
        args=table.strings("args", required=False, allow_empty_items=True),
        output_note=table.string("output_note", required=False),
        sources=_ordered_sources(directory, table.strings("files", required=False), str(path)),
        test_script=test_script.read_text(encoding="utf-8") if test_script.is_file() else None,
        cxxflags=cxxflags,
        ldlibs=ldlibs,
    )


def load_lessons(root: Path, config: SiteConfig) -> list[Lesson]:
    """Load every example's lesson, reporting all invalid lessons at once."""
    lessons, errors = [], []
    for directory in discover_example_dirs(root):
        try:
            lessons.append(load_lesson(directory, config))
        except LessonError as error:
            errors.append(str(error))
    if errors:
        raise LessonError("\n".join(errors))
    return order_lessons(lessons, config)


def order_lessons(lessons: list[Lesson], config: SiteConfig) -> list[Lesson]:
    """Order lessons as a learning path: by category, then level, then title."""
    category_rank = {category: index for index, category in enumerate(config.categories)}
    return sorted(
        lessons,
        key=lambda lesson: (category_rank[lesson.category], LEVELS.index(lesson.level), lesson.title.casefold()),
    )


def amalgamate(lesson: Lesson) -> str:
    """Combine a multi-file example into one translation unit by inlining local headers.

    Single-file examples are returned unchanged. Each local header is inlined once,
    at its first ``#include``; other translation units precede ``main.cpp``.
    """
    files = {source.name: source.text for source in lesson.sources}
    inlined: set[str] = set()

    def expand(name: str, stack: tuple[str, ...]) -> list[str]:
        lines = []
        for line in files[name].splitlines():
            match = _LOCAL_INCLUDE.match(line)
            header = match.group(1) if match else None
            if header in files:
                if header in stack:
                    raise LessonError(f"{lesson.slug}: circular include of {header}")
                if header not in inlined:
                    inlined.add(header)
                    lines.append(f"// ===== begin {header} =====")
                    lines.extend(expand(header, (*stack, header)))
                    lines.append(f"// ===== end {header} =====")
                else:
                    lines.append(f'// #include "{header}" -- already inlined above')
                continue
            lines.append(line)
        return lines

    units = sorted(lesson.translation_units, key=lambda source: source.name == "main.cpp")
    if len(units) == 1 and not any(_LOCAL_INCLUDE.match(line) for line in units[0].text.splitlines()):
        return units[0].text
    combined: list[str] = []
    for unit in units:
        if len(units) > 1:
            combined.append(f"// ===== {unit.name} =====")
        combined.extend(expand(unit.name, (unit.name,)))
    return "\n".join(combined) + "\n"


def compiler_explorer_url(lesson: Lesson, config: CompilerExplorerConfig) -> str:
    """Return a godbolt.org link that opens the example with an executor pane.

    The client state is zlib-compressed JSON, which Compiler Explorer detects
    automatically, encoded with the URL-safe base64 alphabet.
    """
    libraries = []
    for flag in lesson.ldlibs:
        if flag in IMPLICIT_LIBRARIES:
            continue
        library = config.libraries.get(flag.removeprefix("-l")) if flag.startswith("-l") else None
        if library is None:
            raise LessonError(
                f"{lesson.slug}: no Compiler Explorer library for '{flag}'; "
                "add it to [compiler_explorer.libraries] in website/site.toml"
            )
        libraries.append({"name": library.id, "ver": library.version})
    executor = {
        "arguments": shlex.join(lesson.args),
        "argumentsVisible": bool(lesson.args),
        "stdin": "",
        "compilerOutputVisible": True,
        "compiler": {
            "id": config.compiler,
            "options": " ".join([config.options, *lesson.cxxflags]),
            "libs": libraries,
        },
    }
    state = {"sessions": [{"id": 1, "language": "c++", "source": amalgamate(lesson), "executors": [executor]}]}
    payload = json.dumps(state, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return COMPILER_EXPLORER_URL + base64.urlsafe_b64encode(zlib.compress(payload, 9)).decode("ascii")


def capture_output(lesson: Lesson, timeout: float) -> str:
    """Run the example's built binary with its sample arguments and return the combined output."""
    binary = lesson.directory / lesson.slug
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise LessonError(f"{lesson.slug}: binary {binary} not found; build the examples first (make build)")
    try:
        result = subprocess.run(
            [str(binary), *lesson.args],
            cwd=lesson.directory,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise LessonError(f"{lesson.slug}: sample run timed out after {timeout:g}s") from error
    output = result.stdout.decode("utf-8", errors="replace")
    if result.returncode != 0:
        raise LessonError(f"{lesson.slug}: sample run exited with status {result.returncode}:\n{output}")
    return output
