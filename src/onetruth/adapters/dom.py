"""A tiny DOM used to prove the locator chain without a browser.

It is deliberately limited: enough for static pages and tests, not a browser
engine. When a real browser is available the Playwright adapter does the work;
this module keeps the DSL verifiable offline.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

ROLE_BY_TAG = {
    "button": "button",
    "a": "link",
    "select": "combobox",
    "textarea": "textbox",
    "h1": "heading",
    "h2": "heading",
    "h3": "heading",
    "h4": "heading",
    "h5": "heading",
    "h6": "heading",
    "li": "listitem",
    "img": "img",
    "nav": "navigation",
    "main": "main",
}

VOID_TAGS = {"br", "img", "input", "hr", "meta", "link", "source", "area", "base", "col"}


@dataclass
class Node:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list["Node"] = field(default_factory=list)
    parent: "Node | None" = None
    own_text: str = ""

    @property
    def text(self) -> str:
        parts = [self.own_text]
        for child in self.children:
            parts.append(child.text)
        return re.sub(r"\s+", " ", " ".join(parts)).strip()

    @property
    def role(self) -> str | None:
        explicit = self.attrs.get("role")
        if explicit:
            return explicit
        if self.tag == "input":
            kind = (self.attrs.get("type") or "text").lower()
            return {"text": "textbox", "submit": "button", "checkbox": "checkbox",
                    "radio": "radio", "search": "searchbox"}.get(kind, "textbox")
        return ROLE_BY_TAG.get(self.tag)

    @property
    def accessible_name(self) -> str:
        for key in ("aria-label", "data-testid", "placeholder", "alt", "title"):
            if self.attrs.get(key):
                return self.attrs[key].strip()
        if self.tag == "input" and self.attrs.get("value"):
            return self.attrs["value"].strip()
        return self.text

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: (v or "") for k, v in attrs}, parent=self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for idx in range(len(self.stack) - 1, 0, -1):
            if self.stack[idx].tag == tag:
                del self.stack[idx:]
                return

    def handle_data(self, data):
        text = data.strip()
        if text:
            self.stack[-1].own_text += (" " if self.stack[-1].own_text else "") + text


class Dom:
    """Query facade over the parsed tree, one method per locator level."""

    def __init__(self, html: str):
        builder = _Builder()
        builder.feed(html)
        builder.close()
        self.root = builder.root
        self.nodes = list(self.root.walk())

    @classmethod
    def from_file(cls, path) -> "Dom":
        from pathlib import Path

        return cls(Path(path).read_text(encoding="utf-8", errors="replace"))

    # ------------------------------------------------------------------ levels
    def find(self, level: str, locator) -> Node | None:
        if level == "testid":
            return self.by_testid(locator.testid)
        if level == "role":
            return self.by_role(locator.role, locator.name)
        if level == "text":
            return self.by_text(locator.text)
        if level == "css":
            return self.by_css(locator.css)
        if level == "visual":
            return self.by_visual(locator.visual)
        if level == "coordinate":
            return self.by_coordinate(locator.x, locator.y)
        return None

    def by_testid(self, value: str | None) -> Node | None:
        if not value:
            return None
        for node in self.nodes:
            if node.attrs.get("data-testid") == value:
                return node
        return None

    def by_role(self, role: str | None, name: str | None) -> Node | None:
        if not role:
            return None
        for node in self.nodes:
            if node.role != role:
                continue
            if name and name.lower() not in node.accessible_name.lower():
                continue
            return node
        return None

    def by_text(self, text: str | None) -> Node | None:
        if not text:
            return None
        needle = text.lower()
        # Prefer the innermost element whose text matches, to avoid ancestors that
        # merely aggregate children (a classic XPath pitfall).
        matches = [n for n in self.nodes if needle in n.text.lower()]
        if not matches:
            return None
        matches.sort(key=lambda n: len(n.text))
        return matches[0]

    def by_css(self, selector: str | None) -> Node | None:
        if not selector:
            return None
        parsed = self._parse_css(selector)
        if parsed is None:
            return None
        tag, ident, classes, attrs = parsed
        for node in self.nodes:
            if tag and node.tag != tag:
                continue
            if ident and node.attrs.get("id") != ident:
                continue
            if classes:
                node_classes = set((node.attrs.get("class") or "").split())
                if not set(classes).issubset(node_classes):
                    continue
            if attrs and any(node.attrs.get(key) != value for key, value in attrs.items()):
                continue
            return node
        return None

    def _parse_css(self, selector: str):
        selector = selector.strip()
        if not selector or selector.startswith("//") or selector.startswith("(//"):
            return None  # XPath is out of scope for the offline DOM
        tag = None
        ident = None
        classes: list[str] = []
        attrs: dict[str, str] = {}

        m = re.match(r"^([a-zA-Z][\w-]*)", selector)
        if m:
            tag = m.group(1).lower()
            selector = selector[len(m.group(1)):]
        for ident_match in re.findall(r"#([\w-]+)", selector):
            ident = ident_match
        classes = re.findall(r"\.([\w-]+)", selector)
        for key, value in re.findall(r"\[([\w-]+)=['\"]?([^'\"\]]+)['\"]?\]", selector):
            attrs[key] = value
        if not (tag or ident or classes or attrs):
            return None
        return tag, ident, classes, attrs

    def by_visual(self, hint: str | None) -> Node | None:
        if not hint:
            return None
        # Offline stand-in: treat the hint as a substring of alt / aria-label.
        needle = hint.lower()
        for node in self.nodes:
            for key in ("alt", "aria-label", "title"):
                if needle in (node.attrs.get(key) or "").lower():
                    return node
        return None

    def by_coordinate(self, x, y) -> Node | None:
        # A real browser would hit-test; offline we cannot, so refuse to guess.
        return None
