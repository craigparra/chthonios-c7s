import asyncio

import httpx
from textual.widgets import DataTable, Input, TextArea

from c7s.main import context
from c7s.ontology import MIXED_COLUMNS, ONTOLOGY, RULES
from c7s.ui import Browser


def term(namespace, name, prefix, kind, **spec):
    return {"apiVersion": f"{prefix}.chthonios.org/v1", "kind": kind,
            "metadata": {"namespace": namespace, "name": name}, "spec": spec}


def test_ontology_rule_inventory_and_values():
    assert len(ONTOLOGY) == 347
    assert {template.rule for template in ONTOLOGY.values()} == set(RULES)
    assert ("owl.chthonios.org/v2", "Class") not in ONTOLOGY
    cases = [
        ("foaf", "Person", {"foaf": {"name": "Ada"}}, ("foaf:t", "Ada", "—")),
        ("owl", "Class", {"rdfs": {"subClassOf": [{"namespace": "foaf", "name": "Agent"}, "urn:other"]}},
         ("foaf:t", "—", "foaf:Agent +1", "—")),
        ("rdf", "Property", {"rdfs": {"domain": "foaf:Agent", "range": "https://example.org/term"}},
         ("foaf:t", "—", "foaf:Agent", "https://example.org/term", "—")),
        ("bcp14", "Keyword", {"skos": {"inScheme": "bcp14:KeywordScheme"}},
         ("foaf:t", "—", "bcp14:KeywordScheme", "—", "—")),
        ("skos", "ConceptScheme", {"skos": {"hasTopConcept": ["a", "b", "c"]}}, ("foaf:t", "—", "a +2", "—")),
        ("owl", "Ontology", {"vann": {"preferredNamespacePrefix": "foaf"}, "owl": {"versionInfo": "0.1"}},
         ("foaf:t", "—", "foaf", "0.1", "—")),
        ("rdf", "Statement", {"rdf": {"subject": "a", "predicate": "b", "object": {"value": False}}},
         ("foaf:t", "—", "a", "b", "false", "—")),
        ("eval", "Evidence", {"eval": {"basedOn": "eval:web", "sourceKey": "docs"}}, ("foaf:t", "—", "eval:web", "docs", "—")),
        ("eval", "Assessment", {"eval": {"gate": "eval:accepted", "score": 0}}, ("foaf:t", "—", "eval:accepted", "0", "—")),
    ]
    for prefix, kind, spec, expected in cases:
        item = term("foaf", "t", prefix, kind, **spec)
        rule = ONTOLOGY[item["apiVersion"], kind]
        assert rule.cells(item, "foaf", "en", False) == expected
        assert len(rule.columns) == len(expected)


def test_display_language_and_literal_precedence():
    labels = [{"language": "fr", "value": "  "}, {"language": "de", "value": "Klasse"},
              {"value": "Default"}, {"language": "fr", "value": "Classe"}]
    item = term("foaf", "Person", "owl", "Class", skos={"prefLabel": labels}, rdfs={"label": "fallback"})
    rule = ONTOLOGY[item["apiVersion"], "Class"]
    assert rule.cells(item, "foaf", "fr", False)[1] == "Classe"
    assert rule.cells(item, "foaf", "en", False)[1] == "Default"
    labels.pop(2)
    assert rule.cells(item, "foaf", "en", False)[1] == "Klasse"
    labels.clear()
    assert rule.cells(item, "foaf", "en", False)[1] == "fallback"


def test_ontology_navigation_and_help(tmp_path):
    labels = [{"value": "Personne", "language": "fr"}, {"value": "Untagged"}, {"value": "Person", "language": "en"}]
    person = term("foaf", "Person", "owl", "Class", skos={"prefLabel": labels},
                  rdfs={"subClassOf": ["foaf:Agent", "urn:other"], "comment": "  A\n person.  "})
    knows = term("foaf", "knows", "owl", "ObjectProperty", rdfs={"label": "knows"})
    items = [person, knows]

    def respond(request):
        path = request.url.path.removeprefix("/iac/")
        if path == "namespaces/foaf/Class/Person":
            assert request.url.params["apiVersion"] == "owl.chthonios.org/v1"
            return httpx.Response(200, json=person)
        lists = {"namespaces/foaf/-/resources": items, "namespaces/foaf/Class/Person/-/revisions": [],
                 "kinds/Class": [person], "namespaces/foaf/Class": [person]}
        return httpx.Response(200, json={"spec": {"items": lists[path]}})

    async def run():
        ctx = context(tmp_path)
        client = ctx.get("resource_client")
        client.connect(httpx.MockTransport(respond))
        app = Browser(client, ctx.get("local_state"), namespace="foaf")
        async with app.run_test(size=(100, 36)) as pilot:
            await pilot.pause()
            assert app.screen.columns == MIXED_COLUMNS
            await pilot.press("slash", *"person", "enter")
            assert app.screen.visible_entries[0].cells == ("foaf:Person", "owl:Class", "Person", "A person.")
            await pilot.press("0")
            await pilot.pause()
            assert app.screen.heading == "owl:Class (all)"
            assert app.screen.entries[0].cells == ("foaf:Person", "Person", "foaf:Agent +1", "A person.")
            width = app.screen.query_one(DataTable).ordered_columns[-1].width
            await pilot.resize_terminal(125, 36)
            await pilot.pause()
            assert app.screen.query_one(DataTable).ordered_columns[-1].width > width
            await pilot.press("enter", "h")
            assert app.screen.route == "namespaces/foaf/Class/Person/-/revisions"
            await pilot.press("escape")
            assert "subClassOf" in app.screen.query_one(TextArea).text
            await pilot.press("escape", "0")
            assert app.screen.query_one(Input).value == "person"
            await pilot.press("colon", *"templates", "enter", "slash", *"owl:class", "enter")
            assert len(app.screen.entries) == 348
            assert len(app.screen.visible_entries) == 1
            await pilot.press("enter")
            await pilot.pause()
            assert app.screen.heading == "owl:Class (foaf)"
            assert app.screen.columns == ("Term", "Label", "Subclass of", "Description")
            await pilot.press("escape", "escape")
            items.append(term("foaf", "custom", "foreign", "Class"))
            await pilot.press("r")
            await pilot.pause()
            assert app.screen.columns[:3] == ("Namespace", "Name", "Kind")

    asyncio.run(run())
