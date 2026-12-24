"""Check that every dbt marts model is fully documented and keyed.

Reads target/manifest.json from `dbt compile` and checks each model under
models/marts/:

  1. The model has a description.
  2. Every column the model selects is listed in the YAML with a description.
  3. Every column listed in the YAML is still selected by the model.
  4. The model has a tested primary key: either one column with `unique` and
     `not_null` tests, or a `dbt_utils.unique_combination_of_columns` test
     with `not_null` on every column in the combination.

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


def has_primary_key(manifest: dict, model_id: str) -> bool:
    """True if a unique column, or unique combination of columns, is never null."""
    unique_keys: list[set[str]] = []
    not_null: set[str] = set()
    for node in manifest["nodes"].values():
        if node["resource_type"] != "test" or node.get("attached_node") != model_id:
            continue
        metadata = node.get("test_metadata") or {}
        name = metadata.get("name")
        column = node.get("column_name")
        if name == "unique" and column:
            unique_keys.append({column.lower()})
        elif name == "not_null" and column:
            not_null.add(column.lower())
        elif name == "unique_combination_of_columns":
            columns = metadata.get("kwargs", {}).get("combination_of_columns", [])
            unique_keys.append({c.lower() for c in columns})
    return any(key and key <= not_null for key in unique_keys)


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

    if not has_primary_key(manifest, model_id):
        problems.append(
            "no tested primary key: needs unique + not_null on a column, or "
            "unique_combination_of_columns with not_null on each of its columns"
        )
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
