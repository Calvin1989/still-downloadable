# still-downloadable M1：检测跑通 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 从 torchvision 和 TFDS 源码抽出下载地址，人工确认约 130 个数据集，每天在 GitHub Actions 上检测两次，输出"现在有多少下不了"的报告。

**Architecture:** Python 标准库流水线，结构照 still-coming-soon：`seed` 从本地源码抽候选 → 人工维护 `data/datasets.toml` → `probe` 只取每个文件开头 4 KB 记录事实，追加到按月分的 JSONL → `classify` 纯函数判定 → `report` 输出 Markdown 汇总。网站（build/render）属于 M3，不在本计划内。

**Tech Stack:** Python 3.11+ 标准库（`urllib.request`、`tomllib`、`ast`、`concurrent.futures`、`http.server` 仅测试用），pytest，ruff，GitHub Actions。

**Spec:** `DESIGN.md`（项目根目录）。执行者必须先读第 4、5、6 节。

## Global Constraints

- 只用 Python 标准库；`requires-python = ">=3.11"`；dev 依赖只有 `pytest`、`ruff`（ruff 配置照抄 still-coming-soon：`line-length = 100`，`select = ["E", "F", "I", "B", "UP", "SIM"]`）。
- 网络请求只出现在 `sdl/probe.py`；`seed.py` 只读本地目录；`formats.py`、`classify.py`、`report.py` 是纯函数。
- 测试不联网。需要 HTTP 的测试用 `http.server` 在 `127.0.0.1` 起本地服务器。
- 数据结构只在 `sdl/models.py` 定义（frozen dataclass + 类型标注），模块之间不传裸字典。
- 阈值、名单、提示文字全部放 `pipeline/config.toml`，代码里不出现魔法数字。默认值：`range_bytes = 4096`、`timeout_seconds = 30`、`per_host = 2`、`workers = 16`、`dead_days = 3`、`long_unavailable_days = 14`、`shard_sample = 5`。
- 代码里不写任何数据集名字或地址；人工维护的只有 `data/datasets.toml`（`add` 命令只往里追加，不改已有内容）。
- 日期一律用 UTC 的 `YYYY-MM-DD`，时间 `HH:MM`。
- JSONL 每行 `json.dumps(..., ensure_ascii=False, sort_keys=True)`，换行符 `\n`。
- 请求头 `User-Agent` 写明项目名和仓库地址：`still-downloadable/0.1 (+https://github.com/Calvin1989/still-downloadable)`。
- 一个文件不超过 300 行；超过就拆。
- 中文注释和文案，措辞只陈述事实（DESIGN.md 第 9 节）。

**"连续 3 天失败"的具体算法**（已写进 DESIGN.md 4.3 节）：取最后一个"能下"的日子之后的所有日子（跳过"没有数据"），称为"尾段"。尾段里"失败"的天数 ≥ `dead_days` → 失效；否则尾段天数 ≥ `long_unavailable_days` → 长期无法下载；否则尾段非空 → 观察中（`failing`）。暂时不可用的日子既不打断也不计入失败天数。

## Review Focus

1. **服务器不支持只取一部分，直接返回整个大文件（200，不理 Range）**：必须读到 `range_bytes` 就断开，不能把几 GB 下完。测试放 Task 4。
2. **跳转到首页或登录页且返回 200 的网页**：应判为 `not_file`，不能因为状态码 200 判成 `ok`。测试放 Task 4（事实）和 Task 5（判定）。
3. **服务器不返回文件大小（分块传输）**：`total_bytes` 为空，不能判成 `changed`。测试放 Task 4 和 Task 5。
4. **带查询参数的地址（Google Drive `?id=`）、同一网站多个文件**：地址原样请求；按网站限流时按域名分组。测试放 Task 4。
5. **检测记录跨月、某天只跑了一次、某天完全没跑**：尾段计算要跨多个月份文件连续，缺的日子当"没有数据"。测试放 Task 2（跨月读取）和 Task 5（缺天）。

---

### Task 1: 项目骨架、数据结构和配置

**Files:**
- Create: `pipeline/pyproject.toml`、`pipeline/config.toml`、`pipeline/sdl/__init__.py`、`pipeline/sdl/__main__.py`、`pipeline/sdl/models.py`、`pipeline/sdl/config.py`、`pipeline/tests/conftest.py`、`.github/workflows/test.yml`、`.gitignore`
- Test: `pipeline/tests/test_config.py`

**Interfaces:**
- Produces（`sdl/models.py`）：
  - `FileEntry(url: str, size: int | None = None)`
  - `Alternative(platform: str, url: str)`
  - `Dataset(id: str, name: str, libraries: tuple[str, ...], homepage: str, files: tuple[FileEntry, ...], alternatives: tuple[Alternative, ...] = (), skip: str = "")`
  - `Candidate(id: str, name: str, libraries: tuple[str, ...], files: tuple[FileEntry, ...], source: str)` —— `source` 是在库源码里的相对路径
  - `Check(date: str, time: str, url: str, http_status: int | None, final_host: str, content_type: str, total_bytes: int | None, detected: str, head_hex: str, page_marker: str, error: str)`
  - `class Result(StrEnum)`：`OK="ok"`、`CHANGED="changed"`、`NOT_FILE="not_file"`、`GONE="gone"`、`TEMPORARY="temporary"`、`BLOCKED="blocked"`、`GDRIVE_CONFIRM="gdrive_confirm"`
  - `class Day(StrEnum)`：`UP="up"`、`UP_CHANGED="up_changed"`、`FAILED="failed"`、`UNAVAILABLE="unavailable"`、`NO_DATA="no_data"`
  - `FileState(url: str, state: str, since: str | None, last_up: str | None, days: tuple[tuple[str, Day], ...])` —— `state` ∈ `up / changed / failing / dead / long_unavailable / unknown`
  - `DatasetState(id: str, state: str, files: tuple[FileState, ...])` —— `state` ∈ `up / changed / failing / partial / dead / long_unavailable / skipped / unknown`
- Produces（`sdl/config.py`）：`Config` frozen dataclass，字段 `user_agent: str, timeout_seconds: int, range_bytes: int, per_host: int, workers: int, dead_days: int, long_unavailable_days: int, shard_sample: int, blocked_hosts: tuple[str, ...], gdrive_quota_markers: tuple[str, ...], gdrive_confirm_markers: tuple[str, ...], torchvision_version: str, tfds_version: str`；`load_config(path: Path = CONFIG_PATH) -> Config`。

- [ ] **Step 1:** `git init`；写 `pyproject.toml`（项目名 `still-downloadable`，无运行依赖，ruff/pytest 配置照 Global Constraints）、`.gitignore`（`__pycache__/`、`.pytest_cache/`、`.ruff_cache/`、`data/site/`、`public/`）。
- [ ] **Step 2: 写失败的测试**

```python
def test_load_default_config():
    cfg = load_config()
    assert cfg.range_bytes == 4096
    assert cfg.dead_days == 3
    assert cfg.long_unavailable_days == 14
    assert cfg.per_host == 2
    assert cfg.shard_sample == 5
    assert "still-downloadable" in cfg.user_agent
    assert cfg.blocked_hosts == ()
    assert cfg.gdrive_quota_markers == ()  # Task 9 抓到真实样例后再填

def test_load_config_from_other_file(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text(DEFAULT_TOML.replace("dead_days = 3", "dead_days = 5"), encoding="utf-8")
    assert load_config(p).dead_days == 5
```

（`DEFAULT_TOML` 是测试里读入的 `pipeline/config.toml` 原文。）

- [ ] **Step 3:** 运行 `cd pipeline && python -m pytest tests/test_config.py -v`，预期 FAIL（模块不存在）。
- [ ] **Step 4:** 写 `models.py`、`config.py`、`config.toml`（分节 `[probe]`、`[classify]`、`[seed]`，`torchvision_version`、`tfds_version` 先填 `""`，Task 9 填）、`__main__.py`（调用 `sdl.cli.main`，cli 在 Task 7 写，此处先放占位 `main()` 打印用法）。
- [ ] **Step 5:** 运行测试，预期 PASS；运行 `ruff check . && ruff format --check .` 无报错。
- [ ] **Step 6:** 写 `.github/workflows/test.yml`：push 和 pull_request 时，在 `pipeline/` 下 `pip install pytest ruff`、`ruff check .`、`python -m pytest -q`。
- [ ] **Step 7:** Commit `chore: project skeleton, models and config`。

### Task 2: 读写数据文件

**Files:**
- Create: `pipeline/sdl/store.py`
- Test: `pipeline/tests/test_store.py`

**Interfaces:**
- Consumes: Task 1 的 `Dataset`、`FileEntry`、`Alternative`、`Candidate`、`Check`。
- Produces:
  - `DATA_DIR: Path`（仓库根的 `data/`）
  - `write_jsonl(path: Path, records: Iterable) -> int`、`read_jsonl(path: Path) -> list[dict]`（照抄 still-coming-soon 的 `scs/store.py`）
  - `load_datasets(path: Path = DATA_DIR / "datasets.toml") -> list[Dataset]`
  - `dataset_to_toml(ds: Dataset) -> str`、`append_datasets(datasets: list[Dataset], path: Path) -> None`（只追加文本，不重写已有内容）
  - `save_candidates(cands: list[Candidate], data_dir: Path = DATA_DIR) -> None`、`load_candidates(data_dir: Path = DATA_DIR) -> list[Candidate]`（`data/candidates.jsonl`）
  - `append_checks(checks: list[Check], data_dir: Path = DATA_DIR) -> None`：按 `check.date[:7]` 追加到 `data/checks/<YYYY-MM>.jsonl`
  - `load_checks(months: list[str], data_dir: Path = DATA_DIR) -> list[Check]`：文件不存在的月份跳过
  - `recent_months(today: str, n: int) -> list[str]`：例如 `recent_months("2027-01-15", 4) == ["2026-10", "2026-11", "2026-12", "2027-01"]`
  - `load_baseline(data_dir) -> dict[str, int]`、`save_baseline(baseline: dict[str, int], data_dir) -> None`（`data/baseline.jsonl`，每行 `{"url":…, "size":…}`，按 url 排序）

`datasets.toml` 格式：

```toml
[[dataset]]
id = "cifar10"
name = "CIFAR-10"
libraries = ["torchvision", "tfds"]
homepage = "https://www.cs.toronto.edu/~kriz/cifar.html"
skip = ""

[[dataset.file]]
url = "https://www.cs.toronto.edu/~kriz/cifar-10-python.tar.gz"
size = 170498071

[[dataset.alternative]]
platform = "Hugging Face"
url = "https://huggingface.co/datasets/uoft-cs/cifar10"
```

- [ ] **Step 1: 写失败的测试**

```python
def test_dataset_toml_round_trip(tmp_path):
    ds = Dataset("cifar10", "CIFAR-10", ("torchvision", "tfds"), "https://h/",
                 (FileEntry("https://a/x.tar.gz", 170498071), FileEntry("https://a/y.zip")),
                 (Alternative("Hugging Face", "https://hf/x"),), "")
    p = tmp_path / "datasets.toml"
    p.write_text("# 人工维护\n", encoding="utf-8")
    append_datasets([ds], p)
    assert load_datasets(p) == [ds]
    assert p.read_text(encoding="utf-8").startswith("# 人工维护\n")

def test_toml_escapes_quotes_and_backslashes(tmp_path):
    ds = Dataset("x", 'A "B" \\ C', ("tfds",), "", (FileEntry("https://a/?id=1&b=2"),))
    p = tmp_path / "d.toml"; p.write_text("", encoding="utf-8")
    append_datasets([ds], p)
    assert load_datasets(p)[0].name == 'A "B" \\ C'

def test_checks_go_to_month_files_and_load_across_months(tmp_path):
    a = make_check(date="2026-11-30", url="u"); b = make_check(date="2026-12-01", url="u")
    append_checks([a, b], tmp_path)
    assert (tmp_path / "checks" / "2026-11.jsonl").exists()
    assert load_checks(["2026-11", "2026-12", "2027-01"], tmp_path) == [a, b]

def test_recent_months_crosses_year():
    assert recent_months("2027-01-15", 4) == ["2026-10", "2026-11", "2026-12", "2027-01"]

def test_baseline_round_trip(tmp_path):
    save_baseline({"https://b": 2, "https://a": 1}, tmp_path)
    assert load_baseline(tmp_path) == {"https://a": 1, "https://b": 2}
    assert load_baseline(tmp_path / "missing") == {}
```

（`conftest.py` 里放两个所有测试共用的东西：`make_check(**kw)`，其余字段给固定默认值 `date="2026-12-07", time="02:17", url="https://a/x.tgz", http_status=206, final_host="a", content_type="application/gzip", total_bytes=None, detected="gzip", head_hex="", page_marker="", error=""`；`cfg` fixture，返回 `load_config()` 并用 `dataclasses.replace` 把 `timeout_seconds` 改为 5。）

- [ ] **Step 2:** 运行 `python -m pytest tests/test_store.py -v`，预期 FAIL。
- [ ] **Step 3:** 实现。TOML 写出用自己的小函数（标准库只能读）：字符串用基本字符串，转义 `\` 和 `"`；`size` 为空时不写这一行；`alternative` 为空时不写。
- [ ] **Step 4:** 运行测试，预期 PASS。
- [ ] **Step 5:** Commit `feat: data file storage`。

### Task 3: 认文件格式

**Files:**
- Create: `pipeline/sdl/formats.py`
- Test: `pipeline/tests/test_formats.py`

**Interfaces:**
- Produces:
  - `expected_kind(url: str) -> str | None`：按去掉查询参数后的路径扩展名返回 `zip / gzip / bzip2 / xz / 7z / tar / hdf5 / npy / parquet / text`，认不出返回 `None`。`.tar.gz`、`.tgz` → `gzip`；`.tar.bz2` → `bzip2`；`.tar.xz` → `xz`；`.txt .csv .tsv .json .jsonl` → `text`。
  - `detect(head: bytes, content_type: str) -> str`：返回 `zip / gzip / bzip2 / xz / 7z / tar / hdf5 / npy / parquet / html / unknown`。
  - `compatible(expected: str | None, detected: str) -> bool`：`detected == "html"` → `False`；`expected` 为 `None` 或 `"text"` → `True`；否则 `expected == detected`。

- [ ] **Step 1: 写失败的测试**（表格式）

```python
@pytest.mark.parametrize("url,kind", [
    ("https://a/cifar-10-python.tar.gz", "gzip"), ("https://a/x.tgz", "gzip"),
    ("https://a/x.zip?download=1", "zip"), ("https://a/x.tar", "tar"),
    ("https://a/x.tar.bz2", "bzip2"), ("https://a/x.h5", "hdf5"), ("https://a/x.csv", "text"),
    ("https://drive.google.com/uc?export=download&id=0B7EVK8r0v71pZjFTYXZWM3FlRnM", None),
    ("https://a/data", None),
])
def test_expected_kind(url, kind): assert expected_kind(url) == kind

@pytest.mark.parametrize("head,ctype,kind", [
    (b"PK\x03\x04rest", "application/zip", "zip"),
    (b"\x1f\x8b\x08\x00", "application/octet-stream", "gzip"),
    (b"BZh91AY", "", "bzip2"), (b"\xfd7zXZ\x00", "", "xz"),
    (b"7z\xbc\xaf\x27\x1c", "", "7z"), (b"\x89HDF\r\n\x1a\n", "", "hdf5"),
    (b"\x93NUMPY", "", "npy"), (b"PAR1", "", "parquet"),
    (b"\x00" * 257 + b"ustar\x00", "", "tar"),
    (b"  \n<!DOCTYPE html><html>", "application/octet-stream", "html"),
    (b"hello", "text/html; charset=utf-8", "html"),
    (b"a,b,c\n1,2,3", "text/csv", "unknown"),
])
def test_detect(head, ctype, kind): assert detect(head, ctype) == kind

def test_compatible():
    assert compatible("gzip", "gzip") and compatible(None, "unknown") and compatible("text", "unknown")
    assert not compatible("gzip", "html") and not compatible(None, "html")
    assert not compatible("zip", "gzip")
```

- [ ] **Step 2:** 运行，预期 FAIL。
- [ ] **Step 3:** 实现。`detect` 先看 `content_type` 是否含 `text/html`，再看去掉开头空白后是否以 `<!doctype` 或 `<html`（不区分大小写）开头，再按魔数逐个比较。
- [ ] **Step 4:** 运行，预期 PASS。
- [ ] **Step 5:** Commit `feat: file format detection`。

### Task 4: 检测地址（唯一联网的模块）

**Files:**
- Create: `pipeline/sdl/probe.py`
- Test: `pipeline/tests/test_probe.py`、`pipeline/tests/local_server.py`（测试用本地服务器）

**Interfaces:**
- Consumes: `Config`、`Check`、`formats.detect`。
- Produces:
  - `parse_total(status: int, headers: Mapping[str, str]) -> int | None`：206 时从 `Content-Range: bytes 0-4095/170498071` 取 `170498071`，`/*` 返回 `None`；200 时取 `Content-Length`；都没有返回 `None`。
  - `find_marker(body: bytes, cfg: Config) -> str`：正文里出现 `cfg.gdrive_quota_markers` 任一条 → `"gdrive_quota"`；出现 `cfg.gdrive_confirm_markers` 任一条 → `"gdrive_confirm"`；否则 `""`。
  - `probe_url(url: str, cfg: Config, now: datetime) -> Check`
  - `probe_all(urls: list[str], cfg: Config, now: datetime | None = None) -> list[Check]`：返回顺序和 `urls` 相同。

- [ ] **Step 1: 写本地服务器** `local_server.py`：`ThreadingHTTPServer` 在随机端口，路由：
  - `/range.tar.gz`：支持 Range，返回 206 和 `Content-Range: bytes 0-4095/1000000`，内容以 `\x1f\x8b` 开头；
  - `/norange.bin`：忽略 Range，返回 200、`Content-Length: 10000000`，然后持续写 10 MB；
  - `/chunked.zip`：200，不给 `Content-Length`（分块传输），内容以 `PK\x03\x04` 开头；
  - `/missing`：404；`/limited`：429；`/forbidden`：403；
  - `/moved.zip` → 302 到 `/login`，`/login` 返回 200 的 HTML 页面；
  - `/q`：带查询参数时把收到的完整路径写进响应头 `X-Path`，内容是 gzip 魔数。
  提供 pytest fixture `server`，返回基地址，结束时关闭。
- [ ] **Step 2: 写失败的测试**

```python
NOW = datetime(2026, 12, 7, 2, 17, tzinfo=UTC)

def test_parse_total():
    assert parse_total(206, {"Content-Range": "bytes 0-4095/170498071"}) == 170498071
    assert parse_total(206, {"Content-Range": "bytes 0-4095/*"}) is None
    assert parse_total(200, {"Content-Length": "123"}) == 123
    assert parse_total(200, {}) is None

def test_range_supported(server, cfg):
    c = probe_url(server + "/range.tar.gz", cfg, NOW)
    assert (c.http_status, c.total_bytes, c.detected) == (206, 1000000, "gzip")
    assert (c.date, c.time, c.error) == ("2026-12-07", "02:17", "")

def test_server_ignores_range_we_stop_early(server, cfg):
    t = time.monotonic()
    c = probe_url(server + "/norange.bin", cfg, NOW)
    assert c.http_status == 200 and c.total_bytes == 10000000
    assert time.monotonic() - t < 5          # 没有把 10 MB 读完

def test_chunked_has_no_size(server, cfg):
    c = probe_url(server + "/chunked.zip", cfg, NOW)
    assert c.total_bytes is None and c.detected == "zip"

def test_redirect_to_html_page(server, cfg):
    c = probe_url(server + "/moved.zip", cfg, NOW)
    assert c.http_status == 200 and c.detected == "html" and c.final_host == "127.0.0.1"

@pytest.mark.parametrize("path,status", [("/missing", 404), ("/limited", 429), ("/forbidden", 403)])
def test_error_statuses_recorded(server, cfg, path, status):
    assert probe_url(server + path, cfg, NOW).http_status == status

def test_dns_failure(cfg):
    c = probe_url("http://no-such-host.invalid/x.zip", cfg, NOW)
    assert c.http_status is None and c.error == "dns"

def test_query_string_kept(server, cfg):
    c = probe_url(server + "/q?export=download&id=AbC-_1", cfg, NOW)
    assert c.detected == "gzip"   # 服务器端断言收到的路径含 "id=AbC-_1"

def test_probe_all_keeps_order(server, cfg):
    urls = [server + "/missing", server + "/range.tar.gz"]
    assert [c.url for c in probe_all(urls, cfg, NOW)] == urls

def test_find_marker(cfg_with_markers):
    assert find_marker(b"<html>Quota exceeded for this file</html>", cfg_with_markers) == "gdrive_quota"
    assert find_marker(b"<html>nothing</html>", cfg_with_markers) == ""
```

（`cfg` 来自 `conftest.py`；`cfg_with_markers` 在本测试文件里用 `dataclasses.replace` 填入测试用的提示文字 `("Quota exceeded",)`。）

- [ ] **Step 3:** 运行，预期 FAIL。
- [ ] **Step 4:** 实现。要点：
  - 请求带 `Range: bytes=0-{range_bytes-1}` 和 `User-Agent`；`urllib` 默认跟随跳转，`final_host` 取 `resp.url` 的域名。
  - 只 `read(range_bytes)` 一次就关闭连接，不管状态码是 200 还是 206。
  - `HTTPError` 也读最多 `range_bytes` 的正文（Google Drive 的提示页可能带错误状态码），记录状态码。
  - `error` 只取这几个值：`dns`（`URLError` 的原因是 `socket.gaierror`）、`timeout`、`reset`（`ConnectionResetError`）、`ssl`、其余为 `other:` 加异常类名。
  - `head_hex` 只存前 16 字节的十六进制；`detected` 用 `formats.detect` 在拿到的全部字节上算。
  - `probe_all`：`ThreadPoolExecutor(cfg.workers)`，每个域名一个 `threading.Semaphore(cfg.per_host)`。
- [ ] **Step 5:** 运行测试，预期 PASS。
- [ ] **Step 6:** Commit `feat: probe download URLs with ranged requests`。

### Task 5: 判定

**Files:**
- Create: `pipeline/sdl/classify.py`
- Test: `pipeline/tests/test_classify.py`

**Interfaces:**
- Consumes: `Check`、`Result`、`Day`、`FileState`、`DatasetState`、`Dataset`、`Config`、`formats.expected_kind`、`formats.compatible`。
- Produces:
  - `classify_check(check: Check, expected_size: int | None, cfg: Config) -> Result`
  - `day_status(results: list[Result]) -> Day`
  - `daily(checks: list[Check], expected: dict[str, int | None], cfg: Config, start: str, end: str) -> dict[str, list[tuple[str, Day]]]`：每个地址从 `start` 到 `end` 每天一项，没检测的日子是 `NO_DATA`。
  - `file_state(url: str, days: list[tuple[str, Day]], cfg: Config) -> FileState`
  - `dataset_state(ds: Dataset, files: list[FileState]) -> DatasetState`
  - `new_baseline(checks: list[Check], known: dict[str, int], datasets: list[Dataset], cfg: Config) -> dict[str, int]`：只为 `size` 为空、还不在 `known` 里的文件，取第一次判为 `OK` 且 `total_bytes` 不为空的大小；返回合并后的完整字典。

`classify_check` 规则，按顺序取第一个满足的（DESIGN.md 4.2）：
1. `error == "dns"` → `GONE`；其他非空 `error` → `TEMPORARY`
2. `page_marker == "gdrive_quota"` → `TEMPORARY`；`"gdrive_confirm"` → `GDRIVE_CONFIRM`
3. 状态码 429 或 ≥ 500 → `TEMPORARY`
4. 状态码 404、410 → `GONE`
5. 状态码 403 → 域名（`final_host` 或原地址的域名）在 `cfg.blocked_hosts` 里则 `BLOCKED`，否则 `GONE`
6. 状态码 200、206 → 格式不兼容（`compatible(expected_kind(url), detected)` 为假）则 `NOT_FILE`；`expected_size` 和 `total_bytes` 都不为空且不相等则 `CHANGED`；否则 `OK`
7. 其他状态码 → `GONE`

`day_status`：有 `OK` 或 `GDRIVE_CONFIRM` → `UP`；有 `CHANGED` → `UP_CHANGED`；列表非空且全是 `GONE`/`NOT_FILE` → `FAILED`；列表为空 → `NO_DATA`；其余 → `UNAVAILABLE`。

`file_state`：按 Global Constraints 里的"尾段"算法；`since` 是尾段里第一个失败日（失效时）或尾段第一天（长期无法下载、观察中时）；`last_up` 是尾段之前最后一个 `UP`/`UP_CHANGED` 日；没有尾段时最后一个有数据的日子是 `UP_CHANGED` → `changed`，`UP` → `up`；全是 `NO_DATA` → `unknown`。

`dataset_state`：`skip` 非空 → `skipped`；全部 `dead` → `dead`；部分 `dead` → `partial`；有 `long_unavailable` → `long_unavailable`；有 `failing` → `failing`；有 `changed` → `changed`；全部 `up` → `up`；其余 `unknown`。

- [ ] **Step 1: 写失败的测试**

```python
@pytest.mark.parametrize("kw,size,result", [
    (dict(http_status=206, detected="gzip", total_bytes=10, url="https://a/x.tgz"), 10, Result.OK),
    (dict(http_status=206, detected="gzip", total_bytes=11, url="https://a/x.tgz"), 10, Result.CHANGED),
    (dict(http_status=200, detected="gzip", total_bytes=None, url="https://a/x.tgz"), 10, Result.OK),
    (dict(http_status=200, detected="html", url="https://a/x.zip"), None, Result.NOT_FILE),
    (dict(http_status=200, detected="html", url="https://a/data"), None, Result.NOT_FILE),
    (dict(http_status=404), None, Result.GONE), (dict(http_status=410), None, Result.GONE),
    (dict(http_status=403, final_host="s3.amazonaws.com"), None, Result.GONE),
    (dict(http_status=403, final_host="blocked.example"), None, Result.BLOCKED),
    (dict(http_status=429), None, Result.TEMPORARY), (dict(http_status=503), None, Result.TEMPORARY),
    (dict(http_status=None, error="timeout"), None, Result.TEMPORARY),
    (dict(http_status=None, error="dns"), None, Result.GONE),
    (dict(http_status=200, detected="html", page_marker="gdrive_quota"), None, Result.TEMPORARY),
    (dict(http_status=200, detected="html", page_marker="gdrive_confirm"), None, Result.GDRIVE_CONFIRM),
    (dict(http_status=401), None, Result.GONE),
])
def test_classify_check(kw, size, result, cfg_blocked):
    assert classify_check(make_check(**kw), size, cfg_blocked) == result

def test_day_status():
    assert day_status([Result.GONE, Result.OK]) == Day.UP
    assert day_status([Result.CHANGED, Result.GONE]) == Day.UP_CHANGED
    assert day_status([Result.GONE, Result.NOT_FILE]) == Day.FAILED
    assert day_status([Result.GONE, Result.TEMPORARY]) == Day.UNAVAILABLE
    assert day_status([]) == Day.NO_DATA

U, C, F, T, N = Day.UP, Day.UP_CHANGED, Day.FAILED, Day.UNAVAILABLE, Day.NO_DATA
def days(*ds): return [(f"2026-12-{i + 1:02d}", d) for i, d in enumerate(ds)]

def test_dead_after_three_failed_days(cfg):
    s = file_state("u", days(U, F, F, F), cfg)
    assert (s.state, s.since, s.last_up) == ("dead", "2026-12-02", "2026-12-01")

def test_two_failed_days_is_failing(cfg):
    assert file_state("u", days(U, F, F), cfg).state == "failing"

def test_no_data_and_unavailable_neither_break_nor_count(cfg):
    assert file_state("u", days(U, F, N, T, F, F), cfg).state == "dead"
    assert file_state("u", days(U, F, N, T, F), cfg).state == "failing"

def test_one_up_day_recovers(cfg):
    assert file_state("u", days(F, F, F, U), cfg).state == "up"

def test_long_unavailable_after_14_days(cfg):
    assert file_state("u", days(U, *[T] * 14), cfg).state == "long_unavailable"
    assert file_state("u", days(U, *[T] * 13), cfg).state == "failing"

def test_changed_and_unknown(cfg):
    assert file_state("u", days(U, C), cfg).state == "changed"
    assert file_state("u", days(N, N), cfg).state == "unknown"

def test_daily_fills_missing_days_and_crosses_month(cfg):
    checks = [make_check(date="2026-11-30", url="u", http_status=404),
              make_check(date="2026-12-02", url="u", http_status=404)]
    d = daily(checks, {"u": None}, cfg, "2026-11-30", "2026-12-02")["u"]
    assert d == [("2026-11-30", F), ("2026-12-01", N), ("2026-12-02", F)]

def test_dataset_state():
    up, dead = fs("up"), fs("dead")
    assert dataset_state(ds(), [up, dead]).state == "partial"
    assert dataset_state(ds(), [dead, dead]).state == "dead"
    assert dataset_state(ds(skip="需登录"), []).state == "skipped"
    assert dataset_state(ds(), [up, fs("changed")]).state == "changed"

def test_new_baseline_takes_first_ok_size_only_for_unsized(cfg):
    d = [Dataset("a", "A", ("torchvision",), "", (FileEntry("u1"), FileEntry("u2", 5)))]
    checks = [make_check(url="u1", http_status=404),
              make_check(url="u1", http_status=206, total_bytes=7, detected="unknown"),
              make_check(url="u2", http_status=206, total_bytes=9, detected="unknown")]
    assert new_baseline(checks, {}, d, cfg) == {"u1": 7}
    assert new_baseline(checks, {"u1": 3}, d, cfg) == {"u1": 3}
```

（`fs(state)`、`ds(**kw)` 是测试文件里的小工厂函数；`cfg_blocked` 的 `blocked_hosts=("blocked.example",)`。）

- [ ] **Step 2:** 运行，预期 FAIL。
- [ ] **Step 3:** 实现。
- [ ] **Step 4:** 运行，预期 PASS。
- [ ] **Step 5:** Commit `feat: classify checks into daily and dataset states`。

### Task 6: 从库源码抽候选

**Files:**
- Create: `pipeline/sdl/seed.py`
- Test: `pipeline/tests/test_seed.py`、`pipeline/tests/fixtures/seed/`（缩小版的假源码目录）

**Interfaces:**
- Consumes: `Candidate`、`Dataset`、`FileEntry`、`formats.expected_kind`。
- Produces:
  - `normalize_id(name: str) -> str`：小写，只留字母和数字（`"CIFAR-10"` → `"cifar10"`）。
  - `tfds_candidates(root: Path) -> list[Candidate]`：读 `tensorflow_datasets/**/checksums.tsv`（数据集名 = 所在目录名）和 `tensorflow_datasets/url_checksums/*.txt`（数据集名 = 文件名去掉扩展名）。每行第一列地址、第二列大小（整数）；以 `#` 开头或空行跳过；分隔符可能是制表符或空格。
  - `torchvision_candidates(root: Path) -> tuple[list[Candidate], list[str]]`：遍历 `torchvision/datasets/*.py`（跳过 `__init__.py`、`utils.py`、`vision.py`），用 `ast` 取所有字符串常量：
    - 以 `http` 开头、且 `expected_kind` 不为 `None` 或地址里含 `download` 的 → 文件地址；
    - 文件里调用了 `download_file_from_google_drive` 时，匹配 `^[0-9A-Za-z_-]{25,44}$` 的字符串常量 → `https://drive.google.com/uc?export=download&id=<编号>`；
    - f-string 里的地址无法展开，写进第二个返回值（"需要手工补"的列表，形如 `"mnist.py: https://…/{}"`）。
    - 数据集名 = 模块文件名。
  - `merge(cands: list[Candidate]) -> list[Candidate]`：按 `id` 合并，地址去重保持首次出现顺序，`libraries` 合并排序。
  - `sample_files(files: tuple[FileEntry, ...], n: int) -> tuple[FileEntry, ...]`：`len <= n` 原样；否则第一个、最后一个，加中间均匀取的 `n - 2` 个，保持原顺序。
  - `to_dataset(c: Candidate, cfg: Config) -> Dataset`：`name` 用候选名，`homepage=""`，`files=sample_files(...)`。

- [ ] **Step 1: 建 fixture 目录**：`fixtures/seed/vision/torchvision/datasets/` 下放三个缩小版文件（一个普通 URL 列表、一个 Google Drive 编号元组 + `download_file_from_google_drive` 调用、一个 f-string 地址）；`fixtures/seed/tfds/tensorflow_datasets/` 下放一个 `foo/checksums.tsv`（3 行，含一个注释行）和一个 `url_checksums/bar.txt`（空格分隔）。内容照真实文件的格式缩写（真实文件见 torchvision 的 `celeba.py`、`mnist.py` 和 TFDS 任一 `checksums.tsv`）。
- [ ] **Step 2: 写失败的测试**

```python
def test_normalize_id():
    assert normalize_id("CIFAR-10") == "cifar10" and normalize_id("i_naturalist2021") == "inaturalist2021"

def test_tfds_candidates(fixtures):
    c = {x.id: x for x in tfds_candidates(fixtures / "tfds")}
    assert [f.size for f in c["foo"].files] == [100, 200]       # 注释行被跳过
    assert c["bar"].libraries == ("tfds",)

def test_torchvision_candidates(fixtures):
    cands, manual = torchvision_candidates(fixtures / "vision")
    byid = {x.id: x for x in cands}
    assert byid["fakegdrive"].files[0].url == \
        "https://drive.google.com/uc?export=download&id=0B7EVK8r0v71pZjFTYXZWM3FlRnM"
    assert any("{" in m for m in manual)

def test_merge_dedupes_urls_and_unions_libraries():
    a = Candidate("cifar10", "cifar10", ("torchvision",), (FileEntry("u1"), FileEntry("u2")), "a")
    b = Candidate("cifar10", "cifar10", ("tfds",), (FileEntry("u2", 5), FileEntry("u3")), "b")
    m = merge([a, b])[0]
    assert m.libraries == ("tfds", "torchvision")
    assert [f.url for f in m.files] == ["u1", "u2", "u3"]

def test_sample_files():
    fs_ = tuple(FileEntry(f"u{i}") for i in range(100))
    got = [f.url for f in sample_files(fs_, 5)]
    assert len(got) == 5 and got[0] == "u0" and got[-1] == "u99" and got == sorted(got, key=lambda u: int(u[1:]))
    assert sample_files(fs_[:3], 5) == fs_[:3]
```

- [ ] **Step 3:** 运行，预期 FAIL。
- [ ] **Step 4:** 实现。
- [ ] **Step 5:** 运行，预期 PASS。
- [ ] **Step 6:** Commit `feat: extract candidate datasets from library sources`。

### Task 7: 汇总报告和命令行

**Files:**
- Create: `pipeline/sdl/report.py`、`pipeline/sdl/cli.py`
- Modify: `pipeline/sdl/__main__.py`
- Test: `pipeline/tests/test_report.py`、`pipeline/tests/test_cli.py`

**Interfaces:**
- Consumes: Task 2、4、5、6 的全部 Produces。
- Produces:
  - `summarize(datasets: list[Dataset], states: list[DatasetState], last_checks: dict[str, Check], today: str) -> str`：Markdown。`last_checks` 是每个地址最后一次检测（"最近一次检测结果"从这里取）。第一行是结论句，每个库一句，句式固定："torchvision：N 个数据集里，X 个失效，Y 个部分文件失效，Z 个长期无法下载。"（数字为 0 的部分照样写出）；下面一张表，列出状态不是 `up`/`skipped` 的数据集：名字、状态、最早的 `since`、最后一次能下载、最近一次检测结果（`HTTP 404` 或错误名）。没有异常时写"全部能下载"。
  - `cli.main(argv: list[str] | None = None) -> int`，子命令：
    - `candidates --torchvision PATH --tfds PATH`：写 `data/candidates.jsonl`，把"需要手工补"的列表打印出来。
    - `add ID [ID ...]`：从 `candidates.jsonl` 取出，`to_dataset` 后追加到 `datasets.toml`；`id` 已存在的跳过并提示。
    - `probe`：检测 `datasets.toml` 里所有 `skip` 为空的数据集的全部文件，追加检测记录，更新 baseline。
    - `report [--today YYYY-MM-DD]`：读最近 4 个月的记录，判定，打印 `summarize` 结果；环境变量 `GITHUB_STEP_SUMMARY` 存在时同时追加写入该文件。
    - `sample URL --out PATH`：用 `probe` 同样的请求方式把返回的前 `range_bytes` 字节原样存到 `PATH`（做测试样例用）。

- [ ] **Step 1: 写失败的测试**

```python
def test_summary_headline_and_table():
    md = summarize([ds("a", ("torchvision",)), ds("b", ("torchvision",)), ds("c", ("tfds",))],
                   [state("a", "dead", since="2026-12-02", last_up="2026-12-01"),
                    state("b", "up"), state("c", "up")],
                   {"https://x/a": last("a", 404)}, "2026-12-07")
    assert "torchvision：2 个数据集里，1 个失效，0 个部分文件失效，0 个长期无法下载。" in md
    assert "TFDS：1 个数据集里，0 个失效" in md
    assert "| a |" in md and "2026-12-02" in md and "HTTP 404" in md

def test_summary_all_fine():
    assert "全部能下载" in summarize([ds("a", ("tfds",))], [state("a", "up")], {}, "2026-12-07")

def test_cli_add_skips_existing(tmp_data):
    # tmp_data：临时 data/ 目录，含 candidates.jsonl（cifar10、mnist）和已有 cifar10 的 datasets.toml
    assert main(["add", "cifar10", "mnist", "--data-dir", str(tmp_data)]) == 0
    assert [d.id for d in load_datasets(tmp_data / "datasets.toml")] == ["cifar10", "mnist"]

def test_cli_report_writes_step_summary(tmp_data, tmp_path, monkeypatch):
    out = tmp_path / "summary.md"; monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(out))
    assert main(["report", "--today", "2026-12-07", "--data-dir", str(tmp_data)]) == 0
    assert out.read_text(encoding="utf-8").startswith("torchvision：")
```

（所有子命令都接受 `--data-dir`，默认 `store.DATA_DIR`，方便测试。库名在报告里显示为 `torchvision`、`TFDS`。测试里的 `state(id, st, since=None, last_up=None)` 工厂造一个只含一个文件 `f"https://x/{id}"` 的 `DatasetState`；`last(id, status)` 工厂造该文件最后一次检测的 `Check`。）

- [ ] **Step 2:** 运行，预期 FAIL。
- [ ] **Step 3:** 实现 `report.py` 和 `cli.py`（`argparse`；`probe` 用当前 UTC 时间；`report` 的判定区间是 `today` 往前 90 天）。
- [ ] **Step 4:** 运行全部测试和 ruff，预期 PASS。
- [ ] **Step 5:** Commit `feat: report and command line`。

### Task 8: 定时检测工作流

**Files:**
- Create: `.github/workflows/probe.yml`

**Interfaces:**
- Consumes: `python -m sdl probe`、`python -m sdl report`。

- [ ] **Step 1:** 照抄 still-coming-soon 的 `.github/workflows/daily.yml` 结构，改为：
  - 触发：`cron: "17 2 * * *"` 和 `cron: "17 14 * * *"`，加 `workflow_dispatch`；`concurrency: group: probe`。
  - 权限只要 `contents: write`（M1 不部署网站，去掉 pages 相关部分和 deploy 任务）。
  - 步骤：checkout → setup-python 3.12 → 在 `pipeline/` 下 `python -m sdl probe` → `python -m sdl report` → 提交 `data/checks data/baseline.jsonl`，提交信息 `data: probe $(date -u +%F)`，`git pull --rebase && git push` 重试 3 次（照抄原文件的循环）。
- [ ] **Step 2:** 不装依赖，无法本地校验 YAML。人工核对两个 cron、`workflow_dispatch`、提交路径三处和本步骤一致；推送后在 GitHub 的 Actions 页面确认工作流出现、能手动触发（Task 9 Step 5 时做）。
- [ ] **Step 3:** Commit `ci: scheduled probe workflow`。

### Task 9: 第一版数据集名单（需要 Calvin 确认）

**Files:**
- Create: `data/candidates.jsonl`、`data/datasets.toml`
- Modify: `pipeline/config.toml`（版本号、Google Drive 提示文字）
- Create: `pipeline/tests/fixtures/gdrive/`（真实样例）
- Modify: `pipeline/tests/test_classify.py`（用真实样例的测试）

- [ ] **Step 1:** 查最新正式版本：`git ls-remote --tags https://github.com/pytorch/vision.git` 和 `https://github.com/tensorflow/datasets.git`，取最新的非预发布版本号，写进 `config.toml` 的 `torchvision_version`、`tfds_version`。按该版本浅克隆到临时目录（不放进本仓库）。
- [ ] **Step 2:** 运行 `python -m sdl candidates --torchvision <vision 目录> --tfds <datasets 目录>`。预期：torchvision 约 30 个、TFDS 约 324 个候选（DESIGN.md 第 2 节的数字），打印出"需要手工补"的地址。
- [ ] **Step 3:** 选名单并 `add`：
  - torchvision 的全部候选。
  - TFDS：只从下载地址不在 `storage.googleapis.com`、`huggingface.co`、`github.com`、`raw.githubusercontent.com`、`zenodo.org`、`kaggle.com` 的候选里挑（约 218 个），选教程和论文常见的经典数据集，凑到总数约 130 个。
  - 需要登录的（ImageNet 等）和 `ftp://` 地址：手工在 `datasets.toml` 里把 `skip` 填上原因。
  - "需要手工补"的地址：手工展开后补进对应数据集的 `[[dataset.file]]`。
  - 每个数据集补 `name`（官方写法，如 `CIFAR-10`）和 `homepage`。`alternative` 留到 M3。
  - torchvision 一个模块里有多个数据集的（如 `cifar.py` 里有 CIFAR-10 和 CIFAR-100，`mnist.py` 里有 MNIST、FashionMNIST、KMNIST、EMNIST、QMNIST），`add` 后手工拆成多条，`id` 改成和 TFDS 一致的写法（`cifar10`、`fashion_mnist` 归一化后为 `fashionmnist`）；拆完后和 TFDS 同名的数据集合并成一条，`libraries` 写两个库。
- [ ] **Step 4: 停下来，把名单交给 Calvin 确认**：列出数据集数量、torchvision 和 TFDS 各多少、标了 `skip` 的有哪些及原因。按他的意见增删后再继续。
- [ ] **Step 5:** 在 GitHub Actions 上手动触发一次 `probe.yml`（需要 Calvin 先建好 GitHub 仓库 `Calvin1989/still-downloadable` 并推送）。
- [ ] **Step 6:** 从检测记录里找出 `final_host` 含 `google` 且 `detected == "html"` 的地址，用 `workflow_dispatch` 跑一个临时步骤 `python -m sdl sample <地址> --out ...` 抓下真实页面，存进 `tests/fixtures/gdrive/`（预期至少能抓到 CelebA 的额度提示页或大文件确认页之一；抓不到哪种就在报告里说明，那种的提示文字暂时留空）。
- [ ] **Step 7:** 按真实页面里的固定文字填 `gdrive_quota_markers`、`gdrive_confirm_markers`；加测试：用 fixture 文件的内容调用 `find_marker`，分别得到 `"gdrive_quota"`、`"gdrive_confirm"`。运行全部测试，预期 PASS。
- [ ] **Step 8:** Commit `data: first dataset list` 和 `feat: recognize Google Drive pages from real samples`（两次提交）。

### Task 10: 第一次结果

- [ ] **Step 1:** 再手动触发一次 `probe.yml`，在运行页面的 Summary 里看 `report` 的输出。
- [ ] **Step 2:** 把报告结论句和异常表原样贴给 Calvin，同时说明：只检测了一天，按规则还没有任何数据集会被判为"失效"（需要连续 3 天），当前看到的是"观察中"的数量；3 天后再看一次才有第一个可靠数字。
- [ ] **Step 3:** 3 天后再看报告，和 Calvin 一起决定是否继续 M2（DESIGN.md 第 10、11 节的止损点）。
