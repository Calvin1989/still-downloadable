<h1 align="center">Still downloadable</h1>

<p align="center">
  <b>Can you still download the datasets built into torchvision and TensorFlow Datasets from their official addresses?</b><br>
  Checked twice a day. For the ones you can't, we list where you can.
</p>

<p align="center">
  <a href="https://calvin1989.github.io/still-downloadable/"><b>Website</b></a> ·
  <a href="https://calvin1989.github.io/still-downloadable/about.html">Rules</a> ·
  <a href="#if-you-maintain-a-dataset-or-know-a-new-address">For dataset authors</a> ·
  <a href="#data">Data</a> ·
  <a href="README.zh-CN.md">中文</a>
</p>

<p align="center">
  <a href="https://github.com/Calvin1989/still-downloadable/actions/workflows/probe.yml"><img src="https://img.shields.io/github/actions/workflow/status/Calvin1989/still-downloadable/probe.yml?label=daily%20check" alt="daily check"></a>
  <a href="https://github.com/Calvin1989/still-downloadable/commits/main"><img src="https://img.shields.io/github/last-commit/Calvin1989/still-downloadable?label=data%20updated" alt="data updated"></a>
  <a href="https://github.com/Calvin1989/still-downloadable/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/Calvin1989/still-downloadable/test.yml?label=tests" alt="tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Calvin1989/still-downloadable" alt="license"></a>
</p>

<p align="center">
  <a href="https://calvin1989.github.io/still-downloadable/"><img src="docs/images/home.en.png" width="760" alt="The website's home page: a one-sentence summary at the top, then datasets grouped by status, one row each, with a bar showing whether it could be downloaded on each of the last 90 days"></a>
</p>

## What we found

As of 2026-12-09, **133 datasets** checked:

- **13 cannot be downloaded at all.** Every official address is gone, including Stanford Cars, SUN397, HMDB51, KDD Cup 99, Common Voice and TED-LIUM.
- **10 are partly broken.** Some of the addresses the libraries use no longer work.
- **9 more are under watch.** Recent checks failed, but not yet for 3 days in a row.

A few examples:

- **MNIST**: the original address `yann.lecun.com` returns 404. torchvision tries its own mirror first, so most people never notice; code that uses the original address fails.
- **Stanford Cars**: Stanford's original address returns 404, so TFDS fails. torchvision has dropped the automatic download, and its docs say the original address is no longer available.
- **LFW**: the `vis-www.cs.umass.edu` domain TFDS uses no longer resolves; the figshare copy torchvision uses still works.
- **Common Voice**: the Amazon S3 address in TFDS returns 403. Mozilla now distributes it through the Mozilla Data Collective, which requires an account.

For 20 of the 23 broken datasets we found somewhere that works. It is listed under each dataset on the website.

## What counts as "cannot be downloaded"

Each check asks for the first 4 KB of the file only, never the whole file.

| Result of one check | Counts as |
|---|---|
| 404, 410 or 403, or the domain no longer resolves | failed |
| The address opens, but returns a web page instead of a data file | failed |
| Timeout or 5xx server error | temporarily unavailable, not a failure |
| Google Drive's "can't scan for viruses, download anyway?" page | downloadable |

A day counts as downloadable if any check that day succeeded. An address is marked "Not downloadable" only after **3 failed days in a row**; until then it is "Under watch". TFDS records each file's size; a file that downloads but has a different size is marked "File changed", not "Not downloadable".

Checking started on 2026-12-06. For anything already broken that day, the website says "Already not downloadable when monitoring began" rather than guessing when it broke. All thresholds are in [`pipeline/config.toml`](pipeline/config.toml); the full rules are on the website's [Rules](https://calvin1989.github.io/still-downloadable/about.html) page.

## If you maintain a dataset, or know a new address

- **It actually downloads?** Checks run on GitHub Actions machines in the US, and a few sites block data-center traffic. Please [tell us](https://github.com/Calvin1989/still-downloadable/issues/new?template=still-works.yml); we'll confirm in a browser and mark it.
- **There's a new official address?** Please [send it](https://github.com/Calvin1989/still-downloadable/issues/new?template=new-address.yml) and we'll add it as an alternative.
- **An alternative stopped working?** Please [tell us](https://github.com/Calvin1989/still-downloadable/issues/new?template=alternative-broken.yml).

Alternatives are limited to the same data on public platforms. This site hosts no dataset files.

## Data

Everything is in [`data/`](data/) and committed after each run, so the git history is the record of every check.

| Path | Contents |
|---|---|
| `data/datasets.toml` | The datasets and addresses checked, expected sizes, alternatives (maintained by hand) |
| `data/candidates.jsonl` | Every candidate address extracted from the two libraries' source code |
| `data/checks/<year-month>.jsonl` | The result of each check of each address: status code, first bytes of the file, size, and so on |
| `data/baseline.jsonl` | For files with no expected size, the size read the first time they downloaded |

Everything the website shows is also in [`status.json`](https://calvin1989.github.io/still-downloadable/data/status.json); its format may change.

## How it works

```mermaid
flowchart LR
  A["torchvision / TFDS<br/>source code"] --> B["candidate<br/>addresses"]
  B --> C["datasets.toml<br/>picked by hand"]
  C --> D["twice a day<br/>request first 4 KB"]
  D --> E["work out status"]
  E --> F["website"]
```

1. **Extract addresses** from pinned versions of torchvision (v0.29.2) and TFDS (v4.9.10).
2. **Pick** the commonly used datasets by hand into `datasets.toml`. For datasets split into many files, at most 5 are sampled.
3. **Check** (daily at 02:17 and 14:17 UTC): fetch the first 4 KB of each address and judge it by status code, the file's first bytes and its size. At most 2 requests to the same site at once.
4. **Work out** the status of each file and each dataset using the rules above.
5. **Build the website** as static pages and deploy it to GitHub Pages.

## Run it yourself

Python 3.11+, standard library only.

```bash
cd pipeline
python -m sdl candidates --torchvision <vision source dir> --tfds <datasets source dir>  # → data/candidates.jsonl
python -m sdl add mnist cifar10                    # candidates → data/datasets.toml
python -m sdl probe                                # → data/checks/
python -m sdl report                               # print a summary
python -m sdl build                                # → data/site/status.json
python -m sdl render                               # → public/
```

Each step only reads the previous step's files and can be re-run on its own. Tests need no network: `pip install pytest ruff && ruff check . && pytest`. Design notes (in Chinese) are in [DESIGN.md](DESIGN.md).

## FAQ

<details>
<summary><b>Why not download the whole file and verify its checksum?</b></summary>

Some datasets have single files over 100 GB (Places365, for example). Downloading everything twice a day isn't practical, and it would load the dataset authors' servers. The first 4 KB show whether it is really a data file (the header of an archive, image and so on), and together with comparing the size against the record, that catches most breakages. It cannot catch a file whose content was silently replaced with one of exactly the same size.
</details>

<details>
<summary><b>Why wait 3 days before calling it broken?</b></summary>

Sites go down for maintenance, hit rate limits, or have bad days. Three failed days in a row is very unlikely to be temporary. Until then, the website marks it "Under watch".
</details>

<details>
<summary><b>Why only torchvision and TFDS?</b></summary>

These two libraries hard-code download addresses in their source and fetch them when you call them, so they are what breaks when an address dies. Most datasets on Hugging Face keep their files on Hugging Face's own servers, which is why they often serve as alternatives.
</details>

<details>
<summary><b>Are the alternatives the same as the original files?</b></summary>

We only list the same data on public platforms, and each note says what it is, such as "official new address", "community upload, not official" or "account needed". Before using a community copy, it's worth checking the file count or a checksum.
</details>

## License

Code is under the [MIT](LICENSE) license. Datasets belong to their authors.
