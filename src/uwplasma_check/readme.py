"""Compare the figures, movies, headings and links of a README between two revisions."""

import posixpath
import re
from collections import Counter
from pathlib import PurePosixPath

MEDIA = r"\.(?:png|webp|gif|jpe?g|svg|mp4|webm|mov)(?:[?#][^\s)\"'>]*)?"
_MEDIA = re.compile(
    r"!\[[^\]]*\]\(\s*<?([^\s)>]+)"
    r"|<(?:img|video|source)\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)"
    r"|\]\(\s*<?([^\s)>]+" + MEDIA + r")"
    r"|^\s*\.\.\s+(?:image|figure)::\s*(\S+)",
    re.I,
)
_LINK = re.compile(r"\]\(\s*<?([^\s)>]+)|\bhref\s*=\s*[\"']([^\"']+)")
_BADGE = re.compile(r"badge|shields\.io|badgen\.net", re.I)
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
_FENCE = re.compile(r"^\s*(```+|~~~+)")


def is_readme(name):
    path = PurePosixPath(name)
    return path.stem.lower() == "readme" and path.parent.as_posix() in {".", "docs"}


def parse(name, text):
    """Return (images and movies, level 2 and 3 headings, local links) with lines and sections."""
    folder = posixpath.dirname(name)
    media, headings, links = [], [], []
    section = ""
    fence = ""
    for number, line in enumerate(text.splitlines(), 1):
        marker = _FENCE.match(line)
        if marker and (not fence or marker[1].startswith(fence)):
            fence = "" if fence else marker[1]
            continue
        if fence:
            continue
        heading = _HEADING.match(line)
        if heading:
            section = heading[2] if len(heading[1]) in (2, 3) else "" if len(heading[1]) == 1 else section
            if len(heading[1]) in (2, 3):
                headings.append((heading[2], number))
        shown = set()
        for match in _MEDIA.finditer(line):
            target = next(group for group in match.groups() if group)
            if not _BADGE.search(target):
                shown.add(target)
                media.append((_local(folder, target) or target, number, section))
        for match in _LINK.finditer(line):
            target = _local(folder, match[1] or match[2])
            if target and match[1] not in shown:
                links.append((target, number))
    return media, headings, links


def _local(folder, target):
    if re.match(r"[a-z][a-z0-9+.-]*:|#|/", target, re.I):
        return None
    target = re.split(r"[?#]", target, 1)[0]
    return posixpath.normpath(posixpath.join(folder, target)) if target else None


def review_section(body):
    """Return the text under the 'What to review' heading of a PR body."""
    match = re.search(r"^##\s+What to review\s*$(.*?)(?=^##\s|\Z)", body or "", re.M | re.S)
    return match[1] if match else ""


def compare(name, before, after, base_files, head_files, renames, review):
    """Yield (line, message) for each item the base README shows that the head README loses."""
    old_media, old_headings, old_links = parse(name, before)
    new_media, new_headings, new_links = parse(name, after)
    old_targets = {target for target, _, _ in old_media}
    new_targets = {target for target, _, _ in new_media}
    # A new figure or movie in the same section replaces one that was taken out.
    added = Counter(section for target, _, section in new_media if target not in old_targets)
    lost = []
    for target, number, section in old_media:
        if target in new_targets:
            continue
        if added[section]:
            added[section] -= 1
            continue
        lost.append(("image or movie", target, number))
    titles = {title.lower() for title, _ in new_headings}
    lost += [("section", title, number) for title, number in old_headings if title.lower() not in titles]
    shown = {target for target, _ in new_links}
    for target, number in old_links:
        if target in base_files and target not in head_files and target not in old_targets:
            if renames.get(target) not in shown:
                lost.append(("linked file", target, number))
    review = review.lower()
    for kind, item, number in lost:
        if item.lower() not in review and posixpath.basename(item).lower() not in review:
            yield number, (f"The {kind} {item!r} is gone; restore or replace it, "
                           "or name it under 'What to review' in the PR body")
