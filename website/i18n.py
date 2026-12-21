"""User-interface translations for the website.

Every ``website/lang/<code>.json`` file describes one language::

    {"meta": {"name": "Deutsch", "dir": "ltr"}, "messages": {"section.learn": "Was du lernst", ...}}

Python renders each language at build time, falling back to English (``en.json``) for missing messages.
A message is either a string or an object keyed by plural category. ``{name}`` placeholders take a parameter
value or, for a slot, an element of the page such as a link.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_LANGUAGE = "en"
PLURAL_CATEGORIES = ("zero", "one", "two", "few", "many", "other")
DIRECTIONS = ("ltr", "rtl")

_CODE = re.compile(r"^[a-z]{2,3}(?:-[A-Z]{2})?$")
_KEY = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+$")
_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
_DIGITS = {
    "bn": str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"),
    "fa": str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬"),
}

Message = str | dict[str, str]


class TranslationError(ValueError):
    """Raised when a language file is missing or invalid."""


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    direction: str
    messages: dict[str, Message]


def placeholders(message: Message) -> set[str]:
    """Return the placeholder names used by any form of ``message``."""
    forms = message.values() if isinstance(message, dict) else (message,)
    return {name for form in forms for name in _PLACEHOLDER.findall(form)}


def _check_message(where: str, key: str, message: object) -> Message:
    if not _KEY.match(key):
        raise TranslationError(f"{where}: invalid message key '{key}'")
    if isinstance(message, str):
        if not message.strip():
            raise TranslationError(f"{where}: message '{key}' is empty")
        return message
    if isinstance(message, dict) and message:
        unknown = set(message) - set(PLURAL_CATEGORIES)
        if unknown or "other" not in message:
            raise TranslationError(
                f"{where}: plural message '{key}' needs an 'other' form and only these categories: "
                + ", ".join(PLURAL_CATEGORIES)
            )
        if not all(isinstance(form, str) and form.strip() for form in message.values()):
            raise TranslationError(f"{where}: plural message '{key}' has an empty form")
        return dict(message)
    raise TranslationError(f"{where}: message '{key}' must be a string or an object of plural forms")


def _load_language(path: Path) -> Language:
    code = path.stem
    where = str(path)
    if not _CODE.match(code):
        raise TranslationError(f"{where}: file name must be a language code such as 'de' or 'zh-CN'")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise TranslationError(f"{where}: invalid JSON: {error}") from error
    if not isinstance(data, dict) or set(data) != {"meta", "messages"}:
        raise TranslationError(f"{where}: expected an object with exactly the keys 'meta' and 'messages'")
    meta, messages = data["meta"], data["messages"]
    if not isinstance(meta, dict) or set(meta) != {"name", "dir"}:
        raise TranslationError(f"{where}: 'meta' must have exactly the keys 'name' and 'dir'")
    if not isinstance(meta["name"], str) or not meta["name"].strip():
        raise TranslationError(f"{where}: 'meta.name' must be the language's own name")
    if meta["dir"] not in DIRECTIONS:
        raise TranslationError(f"{where}: 'meta.dir' must be 'ltr' or 'rtl'")
    if not isinstance(messages, dict):
        raise TranslationError(f"{where}: 'messages' must be an object")
    checked = {key: _check_message(where, key, message) for key, message in messages.items()}
    return Language(code, meta["name"].strip(), meta["dir"], checked)


def _check_translation(language: Language, english: Language, where: str) -> None:
    for key, message in language.messages.items():
        if key not in english.messages:
            raise TranslationError(f"{where}: unknown message key '{key}' (not in en.json)")
        source = english.messages[key]
        if isinstance(source, dict) != isinstance(message, dict):
            kind = "plural forms" if isinstance(source, dict) else "a single string"
            raise TranslationError(f"{where}: message '{key}' must be {kind}, like the English one")
        expected = placeholders(source)
        required = expected - {"count"}
        forms = message.values() if isinstance(message, dict) else (message,)
        for form in forms:
            used = placeholders(form)
            if not used <= expected or not required <= used:
                raise TranslationError(
                    f"{where}: message '{key}' must use the placeholders {sorted(expected)}; got {sorted(used)}"
                )


def _plural_category(code: str, count: int) -> str:
    """CLDR cardinal rules for integer file and line counts in the site's languages."""
    if code in {"ru", "uk", "pl"}:
        if count == 1 or (code != "pl" and count % 10 == 1 and count % 100 != 11):
            return "one"
        return "few" if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14 else "many"
    if code == "ar":
        if count in (0, 1, 2):
            return ("zero", "one", "two")[count]
        if 3 <= count % 100 <= 10:
            return "few"
        return "many" if count % 100 >= 11 else "other"
    if code == "cs" and 2 <= count <= 4:
        return "few"
    if code == "he" and count == 2:
        return "two"
    if count == 0 and code in {"bn", "fa", "fr", "hi", "pt-BR"}:
        return "one"
    if count and count % 1_000_000 == 0 and code in {"es", "fr", "it", "pt-BR"}:
        return "many"
    return "one" if count == 1 else "other"


class Catalog:
    """All languages, with helpers that render the active language into HTML."""

    def __init__(self, languages: Mapping[str, Language], code: str = DEFAULT_LANGUAGE) -> None:
        if DEFAULT_LANGUAGE not in languages:
            raise TranslationError(f"the default language file {DEFAULT_LANGUAGE}.json is missing")
        self.languages = dict(languages)
        self.english = self.languages[DEFAULT_LANGUAGE]
        self.language = self.languages[code]
        self.messages = self.english.messages | self.language.messages

    def ordered(self) -> list[Language]:
        """English first, then the other languages by code."""
        others = sorted(code for code in self.languages if code != DEFAULT_LANGUAGE)
        return [self.english, *(self.languages[code] for code in others)]

    def require(self, keys: Iterable[str]) -> None:
        missing = sorted(key for key in keys if key not in self.english.messages)
        if missing:
            raise TranslationError(f"en.json is missing the message(s): {', '.join(missing)}")

    def missing(self, code: str) -> list[str]:
        """Return the English keys that a language does not translate yet."""
        return sorted(set(self.english.messages) - set(self.languages[code].messages))

    def _form(self, key: str, params: Mapping[str, object]) -> str:
        try:
            message = self.messages[key]
        except KeyError as error:
            raise TranslationError(f"en.json has no message '{key}'") from error
        if isinstance(message, dict):
            count = params.get("count")
            if not isinstance(count, int):
                raise TranslationError(f"message '{key}' has plural forms and needs a 'count' parameter")
            code = self.language.code if key in self.language.messages else DEFAULT_LANGUAGE
            return message.get(_plural_category(code, count), message["other"])
        return message

    def _value(self, value: object) -> str:
        if isinstance(value, int) and not isinstance(value, bool):
            return format(value, ",").translate(_DIGITS.get(self.language.code, {}))
        return str(value)

    def text(self, key: str, **params: object) -> str:
        """Return a plain text message with its parameters filled in."""
        form = self._form(key, params)
        return _PLACEHOLDER.sub(lambda match: self._value(params.get(match.group(1), match.group(0))), form)

    def markup(self, key: str, slots: Mapping[str, str] | None = None, **params: object) -> str:
        """Return a message as escaped HTML, inserting each slot's element markup."""
        slots = slots or {}
        for name, element in slots.items():
            if f'data-i18n-slot="{name}"' not in element:
                raise TranslationError(f"slot '{name}' of message '{key}' must carry data-i18n-slot=\"{name}\"")
        parts = []
        position = 0
        form = self._form(key, params)
        for match in _PLACEHOLDER.finditer(form):
            parts.append(html.escape(form[position : match.start()], quote=False))
            name = match.group(1)
            if name in slots:
                parts.append(slots[name])
            elif name in params:
                parts.append(html.escape(self._value(params[name]), quote=False))
            else:
                raise TranslationError(f"message '{key}' needs a value for '{{{name}}}'")
            position = match.end()
        parts.append(html.escape(form[position:], quote=False))
        return "".join(parts)

    def attrs(self, key: str, **params: object) -> str:
        """Return the attributes that let site.js translate an element's content."""
        self._form(key, params)
        result = f' data-i18n="{key}"'
        if params:
            encoded = json.dumps(params, separators=(",", ":"), ensure_ascii=False)
            result += f' data-i18n-params="{html.escape(encoded, quote=True)}"'
        return result

    def attribute(self, attributes: Mapping[str, str]) -> str:
        """Return translatable attributes, for example ``{"aria-label": "lesson.details"}``."""
        values = "".join(f' {name}="{html.escape(self.text(key), quote=True)}"' for name, key in attributes.items())
        keys = ";".join(f"{name}={key}" for name, key in attributes.items())
        return f'{values} data-i18n-attr="{keys}"'


def load_catalog(directory: Path) -> Catalog:
    """Load and validate every language file in ``directory``."""
    paths = sorted(directory.glob("*.json"))
    if not paths:
        raise TranslationError(f"{directory}: no language files found")
    languages = {path.stem: _load_language(path) for path in paths}
    catalog = Catalog(languages)
    for path in paths:
        if path.stem != DEFAULT_LANGUAGE:
            _check_translation(languages[path.stem], catalog.english, str(path))
    return catalog
