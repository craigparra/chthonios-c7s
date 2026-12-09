"""Terminal header and compact Chthonios creation ages."""
from time import time

from rich.style import Style
from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Static


LOGO = r"""
  ________________
 /   ___ \____    \______
/   /   \/   /    /  ___/
\   \______ /    /\___ \ 
 \______  //____//____  >
        \/            \/"""


def age(metadata):
    created = (metadata.get("annotations") or {}).get("iac.chthonios.org/created-at")
    try:
        seconds = max(0, int(time() - int(created) / 1000))
    except (TypeError, ValueError, OverflowError):
        return "—"
    for span, unit in ((86400, "d"), (3600, "h"), (60, "m")):
        if seconds >= span:
            return f"{seconds // span}{unit}"
    return f"{seconds}s"


class ShortcutGrid(Static):
    async def on_click(self, event):
        action = event.style.meta.get("shortcut")
        if action:
            event.stop()
            await self.screen.run_action(action)


class ContextHeader(Vertical):
    def compose(self) -> ComposeResult:
        yield Static("", classes="context", markup=False)
        with Horizontal(classes="logo-column"):
            yield Static(LOGO, classes="logo", markup=False)
        with Horizontal(classes="command-row"):
            yield ShortcutGrid("", classes="commands", markup=False)

    def on_mount(self):
        self.update_context()

    def on_resize(self, event):
        wide = event.size.width >= 112
        if wide == self.has_class("wide"):
            return
        command_row = self.query_one(".command-row")
        logo_column = self.query_one(".logo-column")
        if wide:
            self.move_child(command_row, before=logo_column)
        else:
            self.move_child(command_row, after=logo_column)
        self.set_class(wide, "wide")

    def update_context(self):
        view = self.screen
        self.query_one(".context", Static).update(
            f"Server     {self.app.client.http.base_url}\n"
            f"Namespace  {view.namespace or 'all'}\n"
            f"User       {self.app.username or 'anonymous'}"
        )
        # Use the same screen bindings that drive keyboard actions and help.
        commands = []
        key_names = {"escape": "Esc", "enter": "Enter", "question_mark": "?", "slash": "/", "colon": ":"}
        for cls in type(view).__mro__:
            if cls is Screen:
                break
            for binding in Binding.make_bindings(cls.__dict__.get("BINDINGS", ())):
                if binding.show and view.check_action(binding.action, ()) and binding.description:
                    key = key_names.get(binding.key, binding.key)
                    commands.append((key, binding.description, binding.action))

        scopes = [(str(i), name, f"scope({i})") for i, name in
                  enumerate(["all", *self.app.namespace_shortcuts])]
        middle = (len(commands) + 1) // 2
        groups = [scopes, commands[:middle], commands[middle:]]
        grid = Table.grid(padding=(0, 1))
        for group in groups:
            grid.add_column(justify="left", no_wrap=True)
            grid.add_column(justify="left", max_width=20, overflow="ellipsis", no_wrap=True)
        for index in range(max(map(len, groups))):
            cells = []
            for group_number, group in enumerate(groups):
                if index >= len(group):
                    cells.extend(("", ""))
                    continue
                key, label, action = group[index]
                click = {"shortcut": action}
                color = "#ff1493" if group_number == 0 else "#559fff"
                cells.append(Text(f"<{key}>", style=Style(color=color, bold=True, meta=click)))
                cells.append(Text(label, style=Style(color="#b0b0b0", meta=click)))
            grid.add_row(*cells)
        self.query_one(".commands", Static).update(grid)
