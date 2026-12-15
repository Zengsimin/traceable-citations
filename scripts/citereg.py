"""Reconcile a citation library and render claim-bound citation anchors."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import unquote

IDENT = r"[A-Za-z0-9][A-Za-z0-9_.:-]*"
ANCHOR = re.compile(r"(?<!\\)\[\[cite:(" + IDENT + r")\]\]")
DOI = re.compile(r"10\.\d{4,9}/\S+", flags=re.IGNORECASE)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
INLINE_CODE = re.compile(r"(`+)[^`\n]+\1|\$[^$\n]+\$|\\\([^\n]+?\\\)")
DESCRIPTION_FIELDS = ("title", "issued", "author", "type", "container-title", "volume", "issue", "page", "DOI")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, doc):
    Path(path).write_text(json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def unique(rows):
    if not isinstance(rows, list):
        raise ValueError("records must form an array")
    registry = {}
    for item in rows:
        item_id = item["id"]
        if not isinstance(item_id, str) or not re.fullmatch(IDENT, item_id) or item_id in registry:
            raise ValueError(f"invalid or duplicate ID: {item_id}")
        registry[item_id] = deepcopy(item)
    return registry


def comparable(value):
    if isinstance(value, str):
        value = unicodedata.normalize("NFKC", value).casefold()
        return " ".join(value.split())
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def normalized_doi(value):
    if not nonempty(value):
        return None
    value = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", value.strip(), flags=re.I)
    value = unquote(value)
    if any(c in value for c in ('<', '>', '"')):
        return None
    return value.casefold() if DOI.fullmatch(value) else None


def conflicts(rows):
    found = {}
    for field in DESCRIPTION_FIELDS:
        explicit = [(i["id"], i[field]) for i in rows if i.get(field) not in (None, "", [], {})]
        if len({comparable(value) for _, value in explicit}) > 1:
            found[field] = dict(explicit)
    return found


def reconcile(library, decisions):
    entries = unique(library)
    warnings, merges, aliases, unsafe_versions = [], [], {}, set()
    groups = defaultdict(list)
    for entry_id, entry in entries.items():
        raw = entry.get("DOI")
        if raw is not None and raw != "":
            value = normalized_doi(raw)
            if value is None:
                warnings.append({"kind": "malformed_doi", "id": entry_id, "value": raw})
            else:
                entry["DOI"] = value
                groups[value].append(entry_id)

    assigned = set()
    for row in decisions:
        canonical = row["canonical"]
        others = row["aliases"]
        group = [canonical, *others]
        if len(group) < 2 or len(set(group)) != len(group) or any(x not in entries or x in assigned for x in group):
            raise ValueError("manual decisions must use distinct known IDs in disjoint groups")
        if not nonempty(row.get("reason")) or not nonempty(row.get("source")):
            raise ValueError("manual decisions require a reason and a verification source")
        versions = {entries[x].get("DOI") for x in group}
        kind = row.get("kind")
        if kind not in ("same_record", "select_version"):
            raise ValueError("manual decision kind must be same_record or select_version")
        actual_dois = {d for d in versions if d}
        if len(actual_dois) > 1 and kind != "select_version":
            raise ValueError("different DOIs require an explicit version decision")
        diff = conflicts([entries[x] for x in group])
        if kind == "same_record":
            for alias in others:
                for k, v in entries[alias].items():
                    if k != "id" and not entries[canonical].get(k) and v:
                        entries[canonical][k] = v
        else:
            unsafe_versions.update(others)
        aliases.update({alias: canonical for alias in others})
        assigned.update(group)
        merges.append({"kind": kind, "canonical": canonical, "aliases": others,
                       "reason": row["reason"], "source": row["source"], "conflicting_fields": diff})

    for doi, members in sorted(groups.items()):
        free = [name for name in members if name not in assigned]
        if len(free) < 2:
            continue
        rows = [entries[name] for name in free]
        diff = conflicts(rows)
        if diff:
            warnings.append({"kind": "same_doi_conflict", "doi": doi, "ids": free, "fields": diff})
            continue
        canonical = min(free, key=lambda name: (-sum(bool(entries[name].get(k)) for k in DESCRIPTION_FIELDS), name))
        others = sorted(set(free) - {canonical})
        for alias in others:
            for k, v in entries[alias].items():
                if k != "id" and not entries[canonical].get(k) and v:
                    entries[canonical][k] = v
            aliases[alias] = canonical
        merges.append({"kind": "identical_doi_compatible_metadata", "canonical": canonical,
                       "aliases": others, "doi": doi})

    clean = {entry_id: entry for entry_id, entry in entries.items() if entry_id not in aliases}
    titles = defaultdict(list)
    for entry_id, entry in clean.items():
        fields = ["title", "type", "issued"]
        if entry.get("type") in ("article-journal", "paper-conference", "chapter"):
            fields.extend(["author", "container-title"])
        missing = [field for field in fields if not entry.get(field)]
        if missing:
            warnings.append({"kind": "incomplete_metadata", "id": entry_id, "fields": missing})
        if nonempty(entry.get("title")):
            titles[comparable(entry["title"])].append(entry_id)
    for label, members in sorted(titles.items()):
        if len(members) > 1:
            warnings.append({"kind": "title_match_requires_review", "ids": sorted(members)})
    return clean, aliases, unsafe_versions, merges, warnings


def markers(manuscript):
    open_fence = ""
    offset = 0
    for line_no, line in enumerate(manuscript.splitlines(keepends=True), start=1):
        fence = FENCE.match(line)
        if fence:
            mark, tail = fence.groups()
            if not open_fence:
                open_fence = mark
            elif mark[0] == open_fence[0] and len(mark) >= len(open_fence) and not tail.strip():
                open_fence = ""
        elif not open_fence:
            code_spans = [m.span() for m in INLINE_CODE.finditer(line)]
            for match in ANCHOR.finditer(line):
                if not any(a <= match.start() < b for a, b in code_spans):
                    yield match[1], offset + match.start(), offset + match.end(), line_no
        offset += len(line)


def resolve_citation(item, library, alias, versioned, conflict_keys, mode):
    keys, diagnostics = [], []
    refs = item.get("references")
    if not isinstance(refs, list) or not refs:
        return [], ["no_references"]
    for reference in refs:
        raw = reference.get("key")
        canonical = alias.get(raw, raw)
        if canonical not in library:
            diagnostics.append("unknown_reference_key")
            continue
        if raw in conflict_keys or canonical in conflict_keys:
            diagnostics.append("unresolved_identifier_metadata_conflict")
        status = reference.get("status")
        if status not in ("supported", "retained"):
            diagnostics.append("reference_support_not_established")
        if not nonempty(reference.get("reason")) or (status == "supported" and not nonempty(reference.get("locator"))):
            diagnostics.append("missing_reference_basis")
        if raw in versioned and reference.get("version_locator_checked") is not True:
            diagnostics.append("version_change_needs_locator_review")
        locator = reference.get("csl_locator", "")
        if locator and (not isinstance(locator, str) or re.search(r"[\[\]@;\r\n]", locator) or mode == "numeric"):
            diagnostics.append("locator_requires_compatible_csl_output")
        pair = (canonical, locator)
        if pair not in keys:
            keys.append(pair)
    return keys, sorted(set(diagnostics))


def claim_matches(manuscript, at, claim):
    if not nonempty(claim):
        return False
    while at > 0 and manuscript[at - 1] in " \t":
        at -= 1
    begin = at - len(claim)
    if begin < 0 or manuscript[begin:at] != claim:
        return False
    return not (begin and claim[0].isascii() and claim[0].isalnum()
                and re.fullmatch(r"[A-Za-z0-9_]", manuscript[begin - 1]))


def render(manuscript, library, plan, mode):
    if not nonempty(plan.get("case_id")):
        raise ValueError("case_id must be nonempty")
    clean, alias, versioned, merges, warnings = reconcile(library, plan.get("decisions", []))
    conflict_keys = {name for warning in warnings if warning["kind"] == "same_doi_conflict" for name in warning["ids"]}
    conflict_keys.update(warning["id"] for warning in warnings if warning["kind"] == "malformed_doi")
    specs = unique(plan["anchors"])
    found = list(markers(manuscript))
    repeats = Counter(m[0] for m in found)
    edits, held, chunks, order = [], [], [], {}
    pos = 0
    for identity, start, end, line in found:
        item = specs.get(identity)
        source = manuscript[start:end]
        review = []
        keys = []
        if not item:
            review.append("unknown_anchor")
        elif repeats[identity] != 1:
            review.append("duplicate_anchor")
        elif not claim_matches(manuscript, start, item.get("claim")):
            review.append("preceding_claim_does_not_match")
        else:
            keys, review = resolve_citation(item, clean, alias, versioned, conflict_keys, mode)

        chunks.append(manuscript[pos:start])
        if review:
            held.append({"id": identity, "line": line, "issues": review, "draft": item})
            chunks.append(source)
        else:
            for citekey, _ in keys:
                if citekey not in order:
                    order[citekey] = len(order) + 1
            if mode == "numeric":
                result = "[" + ", ".join(str(i) for i in sorted({order[k] for k, _ in keys})) + "]"
            else:
                result = "[" + "; ".join("@" + k + (", " + loc if loc else "") for k, loc in keys) + "]"
            chunks.append(result)
            edits.append({"id": identity, "line": line, "claim": item["claim"], "marker": result,
                          "records": [k for k, _ in keys], "basis": item["references"]})
        pos = end
    chunks.append(manuscript[pos:])
    held.extend({"id": identity, "issues": ["planned_anchor_not_found"], "draft": item}
                for identity, item in specs.items() if identity not in repeats)
    retained = [e["id"] for e in edits if any(x["status"] == "retained" for x in e["basis"])]
    report = {
        "case_id": plan["case_id"], "status": "review_needed" if held or warnings or retained else "resolved",
        "manuscript_sha256": hashlib.sha256(manuscript.encode("utf-8")).hexdigest(),
        "mode": mode, "citations": edits, "held": held, "merges": merges, "library_warnings": warnings,
        "first_appearance_order": [{"key": name, "index": number} for name, number in order.items()],
        "uncited_keys": sorted(set(clean) - set(order)),
        "needs_semantic_review": retained,
    }
    return "".join(chunks), [clean[name] for name in order], report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manuscript")
    parser.add_argument("library", help="CSL JSON array")
    parser.add_argument("plan")
    parser.add_argument("output", help="new directory for manuscript, CSL JSON and audit")
    parser.add_argument("--mode", choices=("numeric", "pandoc"), default="pandoc")
    args = parser.parse_args()
    try:
        with Path(args.manuscript).open(encoding="utf-8", newline="") as stream:
            draft = stream.read()
        edited, refs, report = render(draft, load(args.library), load(args.plan), args.mode)
        out = Path(args.output)
        out.mkdir(parents=True, exist_ok=False)
        with (out / "manuscript.md").open("w", encoding="utf-8", newline="") as stream:
            stream.write(edited)
        write(out / "references.json", refs)
        write(out / "report.json", report)
        print(json.dumps({"status": report["status"], "citations": len(report["citations"]),
                          "references": len(refs), "held": len(report["held"]),
                          "merges": len(report["merges"])}))
    except (KeyError, ValueError, OSError, AttributeError, TypeError) as error:
        parser.exit(2, f"citereg: {error}\n")


if __name__ == "__main__":
    main()
