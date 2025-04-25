# Sample Ignore

Example Project (Please Ignore).

Generated using [this build](https://github.com/procter-gamble/de-cf-python-pod/tree/a46cf4e12170cb38e15b0342841ac9cbaf88bcfd)
 of de-cf-python-pod.

[![python](https://img.shields.io/badge/Python-3.10-3776AB?logo=Python&logoColor=white)](https://python.org/)
[![actions](https://github.com/procter-gamble/ds-cf-sample-ignore/workflows/P%26G%20Continuous%20Winning/badge.svg)](https://github.com/procter-gamble/ds-cf-sample-ignore/actions)
[![sonarqube](https://img.shields.io/badge/SonarQube-ds--cf--sample--ignore-4E9BCD?logo=SonarQube&labelColor=303030)](https://sonarqubeenterprise.pgcloud.com/sonarqube/dashboard?id=ds-cf-sample-ignore)
[![jira](https://img.shields.io/badge/Jira-DSCORE,ASA,CSE,APE,AFMD,MONITOR,GOVERNANCE,AIFCN,TPT,CODE-172B4D?logo=Jira)](https://jira-pg-ds.atlassian.net/browse/DSCORE,ASA,CSE,APE,AFMD,MONITOR,GOVERNANCE,AIFCN,TPT,CODE)
[![confluence](https://img.shields.io/badge/Confluence-HWR-172B4D?logo=Confluence)](https://jira-pg-ds.atlassian.net/wiki/spaces/HWR)
[![python-pod](https://img.shields.io/badge/created%20with-python--pod-AF1685)](https://github.com/procter-gamble/de-cf-python-pod)

## Quickstart Guide

### For lib Users

You can include this library in your requirements.txt file via:

```sh
git+ssh://git@github.com/procter-gamble/ds-cf-sample-ignore.git#egg=pg-ds-cf-sample-ignore
```

A specific version of the library can be installed as shown below:

```sh
git+ssh://git@github.com/procter-gamble/ds-cf-sample-ignore.git@v0.1.2#egg=pg-ds-cf-sample-ignore
```

Both options can be used to simply install this library in your environment
(created with tool like `conda` or `venv`):

```sh
pip install --upgrade pip
pip install git+ssh://git@github.com/procter-gamble/ds-cf-sample-ignore.git#egg=pg-ds-cf-sample-ignore
pip install git+ssh://git@github.com/procter-gamble/ds-cf-sample-ignore.git@v0.1.2#egg=pg-ds-cf-sample-ignore
```

### For Developers

You need to create a Python virtual environment for this project. We recommend you install and use
[Miniforge](https://github.com/conda-forge/miniforge). Once installed, create the environment:

```sh
conda create -y --name=sample-ignore python=3.10
```

activate it:

```sh
conda activate sample-ignore
```

upgrade your pip installation:

```sh
pip install --upgrade pip
```

Finally, install the project in "development mode" (note, you must be in the project's toplevel directory
for issuing this command):

```sh
pip install -e ".[devel]"
```

The command above works on Windows, macOS and Linux.

#### Running tests

Decorate long-running tests with `pytest.mark.slow` so they will be excluded from the default run.
To run tests execute:

```sh
python test/run_pytest_cov.py
```

Add `--include-slow` flag to the command when it's necessary to run both long- and short-running tests.

CI/CD pipeline will also filter out decorated long-running tests. If necessary add a label
`include-slow` to your pull request in GitHub. Adding a label will trigger the pipeline with all the
tests.

#### Generating the documentation

The documentation can be generated with [MkDocs](https://www.mkdocs.org) based on docstrings and
static content provided by developers. `flake8` rules enforce presence of docstrings in relevant
places, but it's your responsibility to fill them with valuable content.

To generate documentation page, go to
`ds-cf-sample-ignore/docs/`
subdirectory and execute:

```bash
mkdocs build
```

The fresh version of documentation will be generated in
`ds-cf-sample-ignore/docs/site/`.
Open `ds-cf-sample-ignore/docs/site/index.html` with your browser to view it.

> **Note:** More information about MkDocs configuration and documentation structure in [MkDocs introduction](docs/docs/index.md).
You can also check [MkDocs official documentation](https://www.mkdocs.org/) and how
[MkDocs is being used in dnalib.](https://github.com/procter-gamble/de-cf-dnalib/blob/master/CONTRIBUTING.md#documentation)

#### Linting Markdown files

To make sure that our Markdown files are formatted correctly we apply Markdown linter to the CI
pipeline. The configuration file `.markdownlint.yml` is located in `/.github/workflows/config/` and
it's used by CI step and local linter.

The process of how to use Markdown linter locally is described in
[Python Pod documentation for contributors][1] and done similarly.

[1]: https://github.com/procter-gamble/de-cf-python-pod/blob/a46cf4e12170cb38e15b0342841ac9cbaf88bcfd/CONTRIBUTING.md#linting-markdown-files

#### Linting Code files

[Ruff](https://docs.astral.sh/ruff/) is a powerful linter and formatter designed
for code and import statements. Its rules can be customized within the `pyproject.toml`
configuration to align with the project's specific requirements.
Developers using Visual Studio Code can integrate Ruff seamlessly by installing the
[Ruff extension](https://marketplace.visualstudio.com/items?itemName=charliermarsh.ruff).
However, it is important to note that the extension may utilize a specific version of Ruff,
which could differ from the version configured for the project.

### Usage of UV Package Manager

The [UV](https://docs.astral.sh/uv/) package manager is a tool designed to
simplify dependency management, testing, and code quality checks in Python projects.
You can install it in your venv using the following commands:

```bash
uv pip install git+ssh://git@github.com/procter-gamble/ds-cf-sample-ignore.git#egg=pg-ds-cf-sample-ignore
uv pip install git+ssh://git@github.com/procter-gamble/ds-cf-sample-ignore.git@v0.1.2#egg=pg-ds-cf-sample-ignore
```

Synchronize all dependencies, including extras and development requirements, with:

```bash
uv sync --all-extras --dev
```

This command generates a `uv.lock` file, creates a `.venv` virtual environment, and installs all dependencies.
If `uv.lock` file has been already created use --frozen to prevent updates to the `uv.lock` file:

```bash
uv sync --all-extras --dev --frozen
```

Run all tests, including slow ones, in a frozen environment:

```bash
uv run --frozen test/run_pytest_cov.py --include-slow
```

Build documentation using MkDocs from the `./docs` directory:

```bash
uv run --frozen mkdocs build
```

Check code quality with Ruff:

```bash
uv run --frozen ruff check ./src
uv run --frozen ruff format --check ./src
```

> **Note:** This repository uses dynamic dependencies in `requirements.txt` and `requirements-devel.txt`.
Add new packages manually to these files, as the `uv add` command is not supported.
