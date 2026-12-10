import asyncio
import json

import httpx
import yaml
from textual.widgets import DataTable, Input, Static, TextArea

from c7s.api import CORE
from c7s.main import context
from c7s.ui import Browser, Login


def resource(name, kind, spec=None, version=CORE):
    return {"metadata": {"name": name}, "apiVersion": version, "kind": kind, "spec": spec or {}}


def test_drill_down(tmp_path, monkeypatch):
    copied = []
    monkeypatch.setattr("pyperclip.copy", copied.append)
    calls = []
    versions = ["one.test/v1", "two.test/v1"]
    document = resource("sample", "Widget", {"value": "[red]literal[/]"}, versions[1])
    document["metadata"]["annotations"] = {"iac.chthonios.org/created-at": 1000, "iac.chthonios.org/created-by": "operator"}
    revision = dict(document, metadata={"name": "sample", "annotations": {"iac.chthonios.org/revision": 2}})

    def respond(request):
        assert request.method == "GET"
        calls.append(request)
        if request.headers.get("authorization") != "Basic dTpw":
            return httpx.Response(401, headers={"WWW-Authenticate": 'Bearer, Basic realm="test"'})
        path = request.url.path.removeprefix("/iac/namespaces/")
        data = {
            "default/Namespace": [resource("alpha", "Namespace"), resource("beta", "Namespace")],
            "default/ApiGroup": [resource("one.test", "ApiGroup", {
                "versions": [{"path": "v1", "resources": [{"kind": "Widget"}, {"kind": "Solo"}]}]})],
            "default/Aliases": [resource("widget", "Aliases", {"apiVersion": versions[0], "kind": "Widget"})],
            "default/CustomResourceDefinition": [
                resource(str(i), "CustomResourceDefinition", {"apiVersion": v, "kind": "Widget"})
                for i, v in enumerate(versions)
            ] + [resource("global", "CustomResourceDefinition", {"apiVersion": versions[0], "kind": "Global", "global": True})],
            "alpha/-/resources": [resource("two", "Solo"), resource("sample", "Widget", version=versions[0]), document],
            "alpha/Widget": [document],
            "alpha/Widget/sample/-/revisions": [revision],
        }
        if path.startswith("alpha/Widget"):
            assert request.url.params["apiVersion"] == versions[1]
        if path == "alpha/Widget/sample":
            return httpx.Response(200, json=document)
        if path == "alpha/-/resources":
            assert "apiVersion" not in request.url.params
        if request.url.path == "/iac/kinds/Widget":
            assert request.url.params["apiVersion"] == versions[1]
            return httpx.Response(200, json={"spec": {"items": [document]}})
        items = data[path]
        offset = int(request.url.params["offset"])
        meta = {"offset": offset, "continue": offset + 1 < len(items)}
        if path == "alpha/-/resources":
            meta = {"offset": 0, "count": 0, "size": len(items[offset:offset+1]), "continue": False}
        return httpx.Response(200, json={
            "kind": "ResourceList", "metadata": meta,
            "spec": {"items": items[offset:offset + 1]},
        })

    async def run():
        ctx = context(tmp_path)
        client = ctx.get("resource_client")
        client.connect(httpx.MockTransport(respond))
        app = Browser(client, ctx.get("local_state"))
        async with app.run_test(size=(100, 32)) as pilot:
            await pilot.pause()
            assert isinstance(app.screen, Login)
            await pilot.press("u", "enter", "x", "enter")
            await pilot.pause()
            assert isinstance(app.screen, Login)
            await pilot.press("u", "enter", "p", "enter")
            await pilot.pause()
            assert app.screen.visible_entries[0].value == "default"
            assert app.screen.query_one(".route", Static).content == "</namespaces/default/Namespace>"
            await pilot.press("down", "enter")
            await pilot.pause()
            assert [e.cells[2] for e in app.screen.entries] == [
                "Widget (two.test/v1)", "Solo", "Widget (one.test/v1)",
            ]
            assert app.screen.entries[0].cells[4:6] == ("1970-01-01 00:00:01", "operator")
            await pilot.press("slash", "t", "w", "o", "enter", "0")
            await pilot.pause()
            assert app.screen.heading == "Widget (two.test/v1) (all)"
            assert app.screen.query_one(".route", Static).content == "</kinds/Widget>"
            await pilot.press("0")
            await pilot.pause()
            assert app.screen.heading == "Resources (alpha)"
            assert app.screen.query_one(".route", Static).content == "</namespaces/alpha/-/resources>"
            assert len(app.screen.visible_entries) == 1
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            assert yaml.safe_load(app.screen.query_one(TextArea).text) == document
            await pilot.press("f", "y")
            await pilot.pause()
            assert json.loads(copied[0]) == document
            await pilot.press("h", "enter")
            await pilot.pause()
            assert yaml.safe_load(app.screen.query_one(TextArea).text) == revision
            await pilot.press("escape", "escape", "escape")
            await pilot.pause()
            assert app.screen.query_one(Input).value == "two"
            assert app.screen.query_one(DataTable).row_count == 1
            await pilot.press("escape")
            assert app.screen.query_one(DataTable).cursor_row == 1
        assert client.http.is_closed

    asyncio.run(run())
    assert not calls[0].headers.get("authorization")


def test_cancel_retry_and_forbidden(tmp_path):
    def respond(request):
        return httpx.Response(403 if "authorization" in request.headers else 401)

    async def run():
        ctx = context(tmp_path)
        client = ctx.get("resource_client")
        client.connect(httpx.MockTransport(respond))
        async with Browser(client, ctx.get("local_state")).run_test() as pilot:
            await pilot.press("escape")
            await pilot.pause()
            assert "cancelled" in str(pilot.app.screen.query_one(".status", Static).content)
            await pilot.press("r", "u", "enter", "p", "enter")
            await pilot.pause()
            assert "403" in str(pilot.app.screen.query_one(".status", Static).content)
    asyncio.run(run())


def test_empty_namespace_and_refresh(tmp_path, monkeypatch):
    monkeypatch.setenv("PY_ACTIVE_PROFILES", "test")
    (tmp_path / "application-test.yaml").write_text(
        "c7s:\n  server: https://example.test/custom/iac\n  page:\n    size: 7\n"
    )
    requests = []

    def respond(request):
        requests.append(request)
        if len(requests) == 1:
            raise httpx.ConnectError("Server offline", request=request)
        assert request.url.path == "/custom/iac/namespaces/default/Namespace"
        assert request.url.params["limit"] == "7"
        return httpx.Response(200, json={"metadata": {"continue": False}, "spec": {"items": []}})

    async def run():
        ctx = context(tmp_path)
        client = ctx.get("resource_client")
        client.connect(httpx.MockTransport(respond))
        async with Browser(client, ctx.get("local_state")).run_test() as pilot:
            await pilot.pause()
            assert "offline" in str(pilot.app.screen.query_one(".status", Static).content)
            await pilot.press("r")
            await pilot.pause()
            assert [entry.value for entry in pilot.app.screen.entries] == ["default"]
    asyncio.run(run())


def test_namespace_commands_and_all_scope(tmp_path, monkeypatch):
    monkeypatch.setattr("c7s.header.time", lambda: 100000)
    requested = []

    def respond(request):
        path = request.url.path.removeprefix("/iac/")
        requested.append(path)
        version = "example.test/v1"
        item = resource("same", "Widget", version=version)
        item["metadata"].update(namespace="alpha", annotations={"iac.chthonios.org/created-at": 99000000})
        other = dict(item, metadata=dict(item["metadata"], namespace="beta"))
        global_item = dict(item, metadata=dict(item["metadata"], namespace="", name="root"))
        if path == "namespaces/default/Widget/root":
            return httpx.Response(200, json=global_item)
        if path.endswith("/Widget/same"):
            assert request.url.params["apiVersion"] == version
            return httpx.Response(200, json=other)
        data = {
            "namespaces/default/Namespace": [resource("alpha", "Namespace")],
            "namespaces/default/Aliases": [resource("w", "Aliases", {
                "kind": "Widget", "apiVersion": version, "names": ["wdg"]})],
            "namespaces/default/ApiGroup": [],
            "namespaces/default/CustomResourceDefinition": [],
            "namespaces/default/-/resources": [],
            "namespaces/alpha/-/resources": [item, resource("wid", "Other")],
            "namespaces/alpha/Widget": [item],
            "kinds/Widget": [item, other, global_item],
        }
        return httpx.Response(200, json={"spec": {"items": data[path]}})

    async def run():
        ctx = context(tmp_path)
        client = ctx.get("resource_client")
        state = ctx.get("local_state")
        client.connect(httpx.MockTransport(respond))
        app = Browser(client, state, namespace="alpha")
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            assert app.screen.heading == "Resources (alpha)"
            assert app.screen.query_one(".route", Static).content == "</namespaces/alpha/-/resources>"
            await pilot.press("colon", *"namespaces", "enter")
            await pilot.pause()
            assert app.screen.columns == ("Namespace", "Name", "Age")
            await pilot.press("j", "u")
            assert app.favorites == ["alpha"]
            assert app.namespace_shortcuts == ["default", "alpha"]
            commands = app.screen.query_one(".commands", Static)
            assert abs(commands.region.x * 2 + commands.size.width - app.size.width) <= 1
            assert commands.render_line(0).text.startswith("<0> all")
            assert commands.render_line(1).text.startswith("<1> default")
            assert commands.render_line(2).text.startswith("<2> alpha")
            await pilot.press("1")
            await pilot.pause()
            assert app.screen.route == "namespaces/default/-/resources"
            await pilot.press("colon", *"ns", "space", *"alpha", "enter")
            await pilot.pause()
            assert app.screen.route == "namespaces/alpha/-/resources"
            assert requested[-1] == app.screen.route
            await pilot.press("colon", *"ns", "space", *"alpha", "space", *"wid", "enter")
            await pilot.pause()
            assert app.screen.route == "namespaces/alpha/-/resources"
            assert app.screen.kind_row is None
            assert app.screen.query_one("#filter", Input).value == "wid"
            assert [e.cells[2] for e in app.screen.visible_entries] == ["Widget"]
            await pilot.press("colon", *"wdg", "space", *"alpha", "enter")
            await pilot.pause()
            assert app.screen.entries[0].cells[:5] == ("alpha", "same", "Widget", "16m", "1970-01-02 03:30:00")
            await pilot.press("0")
            await pilot.pause()
            assert [row.value[:2] for row in app.screen.entries] == [("alpha", "same"), ("beta", "same"), ("default", "root")]
            await pilot.press("j", "enter")
            await pilot.pause()
            assert yaml.safe_load(app.screen.query_one(TextArea).text)["metadata"]["namespace"] == "beta"
            assert app.screen.query_one(".route", Static).content == "</namespaces/beta/Widget/same>"
            await pilot.press("escape", "j", "enter")
            await pilot.pause()
            assert app.screen.query_one(".route", Static).content == "</namespaces/default/Widget/root>"
            await pilot.press("2")
            await pilot.pause()
            assert app.screen.heading == "Widget (alpha)"
            assert requested[-1] == "namespaces/alpha/Widget"
            assert "namespaces/beta/Widget/same" in requested
            assert state.read("preferences.json")["favorites"][app.server] == ["alpha"]
    asyncio.run(run())


def test_composited_header_on_resize(tmp_path, monkeypatch):
    from c7s.header import LOGO

    monkeypatch.delenv("NO_COLOR", raising=False)

    async def run():
        ctx = context(tmp_path)
        client = ctx.get("resource_client")
        client.connect(httpx.MockTransport(lambda _: httpx.Response(200, json={"spec": {"items": []}})))
        app = Browser(client, ctx.get("local_state"))
        async with app.run_test(size=(140, 24)) as pilot:
            for width in (140, 60, 80, 112):
                await pilot.resize_terminal(width, 24)
                await pilot.pause()
                await pilot.hover(".commands", offset=(1, 1))
                lines = app.screen._compositor.render_strips()
                logo = app.screen.query_one(".logo").region
                for y, expected in enumerate(LOGO.splitlines()):
                    assert lines[logo.y + y].text[logo.x:logo.right].rstrip() == expected.rstrip()
                header = "\n".join(line.text for line in lines[:logo.bottom])
                for label in ("Server", str(client.http.base_url), "Namespace", "User"):
                    assert label in header
                cells = {segment.text.strip(): segment.style for line in lines for segment in line
                         if segment.style and "shortcut" in segment.style.meta}
                for label, color in (("<0>", "#ff1493"), ("<1>", "#ff1493"), ("</>", "#559fff"),
                                     ("Filter", "#b0b0b0"), ("all", "#b0b0b0")):
                    assert cells[label].color.name == color
                    assert not cells[label].underline
            await pilot.click(".commands", offset=(1, 1))
            await pilot.pause()
            assert app.screen.route == "namespaces/default/-/resources"

    asyncio.run(run())


def test_document_row_browser_and_unique_columns(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open_new_tab", lambda url: opened.append(url) or True)
    monkeypatch.setenv("C7S_SERVER", "https://example.test/prefix/iac")
    documents = [
        resource("report #1.html", "Document"),
        resource("foreign", "Document", version="other.test/v1"),
        resource("other", "ApiGroup"),
    ]

    async def run():
        ctx = context(tmp_path)
        client = ctx.get("resource_client")
        client.connect(httpx.MockTransport(lambda _: httpx.Response(200, json={"spec": {"items": documents}})))
        app = Browser(client, ctx.get("local_state"), namespace="default")
        async with app.run_test(size=(150, 32)) as pilot:
            await pilot.pause()
            table = app.screen.query_one(DataTable)
            assert [column.label.plain for column in table.ordered_columns] == list(app.screen.columns)
            await pilot.press("b", "j", "b", "j", "b")
            await pilot.pause()
            expected = "https://example.test/prefix/iac/documents/default/report%20%231.html"
            assert opened == [expected]
            for y, line in enumerate(app.screen._compositor.render_strips()):
                if "[b] Browser" in line.text:
                    await pilot.click(offset=(line.text.index("[b] Browser"), y))
                    break
            await pilot.pause()
            assert opened == [expected, expected]
            assert app.screen.query_one(DataTable) is table
            await pilot.press("r")
            await pilot.pause()
            assert len(table.ordered_columns) == len(app.screen.columns)

    asyncio.run(run())


def test_child_navigation_branch(tmp_path):
    parent = resource("selected", "Folder", version="folders.test/v2")
    child = resource("notes", "Document")
    root = "namespaces/alpha/-/resources"
    children = "namespaces/alpha/Folder/selected/-/resources"
    detail = "namespaces/alpha/Document/notes"

    def respond(request):
        path = request.url.path.removeprefix("/iac/")
        if path == detail:
            assert request.url.params["apiVersion"] == CORE
            return httpx.Response(200, json=child)
        pages = {
            root: [resource("first", "Folder"), parent],
            children: [child, resource("event", "Event")],
            detail + "/-/resources": [],
        }
        if path == children:
            assert request.url.params["apiVersion"] == parent["apiVersion"]
        return httpx.Response(200, json={"spec": {"items": pages[path]}})

    async def run():
        ctx = context(tmp_path)
        client = ctx.get("resource_client")
        client.connect(httpx.MockTransport(respond))
        app = Browser(client, ctx.get("local_state"), namespace="alpha")
        async with app.run_test() as pilot:
            await pilot.press("colon", "c")
            assert app.screen.query_one("#command", Input).value == "c"
            await pilot.press("escape", "slash", "c")
            assert app.screen.query_one("#filter", Input).value == "c"
            await pilot.press("backspace", *"folder", "enter", "j", "c")
            await pilot.pause()
            assert app.screen.query_one(".route", Static).content == f"</{children}>"
            assert [row.cells[2] for row in app.screen.entries] == ["Document", "Event"]
            await pilot.press("c")
            await pilot.pause()
            assert app.screen.route == detail + "/-/resources"
            assert app.screen.query_one(DataTable).row_count == 0
            await pilot.press("escape", "enter")
            await pilot.pause()
            assert yaml.safe_load(app.screen.query_one(TextArea).text) == child
            await pilot.press("escape")
            assert app.screen.route == children
            await pilot.press("escape")
            assert app.screen.route == root
            assert app.screen.query_one(DataTable).cursor_row == 1
            assert app.screen.query_one(Input).value == "folder"

    asyncio.run(run())


def test_statement_commands_indexes_and_result_branches(tmp_path):
    version = "context.chthonios.org/v1"
    source = resource("claim", "Statement", version=version)
    source["metadata"]["annotations"] = {"iac.chthonios.org/indexes": {
        "subject": "v1/context/Document/index-html", "predicate": "rdf/Property/type",
        "object": "dcmitype/Class/InteractiveResource", "context": None,
        "bounded": True, "boundedContext": False,
    }}
    target = resource("match", "Statement", version=version)
    target["metadata"]["namespace"] = "other"
    ref = dict(apiVersion=version, kind="Statement", namespace="other", name="match")
    wrong_version = resource("rdf-claim", "Statement", version="rdf.chthonios.org/v1")
    posts = []

    def respond(request):
        path = request.url.path.removeprefix("/iac/namespaces/")
        if request.method == "POST":
            posts.append(path)
            assert request.url.params["apiVersion"] == version
            assert json.loads(request.content) == {}
            if path == "context/Statement/claim/similar":
                return httpx.Response(200, json={"candidates": [{"statement": ref}] * 2})
            assert path == "other/Statement/match/rescore"
            assert "offset" not in request.url.params
            return httpx.Response(200, json={"namespace": "other", "rescored": 3})
        if path == "other/Statement/match":
            return httpx.Response(200, json=target)
        lists = {
            "context/-/resources": [wrong_version, source],
            "default/CustomResourceDefinition": [
                resource(v, "CustomResourceDefinition", {"apiVersion": v, "kind": "Statement"})
                for v in (version, wrong_version["apiVersion"])
            ],
            "default/Aliases": [], "default/ApiGroup": [],
            "context/Statement": [source],
        }
        if path == "context/Statement":
            assert request.url.params["apiVersion"] == version
        return httpx.Response(200, json={"spec": {"items": lists[path]}})

    async def run():
        ctx = context(tmp_path)
        client = ctx.get("resource_client")
        client.connect(httpx.MockTransport(respond))
        app = Browser(client, ctx.get("local_state"), namespace="context")
        async with app.run_test() as pilot:
            await pilot.pause()
            assert "Subject" not in app.screen.columns
            await pilot.press("s", "R")
            assert not posts
            for command in ("statements", "st"):
                await pilot.press("colon", *command, "enter")
                await pilot.pause()
                assert app.screen.route == "namespaces/context/Statement"
                cells = dict(zip(app.screen.columns, app.screen.entries[0].cells))
                assert cells["Subject"] == "v1/context/Document/index-html"
                assert cells["Predicate"] == "rdf/Property/type"
                assert cells["Object"] == "dcmitype/Class/InteractiveResource"
                assert (cells["Context"], cells["Bounded context"], cells["Bounded"]) == ("—", "false", "true")
            await pilot.press("slash", *"interactive", "enter", "s")
            await pilot.pause()
            assert app.screen.route == "namespaces/context/Statement/claim/similar"
            assert [e.cells[:2] for e in app.screen.entries] == [("other", "match")]
            assert "Subject" in app.screen.columns
            await pilot.press("R", "escape")
            assert posts == ["context/Statement/claim/similar"]
            for y, line in enumerate(app.screen._compositor.render_strips()):
                if "[R] Rescore" in line.text:
                    await pilot.click(offset=(line.text.index("[R] Rescore"), y))
                    break
            await pilot.press("y")
            await pilot.pause()
            assert app.screen.query_one(".status", Static).content == "Rescored 3 in namespace other"
            await pilot.press("enter")
            await pilot.pause()
            assert yaml.safe_load(app.screen.query_one(TextArea).text) == target
            await pilot.press("escape")
            assert app.screen.route == "namespaces/context/Statement/claim/similar"
            await pilot.press("escape")
            assert app.screen.query_one(Input).value == "interactive"
            assert app.screen.route == "namespaces/context/Statement"
        assert posts == ["context/Statement/claim/similar", "other/Statement/match/rescore"]

    asyncio.run(run())
