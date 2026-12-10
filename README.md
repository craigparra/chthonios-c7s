# c7s

A full-screen, keyboard-driven resource browser for Chthonios. Open a namespace, filter by kind with `/`, and press Enter on a resource to inspect its YAML. The client talks directly to the IAC HTTP API.

## Run

Run the published package in a uv-managed environment with Python 3.12 or later:

```sh
uvx --python 3.12 c7s
```

To install in your own virtual environment:

```sh
uv venv --python 3.12
source .venv/bin/activate
uv pip install c7s
c7s
```

You can also use `python -m c7s` in that environment. On an interactive macOS, Linux, or WSL launch with uv available, c7s checks the usual Bash, Zsh, or Fish startup files for a c7s alias or function. If none is found, it offers to add an alias for `uv tool run c7s` and shows the destination file. The alias works from a new shell outside the virtual environment. Declining dismisses the offer for that shell. To run the copy in a particular virtual environment after installing the alias, use its `python -m c7s`.

The initial release is `0.0.0`. For future previews, use development versions such as `0.0.1.dev1` and `0.0.1.dev2`. Once available, `uvx --from 'c7s>=0.0.1.dev1,<=0.0.1' --refresh-package c7s c7s` follows that preview series through its final release.

From this checkout with Python 3.12+ and uv installed:

```sh
uv run --locked c7s
```

Launch directly into a namespace’s resource table with `uv run --locked c7s -n iac-system`. Without `-n`, c7s opens the Namespace table with `default` highlighted.

The default server is `http://localhost:8080/iac`, the IAC mount in deployment-all. Set the full IAC base URL for another deployment, including its mount path:

```sh
C7S_SERVER=https://chthonios.example.org/iac uv run --locked c7s
```

Use HTTPS for remote Basic authentication. c7s tries the request anonymously and prompts for a username and masked password on a Basic challenge. Credentials live in memory for that session. A forbidden response appears in the current view.

## Navigate

The header lists commands for the current view. The footer shows its path relative to the IAC base URL. Opening a row in `</kinds/Document>` shows its owning namespace, for example `</namespaces/default/Document/example>` for a global resource.

| Key | Action |
| --- | --- |
| :ns [namespace [kind]], Enter | Open the Namespace table, switch directly with `:ns foaf`, or filter that namespace’s resource list by kind with `:ns foaf Class`. The aliases `:namespace` and `:namespaces` also work. |
| :templates, Enter | Search supported kinds, rules, and columns with `/`. Press Enter on a kind to open its table in the current namespace. |
| :kind [namespace], Enter | Open a kind by name or server-defined alias, optionally in another namespace. Choose a version when the name matches multiple kinds. |
| j / k | Move down / up a table |
| u | Add or remove the highlighted namespace from favorites |
| 1 | Switch to the default namespace |
| 2–9 | Switch to a favorite namespace, keeping the resource kind when available |
| 0 | Toggle between the current view and the highlighted kind across all namespaces |
| ↑ / ↓, PgUp / PgDn | Move through the table or document |
| Enter | Open the selected row |
| `c` | List all children of the highlighted resource. Press Enter to inspect a child, `c` to browse its children, or Esc to return. |
| s | List similar Statements for the highlighted context Statement. Enter opens a result and Esc returns to the previous selection. |
| Shift+R | Rescore the highlighted Statement’s namespace. Click `[R] Rescore` in the Name column for the same action. Confirm with y or cancel with Esc. |
| b | Open the highlighted built-in Document in the system browser. Clicking its inline `[b] Browser` action does the same. |
| Esc | Return to the previous view with its selection and filter |
| / | Filter by kind in a generic mixed resource table, or by row text in ontology and single-kind tables. Enter keeps the filter and returns focus to the table. Esc inside the filter clears it. |
| r | Reload the current view |
| f | Switch between YAML and JSON |
| y | Copy the whole displayed document to the system clipboard |
| w | Toggle line wrapping |
| h | Browse retained revisions of the current resource |
| ? / q | Show shortcuts / quit |

The namespace table opens `/namespaces/{namespace}/-/resources`. Resources appear newest first with their kind, creation time in UTC, creator and age. Missing timestamps sort last. Press `0` on a resource to browse its exact kind and API version across namespaces, and press `0` again to return to your filtered table.

For example, type `:doc iac-system` to browse Documents in that namespace. Press `0` for Documents across the server. Enter opens the highlighted resource in its owning namespace. Ages use the server’s creation timestamp and show `—` when it is unavailable. Kinds come from the server’s ApiGroup, Aliases and CustomResourceDefinition resources in that namespace. Global kinds appear under `default`. When two visible kinds have the same name, their labels include the API version in parentheses. Lists, details and revisions use the selected API version throughout.

Use `:st context` or `:statements context` to open the `context.chthonios.org/v1` Statement table. Its Subject, Predicate, Object, Context, and bounded columns come from the resource’s index annotation. Missing or null indexes display as `—`. The similar action POSTs to the highlighted Statement’s `/similar` endpoint. The results use the same table layout.

### Ontology tables

Use `:templates`, then `/`, to find a kind by its qualified name (such as `owl:Class`), display rule, or column. Enter opens that exact kind in the current namespace. The catalog includes all 347 ontology kinds and the context Statement template, regardless of which kinds the server has installed.

A single-kind ontology table shows Term, Label, the columns below, and Description. Its heading identifies the envelope kind. For example, the term `foaf:Person` is an `owl:Class`, so its table shows **Subclass of**. An instance of `foaf:Person` uses Common.

| Rule | Additional columns |
|---|---|
| Common | — |
| Class | Subclass of |
| Property | Domain, Range |
| Concept | Scheme, Broader |
| Scheme | Top concepts |
| Ontology | Prefix, Version |
| Triple (RDF Statement) | Subject, Predicate, Object |
| Evidence | Basis, Source key |
| Assessment | Gate, Score |

Namespace and child lists made up entirely of ontology kinds show Term, Type, Label, and Description. Lists containing other resources use the generic layout. Relationships show the first value and a count such as `foaf:Agent +1`. Press Enter for the complete manifest. Labels and descriptions prefer English by default. Set `C7S_LANGUAGE` or `c7s.language` in the configuration file to select another language tag.

Clipboard access uses the local platform clipboard through pyperclip. A session without a supported clipboard provider shows an error in the status line.

## Configuration and storage

c7s uses alt-python Boot for startup, CDI autowiring, profile-aware configuration and logger creation. The lockfile uses the published Boot packages, so the sibling source checkouts are optional at runtime.

Create `~/.chthonios/c7s/application.yaml` to override the defaults:

```yaml
c7s:
  server: http://localhost:8080/iac
  timeout: 15
  page:
    size: 100
```

Timeout is in seconds. c7s follows the server’s continuation flag until the table is complete. Boot also accepts environment overrides such as `C7S_PAGE_SIZE`, and profile files such as `application-dev.yaml` with `PY_ACTIVE_PROFILES=dev`.

In the same directory, `preferences.json` stores line wrapping and up to eight additional favorite namespaces per server and `kind-cache.json` remembers the last selected kind per server and namespace. Manifests and credentials stay in memory.

## Test

```sh
uv run --locked pytest -q
```
