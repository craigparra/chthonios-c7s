import asyncio
import json
import webbrowser
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone

import pyperclip
import yaml
from rich.cells import cell_len
from rich.style import Style
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, DataTable, Input, Label, Static, TextArea

from .api import CORE, ApiError, GLOBAL_TYPES, Kind, LoginRequired, core_kind, resource_path
from .header import ContextHeader, age
from .ontology import MIXED_COLUMNS, ONTOLOGY
from .templates import STATEMENT, TEMPLATES, command_names, resource_columns


class Login(ModalScreen):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(self, server, rejected):
        super().__init__()
        self.server = server
        self.rejected = rejected

    def compose(self):
        with Vertical(classes="dialog"):
            yield Label("Sign in to Chthonios", classes="heading")
            yield Label(self.server, markup=False)
            if self.rejected:
                yield Label("Credentials rejected. Try again.")
            yield Input(placeholder="Username", id="username")
            yield Input(placeholder="Password", password=True, id="password")
            yield Label("Enter  Continue     Esc  Cancel")

    def on_mount(self):
        self.query_one("#username").focus()

    @on(Input.Submitted)
    def submit(self, event):
        username = self.query_one("#username", Input).value
        if not username:
            self.query_one("#username").focus()
        elif event.input.id == "username":
            self.query_one("#password").focus()
        else:
            self.dismiss((username, event.value))

    def action_cancel(self):
        self.dismiss(None)


class ConfirmRescore(ModalScreen):
    BINDINGS = [("escape", "cancel", "Cancel"), ("y", "confirm", "Rescore")]

    def __init__(self, namespace, name):
        super().__init__()
        self.namespace = namespace
        self.statement_name = name

    def compose(self):
        with Vertical(classes="dialog"):
            yield Label(f"Rescore namespace {self.namespace}?", classes="heading", markup=False)
            yield Label(f"Running rescore on {self.statement_name} updates scores across this namespace.", markup=False)
            yield Button("Cancel (Esc)", id="cancel")
            yield Button("Rescore (y)", id="confirm", variant="warning")

    @on(Button.Pressed, "#cancel")
    def action_cancel(self):
        self.dismiss(False)

    @on(Button.Pressed, "#confirm")
    def action_confirm(self):
        self.dismiss(True)


class Command(ModalScreen):
    BINDINGS = [("escape", "cancel", "Cancel")]

    def compose(self):
        yield Input(placeholder=":ns [namespace [kind]]  or  :kind [namespace]", id="command")

    def on_mount(self):
        self.query_one(Input).focus()

    @on(Input.Submitted)
    def submit(self, event):
        self.dismiss(event.value.strip().lstrip(":"))

    def action_cancel(self):
        self.dismiss(None)


class Help(ModalScreen):
    BINDINGS = [("escape", "close", "Close"), ("question_mark", "close", "Close")]

    def compose(self):
        with Vertical(classes="dialog"):
            yield Label("Keyboard shortcuts", classes="heading")
            yield Label(
                "j k / ↑ ↓         Move through table rows\n"
                ":ns [namespace [kind]]   Browse or filter namespace resources\n"
                ":templates        Search supported kind templates\n"
                ":kind [namespace] Open a resource table\n"
                "1                 Switch to default namespace\n"
                "u / 2–9           Toggle favorite / switch namespace\n"
                "0                 Toggle all namespaces for highlighted kind\n"
                "PgUp PgDn         Move or scroll\n"
                "Enter             Open selected row\n"
                "c                 Browse children of selected resource\n"
                "s / R             Similar Statements / rescore namespace\n"
                "/                 Filter current table\n"
                "Esc               Close filter or go back\n"
                "r                 Refresh current view\n"
                "b                 Open highlighted Document in browser\n"
                "f                 Toggle YAML / JSON\n"
                "y                 Copy displayed document\n"
                "w                 Toggle line wrapping\n"
                "h                 Show resource revisions\n"
                "q                 Quit"
            )

    def action_close(self):
        self.dismiss()


class View(Screen):
    BINDINGS = [
        ("escape", "back", "Back"), ("r", "reload", "Refresh"),
        ("question_mark", "help", "Help"), ("q", "quit", "Quit"),
        ("colon", "command", "Command"),
        *(Binding(str(i), f"scope({i})", "", show=False) for i in range(10)),
    ]

    def __init__(self, title, loader):
        super().__init__()
        self.route = ""
        self.heading = title
        self.loader = loader
        self.namespace = "default"
        self.kind_row = None
        self.scope_origin = None

    def compose(self) -> ComposeResult:
        yield ContextHeader()
        yield Static(self.heading, classes="heading", markup=False)
        yield Static("", classes="status", markup=False)
        yield from self.body()
        yield Static(f"</{self.route}>", classes="route", markup=False)

    def on_mount(self):
        self.action_reload()

    def status(self, text, *, error=False):
        status = self.query_one(".status", Static)
        status.set_class(error, "error")
        status.update(text)

    @work(exclusive=True)
    async def action_reload(self):
        self.status("Loading…")
        try:
            data = await self.authenticated(self.loader)
            if data is None:
                return
            self.loaded(data)
        except (ApiError, ValueError, KeyError, TypeError, AttributeError) as error:
            self.status(f"{error} · Press r to retry", error=True)

    async def authenticated(self, operation):
        while True:
            try:
                return await operation()
            except LoginRequired:
                http = self.app.client.http
                credentials = await self.app.push_screen_wait(Login(str(http.base_url), http.auth is not None))
                if credentials is None:
                    self.status("Sign-in cancelled")
                    return None
                http.auth = credentials
                self.app.username = credentials[0]
                self.query_one(ContextHeader).update_context()

    def action_back(self):
        if len(self.app.screen_stack) > 2:
            self.app.pop_screen()

    def on_screen_resume(self):
        for header in self.query(ContextHeader):
            header.update_context()

    def action_command(self):
        self.app.push_screen(Command(), self.app.command)

    def action_scope(self, number):
        if number > len(self.app.namespace_shortcuts):
            self.status(f"No favorite assigned to {number}")
            return
        kind = self.kind_row
        if number == 0:
            if self.scope_origin in self.app.screen_stack:
                while self.app.screen is not self.scope_origin:
                    self.app.pop_screen()
                return
            if isinstance(self, ResourceTable):
                index = self.query_one(DataTable).cursor_row
                if 0 <= index < len(self.visible_entries):
                    kind = self.visible_entries[index].kind_row()
            if kind:
                if self.namespace is None:
                    self.app.show_resources("default", kind)
                else:
                    self.app.show_resources(None, kind, origin=self)
            elif isinstance(self, NamespaceTable):
                self.app.show_namespaces()
            else:
                self.status("Highlight a resource to show its kind across namespaces")
            return

        namespace = self.app.namespace_shortcuts[number - 1]
        self.app.return_to_landing()
        if kind and (namespace == "default" or not kind.value.global_scope):
            self.app.show_resources(namespace, kind)
        else:
            self.app.show_resources(namespace)

    def action_help(self):
        self.app.push_screen(Help())

    def action_quit(self):
        self.app.exit()


@dataclass
class Entry:
    cells: tuple[str, ...]
    value: object

    def render_cells(self):
        return [Text(cell) for cell in self.cells]


class TableView(View):
    table_type = DataTable
    BINDINGS = [("slash", "filter", "Filter"), Binding("enter", "open", "Open", show=True),
                Binding("j", "move(1)", "Down", show=False), Binding("k", "move(-1)", "Up", show=False),
                ("u", "favorite", "Favorite"), ("c", "children", "Children")]

    def __init__(self, title, columns, loader, select, preferred=None):
        super().__init__(title, loader)
        self.columns = columns
        self.select = select
        self.command_match = None
        self.preferred = preferred
        self.entries = []
        self.visible_entries = []

    def body(self):
        yield Input(placeholder="Filter · Enter to browse matches", id="filter")
        yield self.table_type(cursor_type="row", zebra_stripes=True)

    def on_mount(self):
        table = self.query_one(DataTable)
        table.add_columns(*self.columns)
        table.border_title = Text(self.heading)
        table.focus()

    def loaded(self, entries):
        self.entries = entries
        self.render_rows()
        if self.command_match:
            if len(entries) == 1:
                self.app.show_resources(self.namespace, entries[0], replace=True)
            elif not entries:
                self.status(f"Unknown resource: {self.command_match} · Esc to return")

    def matches(self, row, needle):
        return needle in " ".join(row.cells).casefold()

    def render_rows(self):
        table = self.query_one(DataTable)
        selected = None
        if 0 <= table.cursor_row < len(self.visible_entries):
            selected = self.visible_entries[table.cursor_row].value
        needle = self.query_one(Input).value.casefold()
        self.visible_entries = [
            row for row in self.entries if self.matches(row, needle)
        ]
        self.clear_rows(table)
        for index, row in enumerate(self.visible_entries):
            table.add_row(*row.render_cells())
            if row.value == selected or (selected is None and row.cells[0] == self.preferred):
                table.move_cursor(row=index)
        table.border_title = Text(f"{self.heading} [{len(self.visible_entries)}]")
        self.status(f"{len(self.visible_entries)} of {len(self.entries)}" if needle else f"{len(self.entries)} items")

    def clear_rows(self, table):
        table.clear()

    def action_move(self, step):
        table = self.query_one(DataTable)
        table.move_cursor(row=table.cursor_row + step)

    def check_action(self, action, parameters):
        if action == "children":
            return isinstance(self, (NamespaceTable, ResourceTable))
        if action == "favorite":
            return isinstance(self, NamespaceTable)
        return super().check_action(action, parameters)

    def action_children(self):
        table = self.query_one(DataTable)
        if not table.has_focus or not 0 <= table.cursor_row < len(self.visible_entries):
            return
        entry = self.visible_entries[table.cursor_row]
        if isinstance(self, NamespaceTable):
            namespace, name, kind = "default", entry.value, core_kind("Namespace")
        else:
            namespace, name, kind = entry.value
        self.app.show_resources(namespace, parent=(kind, name))

    def action_favorite(self):
        index = self.query_one(DataTable).cursor_row
        if 0 <= index < len(self.visible_entries):
            self.app.toggle_favorite(self.visible_entries[index].value)

    def action_filter(self):
        field = self.query_one(Input)
        field.display = True
        field.focus()

    @on(Input.Changed)
    def filter_changed(self):
        self.render_rows()

    @on(Input.Submitted)
    def filter_submitted(self):
        self.query_one(DataTable).focus()

    def action_back(self):
        field = self.query_one(Input)
        if field.has_focus:
            field.value = ""
            field.display = False
            self.query_one(DataTable).focus()
        else:
            super().action_back()

    @on(DataTable.RowSelected)
    def open_row(self):
        self.action_open()

    def action_open(self):
        index = self.query_one(DataTable).cursor_row
        if 0 <= index < len(self.visible_entries):
            self.select(self.visible_entries[index])


class ResourceActionTable(DataTable):
    async def on_click(self, event):
        meta = event.style.meta
        action = meta.get("row_action")
        if action in ("browse_document", "rescore") and "row" in meta:
            event.prevent_default()
            event.stop()
            self.move_cursor(row=meta["row"])
            await self.screen.run_action(action)


@dataclass
class ResourceEntry(Entry):
    kind_label: str

    @property
    def is_document(self):
        kind = self.value[2]
        return kind.version == CORE and kind.name == "Document"

    @property
    def is_statement(self):
        kind = self.value[2]
        return (kind.version, kind.name) == STATEMENT

    def render_cells(self):
        cells = super().render_cells()
        if self.is_document:
            style = Style(color="#559fff", meta={"row_action": "browse_document"})
            cells[1].append("  [b] Browser", style)
        elif self.is_statement:
            style = Style(color="#559fff", meta={"row_action": "rescore"})
            cells[1].append("  [R] Rescore", style)
        return cells

    def kind_row(self):
        return Entry((self.kind_label,), self.value[2])


class ResourceTable(TableView):
    initial_kind_filter = None
    rescoring = False
    table_type = ResourceActionTable
    BINDINGS = [
        Binding("b", "browse_document", "Open in browser", show=False),
        ("s", "similar", "Similar"), Binding("R", "rescore", "Rescore", show=False),
    ]

    def selected_statement(self):
        if self.visible_entries:
            index = self.query_one(DataTable).cursor_row
            if 0 <= index < len(self.visible_entries):
                entry = self.visible_entries[index]
                if entry.is_statement:
                    return entry
        return None

    def check_action(self, action, parameters):
        if action in ("similar", "rescore"):
            return self.selected_statement() is not None
        return super().check_action(action, parameters)

    @on(DataTable.RowHighlighted)
    def highlight_resource(self):
        self.query_one(ContextHeader).update_context()

    def render_rows(self):
        super().render_rows()
        self.query_one(ContextHeader).update_context()

    def action_similar(self):
        entry = self.selected_statement()
        if entry:
            namespace, name, _ = entry.value
            self.app.show_resources(namespace, entry.kind_row(), relation=(name, "similar"))

    def action_rescore(self):
        entry = self.selected_statement()
        if entry and not self.rescoring:
            namespace, name, kind = entry.value
            self.rescoring = True
            self.rescore(namespace, name, kind)

    @work(group="rescore")
    async def rescore(self, namespace, name, kind):
        try:
            if not await self.app.push_screen_wait(ConfirmRescore(namespace, name)):
                return
            self.status(f"Rescoring namespace {namespace}…")
            result = await self.authenticated(lambda: self.app.client.rescore_statement(namespace, name, kind))
            if result is not None:
                self.status(f"Rescored {result['rescored']} in namespace {namespace}")
        except ApiError as error:
            self.status(str(error), error=True)
        finally:
            self.rescoring = False

    def action_browse_document(self):
        index = self.query_one(DataTable).cursor_row
        if 0 <= index < len(self.visible_entries):
            entry = self.visible_entries[index]
            if entry.is_document:
                scope, name, _ = entry.value
                self.open_document(scope, name)

    @work(group="browser")
    async def open_document(self, scope, name):
        try:
            path = resource_path("documents", scope, name)
            url = str(self.app.client.http.base_url.join(path))
            if not await asyncio.to_thread(webbrowser.open_new_tab, url):
                self.status("No system browser available", error=True)
        except (ApiError, OSError, webbrowser.Error) as error:
            self.status(f"Unable to open document: {error}", error=True)

    def on_mount(self):
        if self.initial_kind_filter:
            field = self.query_one(Input)
            field.value = self.initial_kind_filter
            field.display = True
        if self.kind_row is None:
            self.query_one(Input).placeholder = "Filter kinds · Enter to browse matches"

    def loaded(self, entries):
        super().loaded(entries)
        if not entries and self.route == "namespaces/default/-/resources":
            self.status("No resources returned for default · :kind default opens a kind directly")

    def clear_rows(self, table):
        if self.columns[-1] == "Description":
            padding = 2 * table.cell_padding
            remaining = table.scrollable_content_region.width - padding * len(self.columns)
            table.clear(columns=True)
            for i, label in enumerate(self.columns[:-1]):
                width = max((cell_len(entry.cells[i]) for entry in self.visible_entries), default=0)
                width = max(cell_len(label), min(width, 40))
                table.add_column(label, width=width)
                remaining -= width
            table.add_column("Description", width=max(len("Description"), remaining))
        elif tuple(col.label.plain for col in table.ordered_columns) != self.columns:
            table.clear(columns=True)
            table.add_columns(*self.columns)
        else:
            table.clear()

    def on_resize(self):
        if self.is_mounted and self.columns[-1] == "Description":
            self.call_after_refresh(self.render_rows)

    def matches(self, row, needle):
        if self.kind_row is None and (self.columns != MIXED_COLUMNS or self.initial_kind_filter):
            return needle in row.kind_label.casefold()
        return super().matches(row, needle)


class NamespaceTable(TableView):
    """The global namespace list doubles as the namespace switcher."""


class Manifest(View):
    BINDINGS = [
        Binding("f", "format", "YAML/JSON", priority=True),
        Binding("y", "copy", "Copy", priority=True),
        Binding("w", "wrap", "Wrap", priority=True),
        Binding("h", "history", "History", priority=True),
    ]

    def __init__(self, title, loader, history=None):
        super().__init__(title, loader)
        self.document = None
        self.json_mode = False
        self.history = history

    def body(self):
        yield TextArea(read_only=True, soft_wrap=self.app.wrap, show_cursor=False)

    def loaded(self, document):
        self.document = document
        self.show_document()

    def show_document(self):
        if self.document is None:
            return
        if self.json_mode:
            content = json.dumps(self.document, ensure_ascii=False, indent=2)
        else:
            content = yaml.safe_dump(self.document, sort_keys=False, allow_unicode=True)
        self.query_one(TextArea).load_text(content)
        self.status("JSON" if self.json_mode else "YAML")

    def action_format(self):
        self.json_mode = not self.json_mode
        self.show_document()

    @work(exclusive=True, group="clipboard")
    async def action_copy(self):
        if self.document is None:
            return
        try:
            await asyncio.to_thread(pyperclip.copy, self.query_one(TextArea).text)
            self.status("Copied to clipboard")
        except (pyperclip.PyperclipException, OSError) as error:
            self.status(f"Clipboard unavailable · {error}")

    def action_wrap(self):
        area = self.query_one(TextArea)
        self.app.wrap = area.soft_wrap = not area.soft_wrap
        self.app.preference("wrap", area.soft_wrap)

    def check_action(self, action, parameters):
        if action == "history":
            return self.history is not None
        return True

    def action_history(self):
        if self.history:
            self.history()


class Browser(App):
    TITLE = "c7s"
    CSS = """
    Screen { background: $surface; }
    ContextHeader {
        layout: grid; grid-size: 2; grid-columns: 1fr auto; grid-rows: auto auto;
        height: auto; padding: 0 1;
    }
    ContextHeader.wide { grid-size: 3; grid-columns: 1fr 2fr 1fr; grid-rows: auto; }
    .context { width: 1fr; height: auto; color: $text; }
    .logo-column { width: auto; height: 7; align-horizontal: right; }
    ContextHeader.wide .logo-column { width: 1fr; }
    .logo { width: auto; color: $accent; text-style: bold; }
    .command-row { column-span: 2; height: auto; align-horizontal: center; }
    ContextHeader.wide .command-row { column-span: 1; width: 1fr; padding-top: 1; }
    .commands { width: auto; height: auto; }
    .route { dock: bottom; height: auto; padding: 0 1; color: $accent; }
    DataTable { border: solid $primary; border-title-align: center; }
    TableView > .heading { display: none; }
    Command { align: center top; }
    #command { margin-top: 1; width: 95%; }

    .heading { color: $accent; text-style: bold; padding: 0 1; margin-bottom: 1; }
    .status { color: $text-muted; padding: 0 1; height: auto; max-height: 4; }
    .status.error { color: $error; text-style: bold; }
    DataTable, TextArea { height: 1fr; }
    #filter { display: none; }
    ModalScreen { align: center middle; background: $background 75%; }
    .dialog { max-width: 64; width: 95%; height: auto; padding: 1 2; background: $panel; border: round $accent; }
    .dialog Input { margin-top: 1; }
    """

    def __init__(self, client, state, namespace=None):
        super().__init__()
        self.client = client
        self.state = state
        self.initial_namespace = namespace
        self.username = None
        self.server = str(client.http.base_url)
        stored = state.read("preferences.json").get("favorites", {})
        names = stored.get(self.server, []) if isinstance(stored, dict) else []
        self.favorites = [name for name in names if isinstance(name, str) and name != "default"][:9] if isinstance(names, list) else []
        self.wrap = state.read("preferences.json").get("wrap", True) is not False

    def save(self, name, data):
        try:
            self.state.write(name, data)
        except OSError as error:
            self.notify(str(error), title="Unable to save local state", severity="warning")

    def preference(self, key, value):
        preferences = self.state.read("preferences.json")
        preferences[key] = value
        self.save("preferences.json", preferences)

    @property
    def namespace_shortcuts(self):
        return ["default", *self.favorites[:8]]

    def toggle_favorite(self, name):
        if name == "default":
            self.screen.status("Default is always available on 1")
            return
        if name in self.favorites:
            self.favorites.remove(name)
        elif len(self.favorites) < 8:
            self.favorites.append(name)
        else:
            self.screen.status("Shortcuts 2–9 assigned · Remove one with u")
            return
        stored = self.state.read("preferences.json").get("favorites", {})
        stored = dict(stored) if isinstance(stored, dict) else {}
        stored[self.server] = self.favorites
        self.preference("favorites", stored)
        self.screen.query_one(ContextHeader).update_context()

    def on_mount(self):
        if self.initial_namespace:
            self.show_resources(self.initial_namespace)
        else:
            self.show_namespaces()

    def show_namespaces(self):
        async def rows():
            items = await self.client.namespaces()
            return [Entry(("default", item["metadata"]["name"], age(item["metadata"])),
                          item["metadata"]["name"]) for item in items]

        if isinstance(self.screen, NamespaceTable):
            self.screen.query_one("#filter", Input).value = ""
            self.screen.query_one("#filter").display = False
            self.screen.query_one(DataTable).focus()
            self.screen.action_reload()
            return
        view = NamespaceTable("Namespaces (all)", ("Namespace", "Name", "Age"), rows,
                         lambda row: self.show_resources(row.value))
        view.route = core_kind("Namespace").path("default")
        self.push_screen(view)

    def return_to_landing(self):
        while len(self.screen_stack) > 2:
            self.pop_screen()

    def command(self, text):
        if not text:
            return
        parts = text.split()
        if len(parts) in (1, 2, 3) and parts[0].casefold() in {"ns", "namespace", "namespaces"}:
            self.return_to_landing()
            if len(parts) >= 2:
                self.show_resources(parts[1], kind_filter=parts[2] if len(parts) == 3 else None)
            else:
                self.show_namespaces()
        elif parts == ["templates"]:
            self.show_templates(self.screen.namespace)
        elif len(parts) in (1, 2):
            namespace = parts[1] if len(parts) == 2 else self.screen.namespace
            self.return_to_landing()
            self.show_kinds(namespace, parts[0])
        else:
            self.screen.status("Use :ns [namespace [kind]] or :kind [namespace]")

    def show_templates(self, namespace):
        async def rows():
            entries = []
            for (version, name), rule in ONTOLOGY.items():
                entries.append(Entry((rule.qualified, rule.rule, ", ".join(rule.columns)), Kind(version, name, False)))
            version, name = STATEMENT
            columns = ", ".join(resource_columns(TEMPLATES[STATEMENT]))
            entries.append(Entry(("context:Statement", "Statement indexes", columns), Kind(version, name, False)))
            return sorted(entries, key=lambda entry: entry.cells[0].casefold())

        def select(entry):
            self.show_resources(namespace, Entry((entry.value.name,), entry.value))

        view = TableView("Kind templates · / to filter", ("Kind", "Rule", "Columns"), rows, select)
        view.namespace = namespace
        view.route = "templates"
        self.push_screen(view)

    async def on_unmount(self):
        await self.client.http.aclose()

    def show_kinds(self, namespace, command=None):
        cache_key = json.dumps([str(self.client.http.base_url), namespace])

        async def rows():
            kinds = await self.client.catalog(namespace)
            counts = Counter(kind.name.casefold() for kind in kinds)
            return [
                Entry((f"{kind.name} ({kind.version})" if counts[kind.name.casefold()] > 1 else kind.name,
                       "Global" if kind.global_scope else "Namespaced"), kind)
                for kind in kinds
                if not command or command.casefold() in
                {word.casefold() for word in command_names(kind)}
            ]

        def select(row):
            cache = self.state.read("kind-cache.json")
            cache[cache_key] = row.cells[0]
            self.save("kind-cache.json", cache)
            self.show_resources(namespace, row)

        view = TableView(f"Kinds ({namespace or 'all'})", ("Kind", "Scope"), rows, select,
                         self.state.read("kind-cache.json").get(cache_key))
        view.namespace = namespace
        view.route = resource_path("namespaces", namespace) if namespace else "kinds"
        if command:
            view.heading = f"Select {command} ({namespace or 'all'})"
            view.command_match = command
        self.push_screen(view)

    def show_resources(self, namespace, row=None, replace=False, origin=None, parent=None, relation=None, kind_filter=None):
        template = TEMPLATES.get((row.value.version, row.value.name)) if row else None
        ontology = ONTOLOGY.get((row.value.version, row.value.name)) if row else None
        if relation:
            name, verb = relation
            title = f"{verb.capitalize()} Statements for {name} ({namespace})"
            route = row.value.path(namespace, name, verb)
            list_version = row.value.version
        elif parent:
            kind, name = parent
            title = f"Children of {kind.name}/{name} ({namespace})"
            route = kind.path(namespace, name, "-", "resources")
            list_version = kind.version
        elif row:
            title = f"{ontology.qualified if ontology else row.cells[0]} ({namespace or 'all'})"
            route = row.value.path(namespace)
            list_version = row.value.version
        else:
            title = f"Resources ({namespace})"
            route = resource_path("namespaces", namespace, "-", "resources")
            list_version = None

        async def rows():
            if relation:
                items = await self.client.statement_results(route, namespace)
            else:
                items = await self.client.list_items(route, list_version)
            mixed = not row and bool(items) and all((item["apiVersion"], item["kind"]) in ONTOLOGY for item in items)
            language = self.client.config.get("c7s.language", "en")
            versions = {}
            for item in items:
                versions.setdefault(item["kind"].casefold(), set()).add(item["apiVersion"])

            dated_entries = []
            for item in items:
                metadata = item["metadata"]
                annotations = metadata.get("annotations") or {}
                scope = metadata.get("namespace") or namespace or "default"
                version, name = item["apiVersion"], item["kind"]
                kind = row.value if row else Kind(version, name, (version, name) in GLOBAL_TYPES)
                kind_label = row.cells[0] if row else name
                if not row and len(versions[name.casefold()]) > 1:
                    kind_label = f"{name} ({version})"
                try:
                    timestamp = int(annotations["iac.chthonios.org/created-at"])
                    created = datetime.fromtimestamp(timestamp / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
                except (KeyError, TypeError, ValueError, OverflowError, OSError):
                    timestamp, created = -1, "—"
                if ontology or mixed:
                    rule = ontology or ONTOLOGY[(version, name)]
                    kind_label = rule.qualified
                    cells = rule.cells(item, scope, language, mixed)
                else:
                    cells = (
                        scope, metadata["name"], kind_label,
                        *(template.cells(annotations) if template else ()), age(metadata), created,
                        str(annotations.get("iac.chthonios.org/created-by") or "—"),
                        str(annotations.get("iac.chthonios.org/state", "—")),
                        str(annotations.get("iac.chthonios.org/revision", "—")),
                    )
                entry = ResourceEntry(cells, (scope, metadata["name"], kind), kind_label)
                dated_entries.append((timestamp, entry))
            dated_entries.sort(key=lambda pair: pair[0], reverse=True)
            view.columns = MIXED_COLUMNS if mixed else columns
            if not row:
                placeholder = "Filter rows" if mixed and not kind_filter else "Filter kinds"
                view.query_one(Input).placeholder = f"{placeholder} · Enter to browse matches"
            return [entry for _, entry in dated_entries]

        def select(entry):
            scope, name, kind = entry.value
            heading = f"{scope}  /  {entry.kind_label}  /  {name}"
            manifest = Manifest(
                heading, lambda: self.client.get(kind.path(scope, name), kind.version),
                lambda: self.show_history(heading, scope, kind, name),
            )
            manifest.route = kind.path(scope, name)
            manifest.namespace, manifest.kind_row = scope, entry.kind_row()
            manifest.scope_origin = origin
            self.push_screen(manifest)

        columns = ontology.columns if ontology else resource_columns(template)
        view = ResourceTable(title, columns, rows, select)
        view.initial_kind_filter = kind_filter
        view.route = route
        view.namespace, view.kind_row, view.scope_origin = namespace, row, origin
        if replace:
            self.switch_screen(view)
        else:
            self.push_screen(view)

    def show_history(self, title, namespace, kind, name):
        async def rows():
            items = await self.client.items(kind, namespace, name, "-", "revisions")
            entries = []
            for item in items:
                annotations = item["metadata"].get("annotations") or {}
                revision = str(annotations.get("iac.chthonios.org/revision", "—"))
                entries.append(Entry((revision,), item))
            return entries

        def select(entry):
            async def snapshot():
                return entry.value
            manifest = Manifest(f"{title}  /  Revision {entry.cells[0]}", snapshot)
            manifest.route = view.route
            manifest.scope_origin = view.scope_origin
            manifest.namespace, manifest.kind_row = namespace, view.kind_row
            self.push_screen(manifest)

        view = TableView(f"{title}  /  History", ("Revision",), rows, select)
        view.route = kind.path(namespace, name, "-", "revisions")
        view.scope_origin = self.screen.scope_origin
        view.namespace, view.kind_row = namespace, self.screen.kind_row
        self.push_screen(view)
