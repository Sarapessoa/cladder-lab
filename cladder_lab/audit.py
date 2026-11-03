"""Auditoria dos anexos. Lê XLSX diretamente, sem modificar a planilha."""

import csv
import io
import json
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict

from .dataset import digest, fetch_source, normalized_text, reasoning_available, require, write_json


NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def read_xlsx_records(path, expected_header):
    with zipfile.ZipFile(path) as archive:
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            strings = ["".join(item.itertext()) for item in root.findall("s:si", NS)]
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        sheet = workbook.find("s:sheets/s:sheet", NS)
        rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        target = next(item.attrib["Target"] for item in rels
                      if item.attrib["Id"] == sheet.attrib[f"{{{REL}}}id"])
        member = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
        root = ET.fromstring(archive.read(member))
        rows = []
        for row in root.findall("s:sheetData/s:row", NS):
            values = [""] * len(expected_header)
            for cell in row.findall("s:c", NS):
                letters = re.match(r"[A-Z]+", cell.attrib["r"])[0]
                index = 0
                for letter in letters:
                    index = index * 26 + ord(letter) - ord("A") + 1
                value = cell.findtext("s:v", default="", namespaces=NS)
                if cell.attrib.get("t") == "s":
                    value = strings[int(value)]
                elif cell.attrib.get("t") == "inlineStr":
                    value = "".join(cell.find("s:is", NS).itertext())
                require(cell.find("s:f", NS) is None, "Fórmula inesperada nos dados do XLSX")
                require(index <= len(values) or not value, "Coluna extra preenchida no XLSX")
                if index <= len(values):
                    values[index - 1] = value
            if any(values):
                rows.append(values)
    header_index = next((i for i, row in enumerate(rows[:5]) if row == expected_header), None)
    require(header_index is not None, "Cabeçalho oficial não encontrado no XLSX")
    return [dict(zip(expected_header, row)) for row in rows[header_index + 1:]], sheet.attrib["name"], header_index + 1


def audit_provided(config_path, raw_dir, reports_dir):
    config = json.loads(config_path.read_text(encoding="utf-8"))
    csv_bytes = fetch_source(config["sources"]["csv"], raw_dir, offline=True)
    official = list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
    provided = raw_dir / "provided"
    xlsx = provided / "cladder_data_set.xlsx"
    rows, sheet, header_row = read_xlsx_records(xlsx, list(official[0]))
    require(rows == official, "A planilha não coincide integralmente com o CSV oficial")
    previous = json.loads((provided / "cladder_900.json").read_text(encoding="utf-8-sig"))
    with (provided / "cladder_900.csv").open(encoding="utf-8-sig", newline="") as stream:
        previous_csv = list(csv.DictReader(stream))
    require(len(previous) == len(previous_csv), "Quantidade de linhas divergente entre JSON/CSV fornecidos")
    for a, b in zip(previous, previous_csv):
        require(str(a["question_id"]) == b["question_id"], "IDs divergentes entre JSON/CSV fornecidos")
        for key in ("background", "given_info", "question", "answer", "gold_graph", "mapping_details", "desc_id"):
            require(a[key] == b[key], f"JSON/CSV fornecidos divergem: {key}")
        for key, column in (("reasoning", "reasoning_json"), ("meta", "meta_json"), ("canonical_mapping", "canonical_mapping")):
            require(a[key] == (json.loads(b[column]) if b[column] else None), f"JSON/CSV fornecidos divergem: {key}")
    by_id = {row["id"]: row for row in official}
    by_text = defaultdict(list)
    for row in official:
        by_text[normalized_text(row["prompt"])].append(row)
    def previous_prompt(row):
        return normalized_text(" ".join(row[field] for field in ("background", "given_info", "question")))
    common_ids = [(row, by_id[str(row["question_id"])]) for row in previous if str(row["question_id"]) in by_id]
    result = {
        "sources": {path.name: {"sha256": digest(path.read_bytes()), "bytes": path.stat().st_size}
                    for path in sorted(provided.iterdir()) if path.is_file()},
        "xlsx": {"sheet": sheet, "header_row": header_row, "records": len(rows),
                 "exact_match_with_official_csv": True,
                 "unique_prompts": len(by_text), "duplicate_excess": len(rows) - len(by_text),
                 "question_property": dict(sorted(Counter(row["question_property"] for row in rows).items())),
                 "reasoning_missing": sum(not reasoning_available(row["reasoning"]) for row in rows),
                 "missing_reasoning_by_query": dict(Counter(row["query_type"] for row in rows if not reasoning_available(row["reasoning"])))},
        "previous_900": {"records": len(previous), "json_csv_match": True,
                         "unique_prompts": len({previous_prompt(row) for row in previous}),
                         "reasoning_missing": sum(not reasoning_available(row["reasoning"]) for row in previous),
                         "numerically_overlapping_ids": len(common_ids),
                         "same_prompt_among_overlapping_ids": sum(previous_prompt(a) == normalized_text(b["prompt"]) for a, b in common_ids),
                         "records_matched_by_text_in_official": sum(previous_prompt(row) in by_text for row in previous)},
        "notes": ["IDs dos anexos de 900 itens não podem ser usados para conciliação direta com v1.5.",
                  "Reasoning disponível indica presença de conteúdo, não correção matemática.",
                  "Anexos de 900 itens são referência histórica; não alimentam as partições oficiais."]
    }
    write_json(reports_dir / "provided_audit.json", result)
    return result
