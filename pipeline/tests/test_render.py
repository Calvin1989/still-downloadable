import json
import re
from datetime import date, timedelta

from conftest import make_check

from sdl.build import build_site
from sdl.config import load_config
from sdl.models import Alternative, Dataset, FileEntry
from sdl.render import WEB_DIR, render_site
from sdl.render_parts import since_line


def sample_site(name="Alpha", alternatives=()):
    """a：开始检测时就 404；b：一直能下。"""
    datasets = [
        Dataset(
            "a",
            name,
            ("tfds",),
            "https://alpha.example/",
            (FileEntry("https://x/a.tgz"),),
            tuple(alternatives),
        ),
        Dataset("b", "Beta", ("torchvision",), "", (FileEntry("https://x/b.tgz"),)),
        Dataset("s", "Secret", ("tfds",), "", (), skip="需要登录"),
    ]
    checks = []
    for i in range(3):
        day = (date(2026, 12, 6) + timedelta(days=i)).isoformat()
        checks.append(
            make_check(date=day, url="https://x/a.tgz", http_status=404, detected="unknown")
        )
        checks.append(make_check(date=day, url="https://x/b.tgz", http_status=206))
    return build_site(datasets, checks, {}, load_config(), "2026-12-08")


def read(tmp_path, p):
    return (tmp_path / p).read_text(encoding="utf-8")


def test_render_writes_pages(tmp_path):
    render_site(sample_site(), tmp_path)
    for p in (
        "index.html",
        "about.html",
        "zh/index.html",
        "zh/about.html",
        "data/status.json",
        "static/style.css",
    ):
        assert (tmp_path / p).exists(), p
    assert json.loads(read(tmp_path, "data/status.json"))["first_day"] == "2026-12-06"


def test_headline_and_groups_zh(tmp_path):
    render_site(sample_site(), tmp_path)
    html = read(tmp_path, "zh/index.html")
    assert "2 个常用数据集里，1 个完全下不了，0 个部分文件下不了。" in html
    assert html.index("group-dead") < html.index("group-up") < html.index("group-skipped")
    assert '<details class="group group-up"' in html  # 能下的默认收起
    assert '<html lang="zh-CN">' in html


def test_headline_en(tmp_path):
    render_site(sample_site(), tmp_path)
    html = read(tmp_path, "index.html")
    assert "Of 2 widely used datasets, 1 cannot be downloaded at all" in html
    assert 'href="zh/index.html"' in html


def test_since_at_start_wording(tmp_path):
    render_site(sample_site(), tmp_path)
    html = read(tmp_path, "zh/index.html")
    assert "开始检测时（2026-12-06）就已下不了" in html
    assert "从 2026-12-06 起" not in html


def test_escapes_names(tmp_path):
    render_site(sample_site(name='A <b>&"x"'), tmp_path)
    html = read(tmp_path, "index.html")
    assert "A &lt;b&gt;&amp;&quot;x&quot;" in html and "<b>&" not in html


def test_problem_dataset_without_alternatives(tmp_path):
    render_site(sample_site(), tmp_path)
    html = read(tmp_path, "zh/index.html")
    assert "还没有找到可靠的替代来源" in html
    assert "https://github.com/Calvin1989/still-downloadable/issues/new/choose" in html


def test_alternatives_listed_with_note(tmp_path):
    alt = Alternative("Hugging Face", "https://huggingface.co/datasets/x", "官方新地址")
    render_site(sample_site(alternatives=[alt]), tmp_path)
    html = read(tmp_path, "zh/index.html")
    assert 'href="https://huggingface.co/datasets/x"' in html and "官方新地址" in html
    assert "还没有找到可靠的替代来源" not in html


def test_bilingual_note_shows_matching_half_per_language(tmp_path):
    note = "社区上传，非官方 / community upload, not official"
    alt = Alternative("HF", "https://huggingface.co/datasets/x", note)
    render_site(sample_site(alternatives=[alt]), tmp_path)
    zh, en = read(tmp_path, "zh/index.html"), read(tmp_path, "index.html")
    assert "社区上传，非官方" in zh and "community upload" not in zh
    assert "community upload, not official" in en and "社区上传" not in en


def test_note_without_separator_shown_as_is(tmp_path):
    alt = Alternative("HF", "https://huggingface.co/datasets/x", "官方新地址")
    render_site(sample_site(alternatives=[alt]), tmp_path)
    assert "官方新地址" in read(tmp_path, "index.html")


def test_last_result_and_skip_reason(tmp_path):
    render_site(sample_site(), tmp_path)
    html = read(tmp_path, "zh/index.html")
    assert "HTTP 404" in html and "需要登录" in html


def test_empty_site(tmp_path):
    render_site(build_site([], [], {}, load_config(), "2026-12-09"), tmp_path)
    assert "还没有检测数据" in read(tmp_path, "zh/index.html")
    assert "No checks have run yet" in read(tmp_path, "index.html")


def test_i18n_keys_match():
    t = json.loads((WEB_DIR / "i18n.json").read_text(encoding="utf-8"))
    assert set(t["en"]) == set(t["zh"])


def test_bars_merge_same_color_days(tmp_path):
    render_site(sample_site(), tmp_path)
    html = read(tmp_path, "zh/index.html")
    runs = re.findall(r'class="bar (up|partial|down|warn|none)" style="--k:(\d+)"', html)
    assert sum(int(k) for _, k in runs) == 2 * 90  # 两行，每行合起来 90 天
    assert len(runs) == 4  # 每行：开始检测前没有数据的一段 + 一段
    assert 'title="2026-12-06 至 2026-12-08：下不了"' in html
    assert 'title="2026-09-10 至 2026-12-05：没有数据"' in html


def test_page_size_stays_small(tmp_path):
    render_site(sample_site(), tmp_path)
    assert len(read(tmp_path, "index.html")) < 30_000


def test_events_start(tmp_path):
    render_site(sample_site(), tmp_path)
    assert "开始检测。1 个数据集在开始检测时就已全部或部分下不了。" in read(
        tmp_path, "zh/index.html"
    )


def test_static_assets_exist(tmp_path):
    render_site(sample_site(), tmp_path)
    for page in ("index.html", "zh/index.html", "about.html"):
        html = read(tmp_path, page)
        for ref in re.findall(r'(?:href|src)="((?:\.\./)?static/[^"]+)"', html):
            assert (tmp_path / page).parent.joinpath(ref).resolve().exists(), (page, ref)
    css = read(tmp_path, "static/style.css")
    for font in re.findall(r'url\("(fonts/[^"]+)"\)', css):
        assert (tmp_path / "static" / font).exists(), font
    assert re.findall(r'url\("(fonts/[^"]+)"\)', css)  # 样式里确实引用了字体


def test_uptime_label_says_all_files(tmp_path):
    # 部分文件下不了的数据集不能被说成"可下载 0%"
    render_site(sample_site(), tmp_path)
    zh, en = read(tmp_path, "zh/index.html"), read(tmp_path, "index.html")
    assert "全部文件能下的天数 0%" in zh and "可下载 0%" not in zh
    assert "All files downloadable on 0% of days" in en


def test_failing_line_does_not_promise_three_days():
    # 观察中的多半是超时，按规则 14 天才标"长期无法下载"，不能说"3 天后算下不了"
    t = json.loads((WEB_DIR / "i18n.json").read_text(encoding="utf-8"))
    assert "3" not in t["zh"]["since_failing"] and "3" not in t["en"]["since_failing"]


def test_partial_at_start_says_some_files():
    texts = json.loads((WEB_DIR / "i18n.json").read_text(encoding="utf-8"))
    d = {"since": "2026-12-06", "since_at_start": True, "state": "partial", "last_up": None}
    assert "就已有文件下不了" in since_line(d, texts["zh"])
    assert since_line(d, texts["en"]).startswith('<span class="since">Some files')
    d["state"] = "dead"
    assert "就已下不了" in since_line(d, texts["zh"])
