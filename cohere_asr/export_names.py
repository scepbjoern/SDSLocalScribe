"""Build one flat, collision-free export name per open result."""

import os
import re
import unicodedata
from typing import Dict, Iterable, List, Optional, Tuple

from .transcript import ResultKey, Transcript

FIELDS = ("source", "profile", "track", "version", "date", "language")
_TOKEN = re.compile(r"\{(" + "|".join(FIELDS) + r")\}")
_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f-\x9f\ud800-\udfff\u2028-\u202e\u2066-\u2069]')
_DEVICE = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]", re.I)


class InvalidExportName(ValueError):
    """The reason is suitable for translation without exposing file or profile data."""


def _check_name(name: str) -> None:
    if not any(unicodedata.category(c)[0] in "LNPS" for c in name):
        raise InvalidExportName("empty")
    if _INVALID.search(name) or name.endswith((".", " ")):
        raise InvalidExportName("invalid")
    if _DEVICE.fullmatch(name.split(".", 1)[0].rstrip()):
        raise InvalidExportName("reserved")


def _source_name(path: str) -> str:
    return os.path.splitext(os.path.basename(path))[0] or "untitled"


def _render(result: Transcript, template: Optional[str]) -> str:
    source = _source_name(result.source_path)
    if template is None:
        if result.audio_track != 1:
            source += f"_track-{result.audio_track}"
        if result.version != 1:
            source += f"_v{result.version}"
        # A source stem can itself end in a space or dot before its extension.
        if os.name == "nt":
            _check_name(source + ".srt")
        return source

    # Only replace complete, known tokens once. Braces in metadata stay literal.
    literal = _TOKEN.sub("", template)
    if "{" in literal or "}" in literal:
        raise InvalidExportName("placeholder")
    values = {
        "source": source,
        "profile": result.profile_name.strip() or "manual",
        "track": str(result.audio_track),
        "version": str(result.version),
        "date": result.start_date or "unknown",
        "language": result.language or "und",
    }

    def substitute(match):
        value = values[match[1]]
        if len(value) > 251:
            raise InvalidExportName("length")
        return _INVALID.sub("_", value)

    name = _TOKEN.sub(substitute, template)
    _check_name(name)
    return name


def unique_base_paths(source_paths: List[str], output_dir: Optional[str]) -> List[str]:
    """Keep source order, including names which already end in a collision suffix."""
    return _allocate(((path, _source_name(path)) for path in source_paths), output_dir)


def _allocate(candidates: Iterable[Tuple[str, str]], output_dir: Optional[str]) -> List[str]:
    taken = set()
    bases = []
    directories = {}
    for path, stem in candidates:
        folder = output_dir or os.path.dirname(os.path.abspath(path))
        if folder not in directories:
            directories[folder] = os.path.normcase(os.path.realpath(folder))
        directory = directories[folder]
        name, number = stem, 2
        while (directory, os.path.normcase(name)) in taken:
            name, number = f"{stem} ({number})", number + 1
        # All supported format extensions occupy four UTF-16 units including the dot.
        if len(name.encode("utf-16-le", errors="surrogatepass")) > 2 * (255 - 4):
            raise InvalidExportName("length")
        taken.add((directory, os.path.normcase(name)))
        bases.append(os.path.join(folder, name))
    return bases


def export_base_paths(results: List[Transcript], output_dir: Optional[str],
                      template: Optional[str]) -> Dict[ResultKey, str]:
    """Assign paths without extensions over the complete, ordered result list."""
    candidates = ((item.source_path, _render(item, template)) for item in results)
    return dict(zip((result.key for result in results), _allocate(candidates, output_dir)))
