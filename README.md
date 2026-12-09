# c7s

A full-screen, keyboard-driven resource browser for Chthonios. Open a namespace, filter by kind with `/`, and press Enter on a resource to inspect its YAML. The client talks directly to the IAC HTTP API and uses GET requests throughout.

## Run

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
| :ns or :namespaces, Enter | Open the Namespace table |
| :kind [namespace], Enter | Open a kind by name or server-defined alias, optionally in another namespace. Choose a version when the name matches multiple kinds. |
| j / k | Move down / up a table |
| u | Add or remove the highlighted namespace from favorites |
| 1 | Switch to the default namespace |
| 2–9 | Switch to a favorite namespace, keeping the resource kind when available |
| 0 | Toggle between the current view and the highlighted kind across all namespaces |
| ↑ / ↓, PgUp / PgDn | Move through the table or document |
| Enter | Open the selected row |
| b | Open the highlighted built-in Document in the system browser. Clicking its inline `[b] Browser` action does the same. |
| Esc | Return to the previous view with its selection and filter |
| / | Filter by kind in a mixed resource table, or by row text in other tables. Enter keeps the filter and returns focus to the table. Esc inside the filter clears it. |
| r | Reload the current view |
| f | Switch between YAML and JSON |
| y | Copy the whole displayed document to the system clipboard |
| w | Toggle line wrapping |
| h | Browse retained revisions of the current resource |
| ? / q | Show shortcuts / quit |

The namespace table opens `/namespaces/{namespace}/-/resources`. Resources appear newest first with their kind, creation time in UTC, creator and age. Missing timestamps sort last. Press `0` on a resource to browse its exact kind and API version across namespaces, and press `0` again to return to your filtered table.

For example, type `:doc iac-system` to browse Documents in that namespace. Press `0` for Documents across the server. Enter opens the highlighted resource in its owning namespace. Ages use the server’s creation timestamp and show `—` when it is unavailable. Kinds come from the server’s ApiGroup, Aliases and CustomResourceDefinition resources in that namespace. Global kinds appear under `default`. When two visible kinds have the same name, their labels include the API version in parentheses. Lists, details and revisions use the selected API version throughout.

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
