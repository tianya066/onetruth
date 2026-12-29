<p align="center">
  <img src="docs/assets/logo.svg" width="96" height="96" alt="ONE TRUTH">
</p>

<h1 align="center">ONE TRUTH · OTT</h1>

<p align="center">
  <strong>No pass without proof.</strong><br>
  <em>An auditable, project-agnostic test platform — self-hosted, open source.</em>
</p>

<p align="center">
  <a href="https://github.com/tianya066/onetruth/actions/workflows/ci.yml"><img src="https://github.com/tianya066/onetruth/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/tianya066/onetruth/releases"><img src="https://img.shields.io/badge/version-0.13.3-blue" alt="version"></a>
  <a href="https://pypi.org/project/onetruth/"><img src="https://img.shields.io/pypi/v/onetruth" alt="PyPI"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.11%2B-3776AB" alt="python"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="license"></a>
  <a href="https://modelcontextprotocol.io"><img src="https://img.shields.io/badge/MCP-ready-6E56CF" alt="MCP"></a>
  <a href="https://tianya066.github.io/onetruth/"><img src="https://img.shields.io/badge/docs-online-0891B2" alt="docs"></a>
</p>

<p align="center">
  Requirements / OpenAPI → cases → execution → <strong>seven-state verdicts</strong> → evidence → report → release advice.<br>
  One traceable chain from document to go/no-go.
</p>

<p align="center">
  <a href="README.md">简体中文</a> · <strong>English</strong>
</p>

**Primary use case: auditable regression testing for APIs and Web apps.** Requirements or API docs in; cases, execution, seven-state verdicts, evidence and reports out — one chain where every conclusion can be recomputed from its evidence. Other targets (H5, WeChat Mini Program, native apps, performance, security, accessibility) plug into the same ledger; their maturity is stated plainly below.

<p align="center">
  <img src="docs/assets/demo.svg" alt="ONE TRUTH 60-second demo: init, run --demo, seven-state report" width="920">
</p>

> Terminal recording (real run output): [docs/assets/demo.cast](docs/assets/demo.cast) — replay with `asciinema play docs/assets/demo.cast`.
> Full case study (Chinese): [docs/CASE_STUDY.md](docs/CASE_STUDY.md) — how seven-state verdicts catch a fake pass.

### Capability maturity

| Target | Status | Notes |
|---|---|---|
| API / microservices | ✅ | Stdlib only, zero runtime dependencies |
| Web | ✅ | Playwright + locator degradation chain |
| H5 | ✅ | iPhone / Android / Tablet profiles (touch + mobile viewport) |
| Native Android | 🧪 Ready to wire | Appium + UiAutomator2 + adb; `NOT_RUN` when no device |
| Native iOS | 🧪 Ready to wire | Appium + XCUITest + macOS/Xcode |
| Database | ✅ Read-only | Syntax allow-list + keyword scan + `mode=ro` |
| Security | ✅ Non-destructive | 13 checks behind an authorization gate |
| Accessibility | ✅ Static + browser | 6 static rules; contrast / `tabindex` / `aria-hidden`, optional axe-core |
| WeChat Mini Program | ✅ | Official `wechatide` Skills, verified on a real DevTools window |
| Performance | ✅ | k6 thresholds feed the same ledger; missing k6 → `NOT_RUN` |
| Cross-target chains | ✅ | `ott chain`: pass values from one step to the next |
| Team server | ✅ | `ott serve`: viewer/reporter tokens, HTML reports, audit log |


---

## Why this exists

Most test tools stop at "it ran, it's green". The real overtime comes from what happens *after* that:

| What you hit | What OTT does |
|---|---|
| A case was skipped, the report still looks green | **Seven-state verdicts** — `BLOCKED` / `NOT_RUN` never enter the pass-rate denominator |
| HTTP 200 counted as a pass | Assertions must include business codes, state transitions, **database read-back** |
| Report numbers don't reconcile | Reports are **rendered from the ledger**; every number can be recomputed |
| You can't trace a defect back to the requirement | Every case carries an `anchor` back to section and line |
| AI says "verified" with nothing to show | **The agent cannot write a verdict**; verdicts come from assertions and evidence |
| Full regression takes two hours, so you only run smoke | **Smart regression** runs what's needed and lists what it skipped |

---

## Who it is for / who it is not for

**OTT fits you if:**
- You run API / Web regression and your reports must be reviewable: every pass needs assertions and evidence, no fake all-green
- Your cases get skipped or blocked and you need that shown honestly instead of swallowed by a pass rate
- You use AI to write tests but do not trust AI self-reporting "verified" — verdicts must come from assertions and evidence
- You want zero runtime dependencies, self-hosting, and test data that never leaves your machine

**OTT is not for you if:**
- You only need a test runner and do not care about evidence chains or recomputable reports — pytest / Playwright alone is enough
- Your main battlefield is native-app device regression or large-scale load testing — OTT wires into those, it is not the main tool for them
- You need hosted SaaS with real-time multi-user collaboration — OTT is self-hosted; team support is a read-only report site plus audit log

---

## 60-second start

```bash
pip install onetruth
ott init demo
ott run --demo --expect-fail
```

The built-in demo ships three known defects, so you get a report with real reds and ambers instead of a fake all-green.

`--expect-fail` decouples the demo's exit code from CI: the failing cases are the subject under test, not a build error.

---

## Seven-state verdicts

Booleans lie. A skipped test and a failing test are not the same fact.

| State | Meaning | Counts in pass rate |
|---|---|---|
| `PASS` | Assertions and evidence both satisfied | ✅ |
| `FAIL` | Assertion failed — a real defect | ✅ |
| `OBSERVATION` | Something to look at, not a defect verdict | ✅ |
| `BLOCKED` | Preconditions missing (permission, data, environment) | ❌ |
| `NOT_RUN` | Toolchain or capability unavailable | ❌ |
| `NON_DEFECT` | Confirmed not a product defect | ❌ |
| `KNOWN_GAP` | Registered known gap | ❌ |

When everything was skipped, the pass rate shows **`N/A`** — not 0%, not 100%.

---

## Capability map

Per-target maturity is in the [Capability maturity](#capability-maturity) table at the top.

```bash
ott caps          # what works on *this* machine, and why not
```

---

## One case, many targets

Write a business rule once, compile it to each target, merge into a single report:

```bash
ott run-unified examples/unified-demo.json --demo
```

```
Unified run …: PASS=6, FAIL=1; pass rate 85.7% (7 projections)
Targets: api, db, h5, perf, web
```

The same rule "an archived task cannot be edited" is `FAIL` on **api** but `PASS` on **web / h5** — that cross-target divergence is exactly the fact you want surfaced, not buried in two separate reports.

### UI and native app runs

```bash
# Web / H5: screenshots, console/page errors, failed requests captured per case
ott run-unified examples/unified-demo.json --targets web,h5

# Playwright Trace is off by default (it can contain page snapshots and typed input)
ott run-unified examples/unified-demo.json --targets web --capture-trace

# Static validation for app cases — no emulator, no Appium server needed
ott app examples/unified-app-demo.json

# Native Android once a device is attached
appium --address 127.0.0.1 --port 4723
ott run-unified examples/unified-app-demo.json --targets app-android --udid DEVICE_SERIAL
```

App cases prefer `accessibility_id` / `resource_id`. Writes require a `readback` declaration plus a read-back assertion after the last write; coordinate-only writes are rejected. `noReset` is the default — the app is never wiped, and installing an APK/IPA requires explicit `allow_install: true`.

---

## Commands

Full flags: `ott <command> --help`.

### Ingest

| Command | Purpose |
|---|---|
| `ott doctor [--json]` | Environment check with per-platform install commands |
| `ott init demo` | Initialise the demo project with planted defects |
| `ott ingest <path>` | Ingest requirements (md/txt/docx) or OpenAPI (json/yaml) |
| `ott status [--json]` | One screen: sources, cases, latest run, security, trace chain |

### Generate and execute

| Command | Purpose |
|---|---|
| `ott casegen [--depth] [--accept]` | Draft cases; `--accept` files them after review |
| `ott run [--demo] [--base-url] [--workers N]` | Execute and persist evidence; `--workers` parallelises read-only cases only |
| `ott web --demo` / `ott h5 --demo` | Web / H5 targets |
| `ott db --demo` | Read-only database assertions |
| `ott locator --demo` | Locator degradation chain (offline, no browser) |
| `ott compile <cases>` | Show the per-target compilation plan |
| `ott run-unified <cases>` | Execute one case file across targets, one ledger |
| `ott chain <file>` | Cross-target chain with value capture |
| `ott app <file>` | Static validation for app cases (no emulator) |

### Verdicts and reports

| Command | Purpose |
|---|---|
| `ott report [--print]` | Render a report from the ledger |
| `ott trace` | Orphan check: unsourced cases, evidence-less PASS, writes without read-back |
| `ott diff [--base] [--head]` | Compare two runs: fixed / regressed / still failing / added / removed |
| `ott do "<goal>"` | Test agent: AI picks actions, the ledger decides truth |
| `ott serve` | Team report server (tokens + audit log) |

### Security and quality

| Command | Purpose |
|---|---|
| `ott secure` | Non-destructive security checks (authorization scope required) |
| `ott a11y` | Static accessibility rules (6 checks) |
| `ott a11y --url <url>` | Browser-level audit (contrast / tabindex / aria-hidden; optional axe-core) |
| `ott mp [--project <path>]` | Mini-program preflight: Skills, login state, pending tasks |
| `ott perf --demo` | Performance test via k6 (missing k6 → `NOT_RUN`) |

### AI

| Command | Purpose |
|---|---|
| `ott predict` | Defect-risk prediction, each score with its basis |
| `ott logs <file>` | Log template clustering and anomaly detection |
| `ott data` | Synthetic test data, reproducible by seed |
| `ott review <file> [--ai]` | Structured review of requirements / plans / diffs |
| `ott regress --changed <paths>` | Recommended regression scope |
| `ott skillopt <prompt>` | Prompt optimisation behind a verification gate |

### Governance

| Command | Purpose |
|---|---|
| `ott eval` | Self-check: docs, prompts, case invariants, skill structure |
| `ott site` | Generate the static documentation site (zero dependencies) |

---

## Three lines we do not cross

> A tool's value is not only what it does, but what it refuses to do.

**1. AI never writes PASS/FAIL.**
The agent may choose actions (ingest / casegen / run / triage / report / secure / finish). Verdicts come from assertions and evidence inside `runner`. Models can fabricate a pass in prose, and it sounds convincing.

**2. No evidence, no pass.**
Every `PASS` must carry evidence. A `PASS` without evidence is reported by `ott trace` as a broken chain and exits non-zero. This is a return code, not a suggestion.

**3. No authorization scope, no scanning.**
Security tests must declare scope: `authorized: true` + a target allow-list + an expiry. Missing any one is a hard refusal.

---

## Architecture

<p align="center">
  <img src="docs/assets/architecture.svg" alt="architecture" width="860">
</p>

```
Input        requirements / OpenAPI / logs / database / authorization scope
              ↓
Ingest       requirement points with anchors (back to section and line)
              ↓
Generate     rule-based drafts (AI optional) → human review → filed
              ↓
Execute      API / Web / H5 / DB read-only / Mini Program / Performance / Security / Accessibility
              ↓
Verdict      seven states + evidence on disk + single ledger
              ↓
Output       report (recomputable) → run diff → team server → release advice
```

Executors are pluggable: a new target implements `available()` + `run_cases()`. When the toolchain is missing it returns `NOT_RUN` with the reason, never a fake result.

---

## AI clients

### MCP (works with any client)

```bash
ott-mcp        # stdio server
```

**9 tools** (`ott_doctor` `ott_ingest` `ott_casegen` `ott_run` `ott_triage` `ott_report` `ott_trace` `ott_do` `ott_secure`)
**3 resources** (`ott://status`, `ott://report/latest`, `ott://security/latest`)
**3 prompt templates** (smoke / draft review / failure triage).

```json
{
  "mcpServers": {
    "onetruth": { "command": "ott-mcp", "args": [] }
  }
}
```

### Skills

| Skill | Trigger |
|---|---|
| `ott-onboard` | "Can this project be tested?" → target detection, checkup, first cases |
| `ott-casegen` | "Generate cases from this requirement" → drafts + open questions |
| `ott-triage` | "Why did this fail?" → root-cause candidates + next step |
| `ott-release-advice` | "Can we ship?" → one of three conclusions + prerequisites |

### Model configuration (optional)

```bash
# Local model
ollama pull qwen2.5:7b
export ONETRUTH_LLM_BASE_URL=http://127.0.0.1:11434/v1

# Or any OpenAI-compatible endpoint
export ONETRUTH_LLM_BASE_URL=https://api.openai.com/v1
export ONETRUTH_LLM_API_KEY=sk-...
export ONETRUTH_LLM_MODEL=gpt-4o-mini
```

Without a model, `ott doctor` shows "AI disabled: manual mode" and everything else still works.

---

## Install and deploy

| Path | Command |
|---|---|
| PyPI | `pip install onetruth` |
| Isolated | `pipx install onetruth` |
| Latest from git | `pip install "git+https://github.com/tianya066/onetruth.git"` |
| Docker | `docker build -t onetruth/ott . && docker run --rm -v "$PWD:/work" onetruth/ott doctor` |
| Development | `git clone … && pip install -e . && ott doctor` |

Missing tools? `ott doctor` prints the install command for **your platform** (winget / brew / apt).

---

## Documentation

CI runs ruff lint (`ruff check src tests`), unit tests with a coverage report (in the Actions job summary), real-Postgres integration tests, and a Docker build.

Online: <https://tianya066.github.io/onetruth/> (or `ott site --out site --open` locally).

| Document | Contents |
|---|---|
| [docs/CASE_STUDY.md](docs/CASE_STUDY.md) | Case study: built-in demo vs fake passes (Chinese) |
| [docs/PRD.md](docs/PRD.md) | Product definition, scope, acceptance |
| [docs/ADR.md](docs/ADR.md) | Key design decisions and alternatives |
| [docs/DATA_MODEL.md](docs/DATA_MODEL.md) | Data model and invariants |
| [docs/MULTI_TARGET.md](docs/MULTI_TARGET.md) | Multi-target adapters, locator chain, adding a target |
| [docs/UNIFIED_CASES.md](docs/UNIFIED_CASES.md) | One case, many targets |
| [docs/CHAINS.md](docs/CHAINS.md) | Cross-target value passing |
| [docs/APP_TESTING.md](docs/APP_TESTING.md) | Web/H5 evidence, Appium Android/iOS |
| [docs/RUNS.md](docs/RUNS.md) | Concurrency and run comparison |
| [docs/TEAM_SERVER.md](docs/TEAM_SERVER.md) | Team report server |
| [docs/CI_TEMPLATES.md](docs/CI_TEMPLATES.md) | GitHub Actions / GitLab CI templates |
| [docs/SECURITY_TESTING.md](docs/SECURITY_TESTING.md) | Authorization model and checks |
| [docs/RELEASE_NOTES.md](docs/RELEASE_NOTES.md) | Version-by-version notes |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

- Demo data must use neutral domains (tasks / articles / short links) — never real business data;
- Any change that turns `BLOCKED` / `NOT_RUN` into `PASS` is rejected;
- Any file read at runtime must be added to `package-data` with a packaging test.

## License

[MIT](LICENSE)
