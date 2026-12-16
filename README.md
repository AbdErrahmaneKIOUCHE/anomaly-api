# anomaly-api

[![CI/CD](https://github.com/AbdErrahmaneKIOUCHE/anomaly-api/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/AbdErrahmaneKIOUCHE/anomaly-api/actions/workflows/ci-cd.yml)
[![CodeQL](https://github.com/AbdErrahmaneKIOUCHE/anomaly-api/actions/workflows/codeql.yml/badge.svg)](https://github.com/AbdErrahmaneKIOUCHE/anomaly-api/actions/workflows/codeql.yml)
[![Docs](https://img.shields.io/badge/docs-GitHub%20Pages-0969da)](https://abderrahmanekiouche.github.io/anomaly-api/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

A small HTTP service that detects outliers in numeric series, and the vehicle for a
**production-grade CI/CD pipeline** built on GitHub Actions: quality gates, multi-version
testing, container build and scanning, a real Kubernetes deployment test, signed artifacts
and gated releases.

The application is deliberately small so that the pipeline is the interesting part.

---

## The pipeline

```mermaid
flowchart LR
    subgraph verify["Every PR and push"]
        lint["Lint & type-check<br/>ruff · mypy --strict<br/>actionlint · zizmor"]
        test["Tests ×3<br/>Python 3.12 / 3.13 / 3.14<br/>coverage gate 90 %"]
        audit["Dependency audit<br/>pip-audit"]
        build["Build image once<br/>smoke test · Grype scan"]
        e2e["Deploy to kind<br/>Kubernetes e2e"]
        lint --> build
        test --> build
        build --> e2e
    end

    subgraph deliver["Push to main / tag only"]
        publish["Publish to GHCR<br/>SLSA provenance · SBOM"]
        docs["GitHub Pages<br/>API docs · coverage"]
        release["GitHub Release<br/>notes · SBOM"]
    end

    e2e --> publish
    audit --> publish
    publish -- main --> docs
    publish -- "tag vX.Y.Z<br/>(approval)" --> release
```

One workflow ([`ci-cd.yml`](.github/workflows/ci-cd.yml)) behaves differently depending on
what triggered it:

| Trigger | What happens | Environment |
|---|---|---|
| Pull request | Verify only: nothing is published, nothing is deployed | — |
| Push to `main` | Verify, then publish `:edge` and `:sha-xxxxxxx` images and the docs site | `staging` |
| Tag `vX.Y.Z` | Verify, then publish `:X.Y.Z`, `:X.Y`, `:latest` and create a GitHub Release | `production` (manual approval) |

### Stages

| Job | What it does | Why |
|---|---|---|
| **Lint & type-check** | `ruff format --check`, `ruff check` (incl. bandit security rules), `mypy --strict`, `actionlint` and `zizmor` on the workflows themselves. On a tag, checks the tag matches `pyproject.toml`. | Cheapest checks first: fail in seconds, not minutes. The pipeline is code too, so it is linted and audited like code. |
| **Test** (matrix) | Unit, API and property-based tests (Hypothesis) on three Python versions, branch coverage gate at 90 %, warnings treated as errors. Coverage summary in the job page. | Catches version-specific breakage; property tests check invariants on inputs nobody thought of. |
| **Dependency audit** | `pip-audit` against the locked runtime dependencies. | Known CVEs in third-party code are caught before they ship. |
| **Build, smoke-test & scan** | Multi-stage Docker build (layer cache in the Actions cache), run the container with a read-only filesystem, black-box smoke test, Grype scan failing on fixable HIGH/CRITICAL, results in the Security tab. | Tests the *artifact*, not just the source. The image is exported and handed to the next jobs. |
| **Deploy to Kubernetes (kind)** | Spins up a throwaway cluster, deploys [`k8s/`](k8s) with kustomize, waits for the rollout, runs the e2e test through the Service. | Proves the manifests, probes and security context actually work before anything is released. |
| **Publish** | Pushes *the same image* that was tested to GHCR, signs SLSA build provenance with GitHub's OIDC identity, generates an SPDX SBOM. | Build once, promote the same bytes. Anyone can verify where an image came from. |
| **Docs** | Builds the API reference (from the OpenAPI schema in code) and the coverage report, deploys them to GitHub Pages. | Continuous deployment of a real, visible target. |
| **Release** | GitHub Release with generated notes, pull and verify instructions, the SBOM attached. | Releases are reproducible, documented and auditable. |

A second workflow, [`codeql.yml`](.github/workflows/codeql.yml), runs GitHub CodeQL (SAST) on
the Python code **and** on the workflow files, on every PR and weekly.

### Engineering practices on display

- **Build once, deploy many**: the image is built a single time; the smoke test, the Kubernetes
  test and the registry all receive that exact artifact. `GET /version` returns the commit the
  image was built from, and the tests check it, so the pipeline proves it deployed the right build.
- **Fast feedback**: independent jobs run in parallel; a new push to a PR cancels the obsolete run;
  `fail-fast: false` on the matrix so one failing version does not hide the others.
- **Least privilege**: the workflow token is read-only by default; each job requests only the
  permissions it needs (`packages: write` only to publish, `pages: write` only to deploy docs);
  checkout never persists credentials.
- **Supply-chain security**: every third-party action is pinned to a full commit SHA, base images
  are pinned by digest, Python dependencies are locked (`uv.lock`, `--locked` everywhere), and
  Dependabot updates all three with a 7-day cooldown. Published images carry signed provenance
  and an SBOM.
- **Reproducibility**: the `Makefile` runs the same commands as CI (`make check`, `make smoke`,
  `make e2e`), and a composite action ([`setup-python-env`](.github/actions/setup-python-env))
  keeps the setup identical across jobs.
- **Hardened runtime**: non-root user, read-only root filesystem, all Linux capabilities dropped,
  seccomp `RuntimeDefault`, no service-account token, resource requests and limits, readiness
  and liveness probes, zero-downtime rolling updates (`maxUnavailable: 0`).
- **Shift left**: [pre-commit](.pre-commit-config.yaml) hooks run the formatter, the linter and a
  private-key detector before each commit.

---

## The service

```bash
curl -s -X POST https://<host>/v1/anomalies \
  -H 'content-type: application/json' \
  -d '{"values": [10, 11, 9, 10, 12, 10, 11, 95, 10, 9], "method": "mad"}'
```

```json
{"method":"mad","threshold":3.5,"count":1,"anomalies":[{"index":7,"value":95.0,"score":57.3325}]}
```

| Endpoint | Description |
|---|---|
| `POST /v1/anomalies` | `method`: `zscore` (mean / standard deviation) or `mad` (robust modified z-score, default). Optional `threshold`. |
| `GET /health` | Liveness and readiness probe. |
| `GET /version` | Package version and the commit the image was built from. |

Full reference: <https://abderrahmanekiouche.github.io/anomaly-api/api.html>

---

## Working locally

Requirements: [uv](https://docs.astral.sh/uv/), Docker; [kind](https://kind.sigs.k8s.io/) and
`kubectl` for `make e2e`.

```bash
make install   # locked dependencies
make check     # lint + type-check + tests + audit, as in CI
make smoke     # build the image, run it, smoke-test it
make e2e       # deploy to a local kind cluster and test it
make help      # everything else
```

## Cutting a release

```bash
# bump the version in pyproject.toml, merge to main, then:
git tag v1.1.0
git push origin v1.1.0
```

The pipeline refuses a tag that does not match the version in `pyproject.toml`, waits for approval
on the `production` environment, then publishes and creates the release.

## Verifying a published image

```bash
gh attestation verify oci://ghcr.io/abderrahmanekiouche/anomaly-api:latest \
  --repo AbdErrahmaneKIOUCHE/anomaly-api
```

## Repository settings that complete the setup

These live in the GitHub settings rather than in code:

- **Branch protection on `main`**: require a pull request and the status checks
  *Lint & type-check*, *Test*, *Dependency audit*, *Build, smoke-test & scan image* and
  *Deploy to Kubernetes (kind) & e2e*.
- **Environment `production`**: add yourself as a required reviewer, and restrict it to tags `v*`.
- **Pages**: source set to *GitHub Actions*.

## License

[MIT](LICENSE)
