"""Display rules keyed by the envelope kind in the context vocabulary pack."""

from dataclasses import dataclass


# Each entry lists the exact v1 kinds that share a display rule.
INVENTORY = (
    ("rdfs", "Class",
     "Class Datatype"),
    ("rdfs", "Common",
     "Container Proposition Resource"),
    ("rdfs", "Property",
     "ContainerMembershipProperty"),
    ("rdf", "Common",
     "Alt Bag CompoundLiteral List PropositionForm Seq"),
    ("rdf", "Property",
     "Property"),
    ("rdf", "Triple",
     "Statement"),
    ("dcam", "Common",
     "VocabularyEncodingScheme"),
    ("dcterms", "Class",
     "AgentClass"),
    ("dcterms", "Common",
     "Agent BibliographicResource FileFormat Frequency Jurisdiction LicenseDocument "
     "LinguisticSystem Location LocationPeriodOrJurisdiction MediaType MediaTypeOrExtent "
     "MethodOfAccrual MethodOfInstruction PeriodOfTime PhysicalMedium PhysicalResource Policy "
     "ProvenanceStatement RightsStatement SizeOrDuration Standard"),
    ("dcmitype", "Common",
     "Collection Dataset Event Image InteractiveResource MovingImage PhysicalObject Service "
     "Software Sound StillImage Text"),
    ("owl", "Class",
     "Class DataRange DeprecatedClass Restriction"),
    ("owl", "Common",
     "AllDifferent AllDisjointClasses AllDisjointProperties Annotation Axiom NamedIndividual "
     "NegativePropertyAssertion Nothing Thing"),
    ("owl", "Ontology",
     "Ontology"),
    ("owl", "Property",
     "AnnotationProperty AsymmetricProperty DatatypeProperty DeprecatedProperty "
     "FunctionalProperty InverseFunctionalProperty IrreflexiveProperty ObjectProperty "
     "OntologyProperty ReflexiveProperty SymmetricProperty TransitiveProperty"),
    ("skos", "Common",
     "Collection OrderedCollection"),
    ("skos", "Concept",
     "Concept"),
    ("skos", "Scheme",
     "ConceptScheme"),
    ("skosxl", "Common",
     "Label"),
    ("foaf", "Common",
     "Agent Document Group Image OnlineAccount OnlineChatAccount OnlineEcommerceAccount "
     "OnlineGamingAccount Organization Person PersonalProfileDocument Project"),
    ("foaf", "Property",
     "LabelProperty"),
    ("prov", "Common",
     "Accept Activity ActivityInfluence Agent AgentInfluence Association Attribution Bundle "
     "Collection Communication Contribute Contributor Copyright Create Creator Delegation "
     "Derivation Dictionary DirectQueryService EmptyCollection EmptyDictionary End Entity "
     "EntityInfluence Generation Influence Insertion InstantaneousEvent Invalidation "
     "KeyEntityPair Location Modify Organization Person Plan PrimarySource Publish Publisher "
     "Quotation Removal Replace Revision RightsAssignment RightsHolder Role ServiceDescription "
     "SoftwareAgent Start Submit Usage"),
    ("time", "Common",
     "DateTimeDescription DateTimeInterval DayOfWeek Duration DurationDescription "
     "GeneralDateTimeDescription GeneralDurationDescription Instant Interval January MonthOfYear "
     "ProperInterval TRS TemporalDuration TemporalEntity TemporalPosition TemporalUnit "
     "TimePosition TimeZone Year"),
    ("vcard", "Common",
     "Acquaintance Address Agent BBS Car Cell Child Colleague Contact Coresident Coworker Crush "
     "Date Dom Email Emergency Fax Female Friend Gender Group Home ISDN Individual Internet Intl "
     "Kin Kind Label Location Male Me Met Modem Msg Muse Name Neighbor None Organization Other "
     "PCS Pager Parcel Parent Postal Pref RelatedType Sibling Spouse Sweetheart Tel "
     "TelephoneType Text TextPhone Type Unknown VCard Video Voice Work X400"),
    ("org", "Common",
     "ChangeEvent FormalOrganization Membership Organization OrganizationalCollaboration "
     "OrganizationalUnit Post Site"),
    ("org", "Concept",
     "Role"),
    ("dcat", "Common",
     "Catalog CatalogRecord DataService Dataset DatasetSeries Distribution Relationship Resource"),
    ("dcat", "Concept",
     "Role"),
    ("rfc", "Common",
     "Erratum InternetDraft RfcDocument Series"),
    ("rfc", "Concept",
     "PublicationCategory PublicationStream StandardsMaturity"),
    ("bcp14", "Concept",
     "Keyword"),
    ("bibo", "Common",
     "Article Book BookSection Chapter Collection Document DocumentPart DocumentStatus Email "
     "Excerpt LegalDocument Letter Manual Note Patent PersonalCommunicationDocument Quote Report "
     "Series Slide Slideshow Specification Standard Webpage Website"),
    ("eval", "Assessment",
     "Assessment"),
    ("eval", "Common",
     "Corpus Heuristic Method Session"),
    ("eval", "Concept",
     "Access Basis CorpusGenre Mode"),
    ("eval", "Evidence",
     "Evidence"),
    ("oslc", "Common",
     "Comment Discussion ImpactType"),
    ("oslc-rm", "Common",
     "Requirement RequirementCollection"),
    ("oslc-qm", "Common",
     "TestCase TestExecutionRecord TestPlan TestResult TestScript"),
    ("oslc-cm", "Common",
     "ChangeNotice ChangeRequest Defect Enhancement Priority ReviewTask Severity State Task"),
    ("oslc-config", "Common",
     "Activity Baseline ChangeSet ChangeSetSelections Component Configuration "
     "ConfigurationSettings Contribution PersonalConfiguration Removals RemoveAll Selections "
     "Stream UnboundSelections VersionResource"),
    ("sdlc", "Common",
     "AcceptanceCriterion AllOf AnyOf BusinessRequirement BusinessValue Clause Constraint "
     "Decision Expression Finding Increment Not Option Persona QualityRequirement StepDefinition "
     "StepPattern Target UserStory"),
    ("sdlc", "Concept",
     "ConstraintCategory CoverageLevel DecisionState FindingCategory Methodology "
     "ProgrammingLanguage QualityCharacteristic Result"),
)

RULES = {
    "Common": (),
    "Class": (("Subclass of", "rdfs.subClassOf"),),
    "Property": (("Domain", "rdfs.domain"), ("Range", "rdfs.range")),
    "Concept": (("Scheme", "skos.inScheme"), ("Broader", "skos.broader")),
    "Scheme": (("Top concepts", "skos.hasTopConcept"),),
    "Ontology": (("Prefix", "vann.preferredNamespacePrefix"), ("Version", "owl.versionInfo")),
    "Triple": (("Subject", "rdf.subject"), ("Predicate", "rdf.predicate"), ("Object", "rdf.object")),
    "Evidence": (("Basis", "eval.basedOn"), ("Source key", "eval.sourceKey")),
    "Assessment": (("Gate", "eval.gate"), ("Score", "eval.score")),
}
LABELS = ("skos.prefLabel", "rdfs.label", "dcterms.title", "dc.title", "skosxl.literalForm", "foaf.name", "vcard.fn")
DESCRIPTIONS = ("skos.definition", "rdfs.comment", "dcterms.description", "dc.description")
MISSING = "—"


def field(spec, path):
    group, name = path.split(".")
    section = spec.get(group)
    return section.get(name) if isinstance(section, dict) else None


def scalar(value):
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (str, float, int)):
        return " ".join(str(value).split())
    return ""


def preferred_literal(spec, paths, language):
    for path in paths:
        value = field(spec, path)
        choices = []
        for literal in value if isinstance(value, list) else [value]:
            tag = ""
            if isinstance(literal, dict):
                tag = str(literal.get("language") or "").casefold()
                literal = literal.get("value")
            text = scalar(literal)
            if text:
                rank = 0 if tag == language.casefold() else 1 if not tag else 2
                choices.append((rank, text))
        if choices:
            return min(choices, key=lambda choice: choice[0])[1]
    return MISSING


def relationship(value):
    terms = []
    for term in value if isinstance(value, list) else [value]:
        if isinstance(term, dict):
            if term.get("namespace") and term.get("name"):
                term = f"{term['namespace']}:{term['name']}"
            else:
                term = term.get("value")
        text = scalar(term)
        if text:
            terms.append(text)
    if not terms:
        return MISSING
    return terms[0] if len(terms) == 1 else f"{terms[0]} +{len(terms) - 1}"


@dataclass(frozen=True)
class OntologyKind:
    qualified: str
    rule: str

    @property
    def columns(self):
        return ("Term", "Label", *(label for label, _ in RULES[self.rule]), "Description")

    def cells(self, item, namespace, language, mixed):
        spec = item.get("spec") or {}
        term = f"{namespace}:{item['metadata']['name']}"
        label = preferred_literal(spec, LABELS, language)
        description = preferred_literal(spec, DESCRIPTIONS, language)
        if mixed:
            return (term, self.qualified, label, description)
        return (term, label, *(relationship(field(spec, path)) for _, path in RULES[self.rule]), description)


MIXED_COLUMNS = ("Term", "Type", "Label", "Description")
ONTOLOGY = {
    (f"{prefix}.chthonios.org/v1", name): OntologyKind(f"{prefix}:{name}", rule)
    for prefix, rule, names in INVENTORY
    for name in names.split()
}
