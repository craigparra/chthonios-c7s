"""Index columns and command aliases for version-specific resource tables."""

import json
from dataclasses import dataclass


STATEMENT = ("context.chthonios.org/v1", "Statement")


@dataclass(frozen=True)
class ResourceTemplate:
    indexes: tuple[tuple[str, str], ...]
    aliases: tuple[str, ...] = ()

    def cells(self, annotations):
        indexes = annotations.get("iac.chthonios.org/indexes")
        if not isinstance(indexes, dict):
            indexes = {}
        cells = []
        for _, key in self.indexes:
            value = indexes.get(key)
            if value is None:
                value = "—"
            elif not isinstance(value, str):
                value = json.dumps(value, ensure_ascii=False)
            cells.append(value)
        return tuple(cells)


TEMPLATES = {
    STATEMENT: ResourceTemplate((
        ("Subject", "subject"), ("Predicate", "predicate"), ("Object", "object"),
        ("Context", "context"), ("Bounded", "bounded"),
        ("Bounded predicate", "boundedPredicate"), ("Bounded object", "boundedObject"),
        ("Bounded context", "boundedContext"),
    ), ("statements", "st")),
}


def command_names(kind):
    template = TEMPLATES.get((kind.version, kind.name))
    return (kind.name, *kind.aliases, *(template.aliases if template else ()))


def resource_columns(template=None):
    indexes = tuple(label for label, _ in template.indexes) if template else ()
    return ("Namespace", "Name", "Kind", *indexes, "Age", "Created (UTC)", "Created by", "State", "Revision")
