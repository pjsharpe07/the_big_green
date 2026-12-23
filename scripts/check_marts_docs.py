"""Check that every dbt marts model is fully documented and keyed.

Reads target/manifest.json from `dbt compile` and checks each model under
models/marts/:

  1. The model has a description.
  2. Every column the model selects is listed in the YAML with a description.
  3. Every column listed in the YAML is still selected by the model.
  4. At least one column has both `unique` and `not_null` tests (primary key).

Selected columns come from parsing the compiled SQL, so no data is needed.
Marts must list their columns explicitly; `select *` can't be checked.

Usage: python scripts/check_marts_docs.py [path/to/manifest.json]
"""

import json
import sys
from pathlib import Path

import sqlglot
from sqlglot import exp

MARTS_PREFIX = "models/marts/"
DEFAULT_MANIFEST = Path("nwsl/target/manifest.json")


def selected_columns(compiled_sql: str) -> list[str]:
    """Output column names of the model's outermost SELECT."""
    tree = sqlglot.parse_one(compiled_sql, dialect="duckdb")
    select = tree if isinstance(tree, exp.Select) else tree.find(exp.Select)
    if select is None:
        raise ValueError("no SELECT found")
    if any(isinstance(e, exp.Star) or e.is_star for e in select.expressions):
        raise ValueError("uses select *; list the columns explicitly")
    names = select.named_selects
    if len(names) != len(select.expressions):
        raise ValueError("a selected expression has no name; add an alias")
    return [n.lower() for n in names]


def key_columns(manifest: dict, model_id: str) -> set[str]:
    """Columns that have both a unique and a not_null test."""
    tests: dict[str, set[str]] = {}
    for node in manifest["nodes"].values():
        if node["resource_type"] != "test" or node.get("attached_node") != model_id:
            continue
        name = (node.get("test_metadata") or {}).get("name")
        column = node.get("column_name")
        if column and name in ("unique", "not_null"):
            tests.setdefault(column.lower(), set()).add(name)
    return {c for c, names in tests.items() if names == {"unique", "not_null"}}


def check_model(manifest: dict, model_id: str, node: dict) -> list[str]:
    problems = []
    if not node.get("description", "").strip():
        problems.append("model has no description")

    documented = {
        name.lower(): col.get("description", "").strip()
        for name, col in node["columns"].items()
    }

    compiled = node.get("compiled_code")
    if not compiled:
        problems.append("no compiled SQL in manifest; run `dbt compile` first")
    else:
        try:
            selected = selected_columns(compiled)
        except (ValueError, sqlglot.errors.ParseError) as e:
            problems.append(f"can't read selected columns: {e}")
        else:
            for col in selected:
                if col not in documented:
                    problems.append(f"column `{col}` is not in the YAML")
                elif not documented[col]:
                    problems.append(f"column `{col}` has no description")
            for col in documented.keys() - set(selected):
                problems.append(
                    f"column `{col}` is in the YAML but not selected by the model"
                )

    if not key_columns(manifest, model_id):
        problems.append("no column has both unique and not_null tests")
    return problems


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_MANIFEST
    manifest = json.loads(path.read_text(encoding="utf-8"))

    marts = {
        uid: node
        for uid, node in manifest["nodes"].items()
        if node["resource_type"] == "model"
        and node["original_file_path"].replace("\\", "/").startswith(MARTS_PREFIX)
    }
    if not marts:
        print(f"No models found under {MARTS_PREFIX}; is this the right manifest?")
        return 1

    failed = 0
    for uid, node in sorted(marts.items()):
        problems = check_model(manifest, uid, node)
        if problems:
            failed += 1
            print(f"FAIL {node['name']} ({node['original_file_path']})")
            for p in problems:
                print(f"  - {p}")
        else:
            print(f"ok   {node['name']}")

    print(f"\n{len(marts) - failed}/{len(marts)} marts models pass.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
