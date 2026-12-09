<h1 align="center">Still downloadable</h1>

<p align="center">
  <b>torchvision 和 TensorFlow Datasets 里的常用数据集，官方下载地址现在还能下吗？</b><br>
  每天检测两次，下不了的给出能下的地方。
</p>

<p align="center">
  <a href="https://calvin1989.github.io/still-downloadable/zh/"><b>网站</b></a> ·
  <a href="https://calvin1989.github.io/still-downloadable/zh/about.html">判定规则</a> ·
  <a href="#如果你是数据集作者或者知道新地址">作者看这里</a> ·
  <a href="#数据">数据</a> ·
  <a href="README.md">English</a>
</p>

<p align="center">
  <a href="https://github.com/Calvin1989/still-downloadable/actions/workflows/probe.yml"><img src="https://img.shields.io/github/actions/workflow/status/Calvin1989/still-downloadable/probe.yml?label=daily%20check" alt="daily check"></a>
  <a href="https://github.com/Calvin1989/still-downloadable/commits/main"><img src="https://img.shields.io/github/last-commit/Calvin1989/still-downloadable?label=data%20updated" alt="data updated"></a>
  <a href="https://github.com/Calvin1989/still-downloadable/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/Calvin1989/still-downloadable/test.yml?label=tests" alt="tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Calvin1989/still-downloadable" alt="license"></a>
</p>

<p align="center">
  <a href="https://calvin1989.github.io/still-downloadable/zh/"><img src="docs/images/home.zh.png" width="760" alt="网站首页：顶部一句结论，下面按状态分组列出数据集，每个数据集一行，带最近 90 天每天能否下载的色条"></a>
</p>

## 发现了什么

截至 2026-12-09，检测了 **133 个**数据集：

- **13 个完全下不了**：所有官方地址都已失效，包括 Stanford Cars、SUN397、HMDB51、KDD Cup 99、Common Voice、TED-LIUM。
- **10 个部分文件下不了**：库里写的多个地址中有失效的。
- **另有 9 个还在观察**：最近的检测没有成功，但还没到连续 3 天。

几个例子：

- **MNIST**：原始地址 `yann.lecun.com` 已经 404。torchvision 会先用自己的镜像，所以多数人没察觉；直接用原始地址的代码会报错。
- **Stanford Cars**：斯坦福的原地址已经 404，TFDS 调用会失败。torchvision 已经去掉了自动下载，文档里写着原地址不再提供。
- **LFW**：TFDS 用的 `vis-www.cs.umass.edu` 域名已经解析不到；torchvision 用的 figshare 副本还能下。
- **Common Voice**：TFDS 里的亚马逊 S3 地址返回 403。Mozilla 现在通过 Mozilla Data Collective 提供，需要注册。

23 个下不了的数据集里，20 个找到了能下的地方，写在网站上每个数据集的详情里。

## 怎样算“下不了”

每次只请求文件开头的 4 KB，不下载整个文件。

| 这次检测的结果 | 判定 |
|---|---|
| 返回 404、410 或 403，或者域名解析不到 | 失败 |
| 能打开，但返回的是网页而不是数据文件 | 失败 |
| 超时、服务器 5xx 错误 | 暂时不可用，不算失败 |
| Google Drive“无法扫描病毒，仍要下载吗”页面 | 能下载 |

一天里只要有一次成功，这天就算能下载。同一个地址**连续 3 天失败**才标为下不了，之前标为“观察中”。TFDS 记录了每个文件的大小，能下但大小不一致时标为“文件有变化”，不算下不了。

检测从 2026-12-06 开始。那天就已经下不了的，网站上写“开始检测时就已下不了”，不猜测它是哪天失效的。所有阈值都在 [`pipeline/config.toml`](pipeline/config.toml) 里，完整规则见网站的[判定规则](https://calvin1989.github.io/still-downloadable/zh/about.html)。

## 如果你是数据集作者，或者知道新地址

- **其实能下？** 检测机器在美国的 GitHub Actions 上，少数网站会拦截机房访问。请[告诉我们](https://github.com/Calvin1989/still-downloadable/issues/new?template=still-works.yml)，我们在浏览器里确认后单独标注。
- **有了新的官方地址？** 请[提交新地址](https://github.com/Calvin1989/still-downloadable/issues/new?template=new-address.yml)，我们会加为替代来源。
- **替代来源失效了？** 请[告诉我们](https://github.com/Calvin1989/still-downloadable/issues/new?template=alternative-broken.yml)。

替代来源只列公开平台上内容相同的数据。本站不托管任何数据集文件。

## 数据

所有数据都在 [`data/`](data/) 里，每次检测后自动提交，git 历史就是每次检测的记录。

| 路径 | 内容 |
|---|---|
| `data/datasets.toml` | 检测的数据集和地址、预期大小、替代来源（人工维护） |
| `data/candidates.jsonl` | 从两个库的源码里抽出的全部候选地址 |
| `data/checks/<年-月>.jsonl` | 每次检测每个地址的结果：状态码、文件开头字节、文件大小等 |
| `data/baseline.jsonl` | 没有预期大小的文件，第一次能下时读到的大小 |

网站用到的全部数据另有一份 [`status.json`](https://calvin1989.github.io/still-downloadable/data/status.json)，格式以后可能会变。

## 工作原理

```mermaid
flowchart LR
  A["torchvision / TFDS<br/>源码"] --> B["候选地址"]
  B --> C["datasets.toml<br/>人工挑选"]
  C --> D["每天两次<br/>请求开头 4 KB"]
  D --> E["判定状态"]
  E --> F["网站"]
```

1. **抽地址**：从固定版本的 torchvision（v0.29.2）和 TFDS（v4.9.10）源码里找出下载地址。
2. **挑选**：人工把常用的数据集加进 `datasets.toml`。分片很多的数据集最多抽查 5 个文件。
3. **检测**（每天北京时间 10:17、22:17）：每个地址只取开头 4 KB，根据状态码、文件开头的字节和文件大小判断。同一个网站同时最多 2 个请求。
4. **判定**：按上面的规则算出每个文件、每个数据集的状态。
5. **生成网站**：生成静态页面，部署到 GitHub Pages。

## 自己运行

需要 Python 3.11+，只用标准库。

```bash
cd pipeline
python -m sdl candidates --torchvision <vision 源码目录> --tfds <datasets 源码目录>  # → data/candidates.jsonl
python -m sdl add mnist cifar10                    # 候选 → data/datasets.toml
python -m sdl probe                                # → data/checks/
python -m sdl report                               # 打印汇总
python -m sdl build                                # → data/site/status.json
python -m sdl render                               # → public/
```

每一步只读上一步的文件，可以单独重跑。测试不需要联网：`pip install pytest ruff && ruff check . && pytest`。设计记录见 [DESIGN.md](DESIGN.md)。

## 常见问题

<details>
<summary><b>为什么不下载整个文件、核对校验和？</b></summary>

有的数据集单个文件就超过 100 GB（比如 Places365），每天下载两次不现实，也会给数据集作者的服务器添负担。开头 4 KB 能看出是不是真的数据文件（压缩包、图片等的文件头），再加上文件大小和记录比对，大多数失效都能发现。文件内容被悄悄替换、大小又刚好相同的情况发现不了。
</details>

<details>
<summary><b>为什么要连续 3 天才算下不了？</b></summary>

网站偶尔会出问题、维护或者限流。连续 3 天都失败，基本可以说不是临时的。之前这几天在网站上标为“观察中”。
</details>

<details>
<summary><b>为什么只看 torchvision 和 TFDS？</b></summary>

这两个库把下载地址写在了源码里，用户一调用就会去下载，地址失效时报错的就是它们。Hugging Face 上的数据集大多把文件存在 Hugging Face 自己的服务器上，所以常被用作替代来源。
</details>

<details>
<summary><b>替代来源和原来的文件一样吗？</b></summary>

只收公开平台上内容相同的数据，每条备注里写了来源，比如“官方新地址”“社区上传，非官方”“需注册”。用社区上传的副本前，最好核对一下文件数量或校验和。
</details>

## 许可证

代码采用 [MIT](LICENSE) 许可证。数据集归各自作者所有。
