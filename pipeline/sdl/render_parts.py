"""首页的各个片段：分组、数据集行、竖条、事件。都是返回 HTML 字符串的纯函数。

t 是 web/i18n.json 里一种语言的文案。所有来自数据的字符串都经过 escape。
"""

from __future__ import annotations

from html import escape
from typing import Any

from sdl.build import GROUP_ORDER

ISSUE_URL = "https://github.com/Calvin1989/still-downloadable/issues/new/choose"
_BAD = ("dead", "partial", "long_unavailable")
_COLORS = ("up", "partial", "down", "warn", "none")
_ERRORS = ("dns", "timeout", "reset", "ssl")


def legend(t: dict[str, str]) -> str:
    items = "".join(
        f'<li><span class="swatch {c}"></span>{escape(t["legend_" + c])}</li>' for c in _COLORS
    )
    return f'<ul class="legend">{items}</ul>'


def groups(site: dict[str, Any], t: dict[str, str]) -> str:
    out = []
    for state in GROUP_ORDER:
        rows = [d for d in site["datasets"] if d["state"] == state]
        if not rows:
            continue
        head = f'{escape(t["group_" + state])} <span class="n">{len(rows)}</span>'
        body = "".join(row(d, t) for d in rows)
        if state == "up":  # 正常的默认收起
            out.append(
                f'<details class="group group-up" data-group="up"><summary><h2>{head}</h2>'
                f"</summary>{body}</details>"
            )
        else:
            out.append(
                f'<section class="group group-{state}" data-group="{state}"><h2>{head}</h2>'
                f"{body}</section>"
            )
    return "".join(out)


def row(d: dict[str, Any], t: dict[str, str]) -> str:
    libs = " ".join(d["libraries"])
    tags = "".join(f'<span class="lib">{escape(t["lib_" + x])}</span>' for x in d["libraries"])
    attrs = (
        f'class="row" id="ds-{escape(d["id"])}" data-libs="{escape(libs)}" '
        f'data-name="{escape((d["name"] + " " + d["id"]).lower())}"'
    )
    head = (
        f'<span class="name">{escape(d["name"])}</span><span class="libs">{tags}</span>'
        f'<span class="state state-{d["state"]}">{escape(t["state_" + d["state"]])}</span>'
    )
    if d["state"] == "skipped":
        reason = escape(t["skip_reason"].format(reason=d["skip"]))
        return (
            f'<article {attrs}><div class="row-head">{head}</div>'
            f'<p class="note">{reason}</p></article>'
        )
    return (
        f'<article {attrs}><details><summary><span class="row-head">{head}</span>'
        f"{bars(d, t)}{since_line(d, t)}</summary>{detail(d, t)}</details></article>"
    )


def runs(day_colors: list[list[str]]) -> list[tuple[str, str, str, int]]:
    """把相邻同色的日子合并：[(颜色, 第一天, 最后一天, 天数)]。"""
    out: list[tuple[str, str, str, int]] = []
    for day, c in day_colors:
        if out and out[-1][0] == c:
            color, first, _, k = out[-1]
            out[-1] = (color, first, day, k + 1)
        else:
            out.append((c, day, day, 1))
    return out


def bars(d: dict[str, Any], t: dict[str, str]) -> str:
    """一段同色的日子画成一个元素，宽度和里面每天的间隔由 CSS 按天数 --k 算出。"""
    n = len(d["bars"])
    cells = []
    for c, first, last, k in runs(d["bars"]):
        when = first if k == 1 else t["range"].format(start=first, end=last)
        title = escape(t["bar_" + c].format(date=when))
        cells.append(f'<span class="bar {c}" style="--k:{k}" title="{title}"></span>')
    cells = "".join(cells)
    p = t["uptime"].format(p=d["uptime"]) if d["uptime"] is not None else t["legend_none"]
    label = escape(t["bars_label"].format(n=n, p=p))
    axis = (
        f'<span class="axis"><span>{escape(t["days_ago"].format(n=n))}</span>'
        f'<span class="uptime">{escape(p)}</span><span>{escape(t["today"])}</span></span>'
    )
    return (
        f'<span class="bars" style="--n:{n}" role="img" aria-label="{label}">{cells}</span>{axis}'
    )


def since_line(d: dict[str, Any], t: dict[str, str]) -> str:
    parts = []
    if d["since"] and d["state"] in _BAD + ("failing",):
        key = "since_" + d["state"]
        if d["since_at_start"] and d["state"] in _BAD:
            key = "since_start_partial" if d["state"] == "partial" else "since_start"
        parts.append(t[key].format(date=d["since"]))
    if d["last_up"] and d["state"] != "up":
        parts.append(t["last_up"].format(date=d["last_up"]))
    if not parts:
        return ""
    return f'<span class="since">{escape(" · ".join(parts))}</span>'


def detail(d: dict[str, Any], t: dict[str, str]) -> str:
    files = "".join(
        f'<li><code title="{escape(f["url"])}">{escape(f["url"])}</code>'
        f'<span class="state state-{f["state"]}">{escape(t["state_" + f["state"]])}</span>'
        f'<span class="last">{escape(last_text(f["last"], t))}</span></li>'
        for f in d["files"]
    )
    out = [f'<div class="detail"><h3>{escape(t["files"])}</h3><ul class="files">{files}</ul>']
    if d["alternatives"]:
        alts = "".join(
            f'<li><a href="{escape(a["url"])}">{escape(a["platform"])}</a>'
            + (f' <span class="note">{escape(note_text(a["note"], t))}</span>' if a["note"] else "")
            + "</li>"
            for a in d["alternatives"]
        )
        out.append(f'<h3>{escape(t["alternatives"])}</h3><ul class="alts">{alts}</ul>')
    elif d["state"] in _BAD:
        out.append(
            f'<h3>{escape(t["alternatives"])}</h3><p class="note">{escape(t["no_alternative"])} '
            f'<a href="{ISSUE_URL}">{escape(t["no_alternative_link"])}</a></p>'
        )
    if d["homepage"]:
        out.append(
            f'<p class="note"><a href="{escape(d["homepage"])}">{escape(t["homepage"])}</a></p>'
        )
    out.append("</div>")
    return "".join(out)


def note_text(note: str, t: dict[str, str]) -> str:
    """备注写成"中文 / English"：中文页取前半，英文页取后半。没有分隔的原样显示。"""
    if " / " not in note:
        return note
    zh, en = note.split(" / ", 1)
    return zh if t["html_lang"].startswith("zh") else en


def last_text(code: dict[str, Any] | None, t: dict[str, str]) -> str:
    if code is None:
        return t["never_checked"]
    if "error" in code:
        e = code["error"]
        return t["error_" + e] if e in _ERRORS else e
    key = "last_html" if code.get("html") else "last_status"
    return t[key].format(status=code["status"])


def events(site: dict[str, Any], t: dict[str, str]) -> str:
    if not site["events"]:
        return ""
    items = []
    for e in site["events"]:
        if e["kind"] == "start":
            text = escape(t["event_start"].format(count=e["count"]))
        else:
            name = f'<a href="#ds-{escape(e["id"])}">{escape(e["name"])}</a>'
            text = escape(t["event_" + e["kind"]]).replace("{name}", name)
        items.append(
            f'<li><time datetime="{escape(e["date"])}">{escape(e["date"])}</time>{text}</li>'
        )
    return (
        f'<section class="events"><h2>{escape(t["events"])}</h2><ol>{"".join(items)}</ol></section>'
    )
