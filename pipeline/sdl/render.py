"""把 build 生成的数据渲染成静态网站。

模板、样式、文案都在 web/ 目录里，这里只负责组装页面。输出：
    public/index.html、public/about.html          英文
    public/zh/index.html、public/zh/about.html    中文
    public/data/status.json                       页面用到的全部数据
    public/static/                                样式、脚本、字体
"""

from __future__ import annotations

import json
import re
import shutil
from html import escape
from pathlib import Path
from typing import Any

from sdl.render_parts import events, groups, legend

WEB_DIR = Path(__file__).resolve().parents[2] / "web"
LANGS = ("en", "zh")  # 第一个放在根目录


def _fill(template: str, **values: str) -> str:
    """替换 {{name}}。值必须已经转义过。"""
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], template)


def index_content(site: dict[str, Any], t: dict[str, str]) -> str:
    c = site["counts"]
    if not site["generated"]:
        return f'<section class="summary"><h1>{escape(t["no_data_yet"])}</h1></section>'
    problems = c["dead"] + c["partial"]
    key = "headline" if problems else "headline_all_ok"
    headline = t[key].format(checked=c["checked"], dead=c["dead"], partial=c["partial"])
    libs = "".join(
        f'<button type="button" data-lib="{lib}" aria-pressed="false">'
        f"{escape(t['lib_' + lib])}</button>"
        for lib in ("torchvision", "tfds")
    )
    search = escape(t["search"])
    tools = (
        f'<div class="tools"><input class="search" type="search" placeholder="{search}" '
        f'aria-label="{search}"><div class="filter" role="group" '
        f'aria-label="{escape(t["filter_label"])}"><button type="button" data-lib="" '
        f'aria-pressed="true">{escape(t["filter_all"])}</button>{libs}</div></div>'
    )
    return (
        f'<section class="summary"><h1>{escape(headline)}</h1>'
        f'<p class="lede">{escape(t["lede"].format(generated=site["generated"]))}</p></section>'
        f"{tools}{legend(t)}{groups(site, t)}"
        f'<p class="nothing" hidden>{escape(t["nothing_found"])}</p>{events(site, t)}'
    )


def _page(base: str, t: dict[str, str], lang: str, other: str, page: str, content: str) -> str:
    in_root = lang == LANGS[0]
    root = "" if in_root else "../"
    other_url = f"zh/{page}" if in_root else f"../{page}"
    scripts = f'<script src="{root}static/app.js" defer></script>' if page == "index.html" else ""
    return _fill(
        base,
        lang=t["html_lang"],
        title=escape(t["title"]),
        description=escape(t["description"]),
        root=root,
        other_lang=other,
        other_lang_url=other_url,
        other_lang_name=escape(t["other_lang_name"]),
        nav_rules=escape(t["nav_rules"]),
        nav_github=escape(t["nav_github"]),
        current_about=' aria-current="page"' if page == "about.html" else "",
        content=content,
        footer_code=escape(t["footer_code"]),
        data_json=escape(t["data_json"]),
        footer_correction=escape(t["footer_correction"]),
        footer_correction_link=escape(t["footer_correction_link"]),
        scripts=scripts,
    )


def render_site(site: dict[str, Any], out: Path, web_dir: Path = WEB_DIR) -> None:
    texts = json.loads((web_dir / "i18n.json").read_text(encoding="utf-8"))
    base = (web_dir / "templates" / "base.html").read_text(encoding="utf-8")
    for lang in LANGS:
        t = texts[lang]
        other = next(x for x in LANGS if x != lang)
        folder = out if lang == LANGS[0] else out / lang
        folder.mkdir(parents=True, exist_ok=True)
        about = (web_dir / "templates" / f"about.{lang}.html").read_text(encoding="utf-8")
        pages = {"index.html": index_content(site, t), "about.html": about}
        for page, content in pages.items():
            html = _page(base, t, lang, other, page, content)
            (folder / page).write_text(html, encoding="utf-8", newline="\n")
    if (out / "static").exists():
        shutil.rmtree(out / "static")
    shutil.copytree(web_dir / "static", out / "static")
    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / "data" / "status.json").write_text(
        json.dumps(site, ensure_ascii=False), encoding="utf-8", newline="\n"
    )
