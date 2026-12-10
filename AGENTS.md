# Working on c7s

c7s is a keyboard-driven terminal browser for Chthonios resources, built with Python 3.12+ and Textual. Resource lists and revisions use GET. Statement similarity uses a read-only POST. The rescore action updates scores across the selected Statement’s namespace.

## Code layout

- `src/c7s/main.py` handles CLI startup, Boot configuration, and local state.
- `src/c7s/api.py` contains the HTTP client and resource lookup logic.
- `src/c7s/ui.py` implements screens and keyboard navigation. `src/c7s/header.py` renders the context header and shortcuts.
- `src/c7s/ontology.py` maps vocabulary kinds to display rules. `src/c7s/templates.py` defines the context Statement index columns.
- `tests/` covers the browser and display rules.

## Development

From the repository root, run `uv run --locked c7s` to launch the browser and `uv run --locked pytest -q` to run the tests. See [README.md](README.md) for server configuration and keyboard shortcuts.

Edit package metadata in `pyproject.toml`. Setuptools generates `src/c7s.egg-info/` during builds. Leave that directory untracked.

## Publishing to PyPI

The distribution and CLI are both named `c7s`. Release `0.0.0` was published successfully. For subsequent releases, set a new version with `uv version`, run `uv run --locked pytest -q`, and build with `uv build --no-sources`.

For a manual upload, use a PyPI API token scoped to the existing `c7s` project. The first release succeeded by reading the full `pypi-` token at a hidden prompt in the maintainer’s local zsh session. A browser sign-in alone left uv without upload credentials. This subshell keeps the token out of chat and shell history and uploads only the artifacts for the current version.

```zsh
(
  release=$(uv version --short) || exit 1
  unset UV_PUBLISH_USERNAME UV_PUBLISH_PASSWORD
  read -rs 'UV_PUBLISH_TOKEN?Paste PyPI API token: ' || exit 1
  echo
  [[ $UV_PUBLISH_TOKEN == pypi-?* ]] || { echo 'Expected a token starting with pypi-'; exit 1; }
  export UV_PUBLISH_TOKEN
  uv publish "dist/c7s-${release}-py3-none-any.whl" "dist/c7s-${release}.tar.gz"
)
```

Verify the published command with `uvx --isolated --refresh-package c7s --from "c7s==$(uv version --short)" c7s --help`.
