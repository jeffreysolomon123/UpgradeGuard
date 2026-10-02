import os
import tree_sitter_javascript as tsjavascript
from tree_sitter import Language, Parser

_JS_LANGUAGE = Language(tsjavascript.language())
_parser = Parser(_JS_LANGUAGE)


def find_js_files(root_dir: str) -> list[str]:
    """
    Walk a directory and collect JS/JSX/TS/TSX files, skipping
    directories that aren't real source code.
    """
    skip_dirs = {"node_modules", ".git", "dist", "build", ".next", "venv"}
    valid_extensions = (".js", ".jsx", ".ts", ".tsx")

    files = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        for filename in filenames:
            if filename.endswith(valid_extensions):
                files.append(os.path.join(dirpath, filename))

    return files


def parse_file(filepath: str):
    """Parse a single file into a tree-sitter syntax tree."""
    with open(filepath, "r", encoding="utf-8") as f:
        source = f.read()

    tree = _parser.parse(bytes(source, "utf-8"))
    return tree, source


def extract_imports(tree, source: str, package_name: str) -> list[str]:
    """
    Walk the AST and find imports from a specific package — both
    named imports (import { x } from 'pkg') and default imports
    (import x from 'pkg'). Returns the list of local names bound
    to that package, so later steps can find where they're used.
    """
    imported_names = []

    def walk(node):
        if node.type == "import_statement":
            source_node = node.child_by_field_name("source")
            if source_node:
                imported_module = source.encode("utf-8")[source_node.start_byte:source_node.end_byte].decode("utf-8")
                imported_module = imported_module.strip("'\"")

                if imported_module == package_name:
                    for child in node.children:
                        if child.type == "import_clause":
                            for sub in child.children:
                                # Default import: import mongoose from 'mongoose'
                                if sub.type == "identifier":
                                    name = source.encode("utf-8")[sub.start_byte:sub.end_byte].decode("utf-8")
                                    imported_names.append(name)

                                # Named imports: import { Schema } from 'mongoose'
                                elif sub.type == "named_imports":
                                    for spec in sub.children:
                                        if spec.type == "import_specifier":
                                            name_node = spec.child_by_field_name("name")
                                            if name_node:
                                                name = source.encode("utf-8")[name_node.start_byte:name_node.end_byte].decode("utf-8")
                                                imported_names.append(name)

        for child in node.children:
            walk(child)

    walk(tree.root_node)
    return imported_names

def extract_call_sites(tree, source: str, imported_names: list[str]) -> list[dict]:
    """
    Walk the AST and find every call involving one of the imported names,
    covering two patterns:
      - direct calls: arc(...)
      - member-expression calls: mongoose.connect(...), new mongoose.Schema(...)
    Captures the line number and any object-literal parameter keys used.
    """
    call_sites = []

    def get_text(node) -> str:
        return source.encode("utf-8")[node.start_byte:node.end_byte].decode("utf-8")

    def get_param_keys(node) -> list[str]:
        param_keys = []
        args_node = node.child_by_field_name("arguments")
        if args_node:
            for arg in args_node.children:
                if arg.type == "object":
                    for pair in arg.children:
                        if pair.type == "pair":
                            key_node = pair.child_by_field_name("key")
                            if key_node:
                                param_keys.append(get_text(key_node))
        return param_keys

    def walk(node):
        # Direct call: arc(...)
        if node.type == "call_expression":
            func_node = node.child_by_field_name("function")

            if func_node and func_node.type == "identifier":
                func_name = get_text(func_node)
                if func_name in imported_names:
                    call_sites.append({
                        "function_called": func_name,
                        "line": func_node.start_point[0] + 1,
                        "param_keys_used": get_param_keys(node),
                    })

            # Member-expression call: mongoose.connect(...)
            elif func_node and func_node.type == "member_expression":
                object_node = func_node.child_by_field_name("object")
                property_node = func_node.child_by_field_name("property")

                if object_node and property_node and object_node.type == "identifier":
                    object_name = get_text(object_node)
                    if object_name in imported_names:
                        method_name = get_text(property_node)
                        call_sites.append({
                            "function_called": f"{object_name}.{method_name}",
                            "line": object_node.start_point[0] + 1,
                            "param_keys_used": get_param_keys(node),
                        })

        # Also handle `new mongoose.Schema(...)` — the call is wrapped in new_expression
        if node.type == "new_expression":
            constructor_node = node.child_by_field_name("constructor")

            if constructor_node and constructor_node.type == "member_expression":
                object_node = constructor_node.child_by_field_name("object")
                property_node = constructor_node.child_by_field_name("property")

                if object_node and property_node and object_node.type == "identifier":
                    object_name = get_text(object_node)
                    if object_name in imported_names:
                        method_name = get_text(property_node)
                        call_sites.append({
                            "function_called": f"new {object_name}.{method_name}",
                            "line": object_node.start_point[0] + 1,
                            "param_keys_used": get_param_keys(node),
                        })

        for child in node.children:
            walk(child)

    walk(tree.root_node)
    return call_sites


# Packages with a targeted re-check, and the config files to look for.
# Intentionally small and explicit — extend per-package as needed.
CONFIG_FILE_MAP = {
    "dotenv": [".env", ".env.example", ".env.sample"],
}


def has_targeted_recheck_available(package_name: str) -> bool:
    """Whether a targeted re-check exists for this package at all."""
    return package_name in CONFIG_FILE_MAP


def find_related_config_files(codebase_path: str, package_name: str) -> str | None:
    """
    For certain packages, a targeted re-check means looking for a
    specific config file that static call-site analysis can't see
    into. This is intentionally small and explicit per-package,
    rather than a generic 'read everything' fallback — we only
    look for files that are actually relevant to the package in question.
    """
    candidates = CONFIG_FILE_MAP.get(package_name)
    if not candidates:
        return None

    for filename in candidates:
        filepath = os.path.join(codebase_path, filename)
        if os.path.exists(filepath):
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    content = f.read()
                return f"Found {filename}:\n{content[:1000]}"  # cap size, same pattern as elsewhere
            except Exception:
                continue

    return "No .env, .env.example, or .env.sample file found in the repo root."
