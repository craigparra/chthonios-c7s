"""Client access to the Chthonios IAC resource API."""

import re
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from .templates import STATEMENT


CORE = "iac.chthonios.org/v1"
GLOBAL_TYPES = {
    (CORE, name) for name in (
        "Namespace", "ApiGroup", "Aliases", "ResourceSchema",
        "ResourceIndexPolicy", "CustomResourceDefinition",
    )
} | {("rbac.chthonios.org/v1", name) for name in ("User", "Group")}


class ApiError(Exception):
    pass


class LoginRequired(ApiError):
    pass


def resource_path(*parts):
    if any(not part or part in (".", "..") for part in parts):
        raise ApiError("Invalid resource path")
    return "/".join(quote(part, safe="") for part in parts)


@dataclass(frozen=True)
class Kind:
    version: str
    name: str
    global_scope: bool

    aliases: tuple[str, ...] = ()

    def path(self, namespace, *suffix):
        parts = ["kinds", self.name] if namespace is None else ["namespaces", namespace, self.name]
        return resource_path(*parts, *suffix)


def core_kind(name):
    return Kind(CORE, name, True)


class ResourceClient:
    def __init__(self):
        self.config = None
        self.logger_factory = None
        self.http = None

    def connect(self, transport=None):
        url = httpx.URL(self.config.get("c7s.server"))
        if url.scheme not in ("http", "https") or not url.host or url.userinfo or url.query or url.fragment:
            raise ValueError("c7s.server must be an HTTP(S) API URL without credentials, query or fragment")
        self.page_size = int(self.config.get("c7s.page.size", 100))
        if self.page_size < 1:
            raise ValueError("c7s.page.size must be positive")
        self.http = httpx.AsyncClient(
            base_url=url, timeout=float(self.config.get("c7s.timeout", 15)),
            headers={"Accept": "application/json"}, transport=transport,
        )
        self.log = self.logger_factory.get_logger("c7s.api")

    async def get(self, path, version=None, **params):
        document = await self._request("GET", path, version, params)
        if not isinstance(document, dict):
            raise ApiError("Expected a Chthonios resource object")
        return document

    async def _request(self, method, path, version, params):
        if version is not None:
            params["apiVersion"] = version
        try:
            response = await self.http.request(method, path, params=params, json={} if method == "POST" else None)
        except httpx.RequestError as error:
            raise ApiError(f"Connection failed: {error}") from error
        self.log.debug(f"IAC {method}", {"status": response.status_code})
        if response.status_code == 401:
            challenges = response.headers.get("www-authenticate", "")
            if not challenges or re.search(r"(?:^|,)\s*Basic(?:\s|,|$)", challenges, re.I):
                raise LoginRequired("Basic authentication required")
        if not response.is_success:
            detail = ""
            if method == "POST":
                try:
                    message = response.json()
                except ValueError:
                    message = response.text
                if isinstance(message, str) and message.strip():
                    detail = f" · {message.strip()[:300]}"
            raise ApiError(f"HTTP {response.status_code} {response.reason_phrase} · {path}{detail}")
        try:
            return response.json()
        except ValueError as error:
            raise ApiError("Expected JSON from the IAC API. Check the configured server path.") from error

    async def rescore_statement(self, namespace, name, kind):
        result = await self._request("POST", kind.path(namespace, name, "rescore"), kind.version, {})
        if not isinstance(result, dict) or "rescored" not in result:
            raise ApiError("Rescore response did not include a count")
        return result

    async def statement_results(self, path, namespace):
        version, kind = STATEMENT
        async def page(offset):
            data = await self._request("POST", path, version, {"offset": offset, "limit": self.page_size})
            if isinstance(data, list):
                return {"spec": {"items": data}}
            if isinstance(data, dict) and isinstance(data.get("candidates"), list):
                items = []
                seen = set()
                for candidate in data["candidates"]:
                    ref = candidate["statement"]
                    scope = ref.get("namespace") or namespace
                    if (ref.get("apiVersion"), ref.get("kind")) != STATEMENT:
                        raise ApiError("Expected a Statement candidate")
                    key = (scope, ref["name"])
                    if key not in seen:
                        seen.add(key)
                        items.append(await self.get(resource_path("namespaces", scope, kind, ref["name"]), version))
                return {"spec": {"items": items}}
            if not isinstance(data, dict):
                raise ApiError("Expected a Statement result list")
            return data

        items = await self._pages(path, page)
        if any((item.get("apiVersion"), item.get("kind")) != STATEMENT for item in items):
            raise ApiError("Expected context.chthonios.org/v1 Statements")
        return items

    async def items(self, kind, namespace, *suffix):
        return await self.list_items(kind.path(namespace, *suffix), kind.version)

    async def namespace_resources(self, namespace):
        return await self.list_items(resource_path("namespaces", namespace, "-", "resources"))

    async def list_items(self, path, version=None):
        async def page(offset):
            return await self.get(path, version, offset=offset, limit=self.page_size)
        return await self._pages(path, page, aggregate=version is None)

    async def _pages(self, path, fetch_page, aggregate=False):
        rows = []
        offset = 0
        while True:
            page = await fetch_page(offset)
            items = (page.get("spec") or {}).get("items")
            if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
                raise ApiError(f"Expected a ResourceList with spec.items at {path}")
            rows.extend(items)
            meta = page.get("metadata") or {}
            # The Java aggregate copies the source page size but drops its total,
            # offset and continuation flag. Size counts rows before list transforms.
            if aggregate and meta.get("count") == 0 and meta.get("size", 0) > 0:
                offset += meta["size"]
                continue
            if not meta.get("continue"):
                return rows
            if not items or meta.get("offset", offset) != offset:
                raise ApiError("Server returned a non-advancing resource page")
            offset += len(items)

    async def namespaces(self):
        items = await self.items(core_kind("Namespace"), "default")
        by_name = {item["metadata"]["name"]: item for item in items}
        default = by_name.pop("default", {"metadata": {"name": "default"}})
        return [default, *(by_name[name] for name in sorted(by_name, key=str.casefold))]

    async def catalog(self, namespace):
        scopes = {}
        aliases = {}
        for alias in await self.items(core_kind("Aliases"), "default"):
            spec = alias["spec"]
            key = (spec["apiVersion"], spec["kind"])
            # The bundled aliases for the RBAC built-ins advertise the IAC version.
            # Their controllers and ApiGroup use rbac.chthonios.org/v1.
            if key[0] == CORE and key[1] in {"Role", "RoleBinding", "User", "Group"}:
                key = ("rbac.chthonios.org/v1", key[1])
            aliases[key] = tuple(spec.get("names") or ())
            scopes[key] = key in GLOBAL_TYPES
        for group in await self.items(core_kind("ApiGroup"), "default"):
            for version in group["spec"]["versions"]:
                api = f'{group["metadata"]["name"]}/{version["path"]}'
                for resource in version["resources"]:
                    key = (api, resource["kind"])
                    scopes[key] = key in GLOBAL_TYPES
        for crd in await self.items(core_kind("CustomResourceDefinition"), "default"):
            spec = crd["spec"]
            key = (spec["apiVersion"], spec["kind"])
            scopes[key] = spec.get("global", False)
            aliases[key] = (*aliases.get(key, ()), *(spec.get("aliases") or ()))
        return sorted(
            (Kind(api, name, global_scope, aliases.get((api, name), ())) for (api, name), global_scope in scopes.items()
             if namespace in (None, "default") or not global_scope),
            key=lambda kind: (kind.name.casefold(), kind.version),
        )
