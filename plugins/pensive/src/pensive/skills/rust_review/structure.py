"""Structural analysis for Rust review: macros, traits, const generics."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..rust_review_data import (
    CONST_GENERIC_STRUCT_RE,
    CONST_MAX_RE,
    DERIVE_MACRO_RE,
    DOC_COMMENT_RE,
    GENERIC_METHOD_RE,
    IMPL_FOR_RE,
    MACRO_RULES_RE,
    STATIC_METHOD_RE,
    TRAIT_DEF_RE,
    TRAIT_METHOD_RE,
)
from .line_cache import LineCacheMixin

if TYPE_CHECKING:
    import re

__all__ = ["StructureMixin"]


class StructureMixin(LineCacheMixin):
    """Mixin providing macro, trait, and const generic analysis."""

    def analyze_macros(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Analyze macro usage patterns.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with macro analysis
        """
        content = context.get_file_content(file_path)
        custom_macros = []
        derive_macros = []
        problematic_patterns = []

        lines = self._get_lines(content)
        for i, line in enumerate(lines):
            if DERIVE_MACRO_RE.search(line):
                derive_macros.append({"line": i + 1, "macros": line})

            macro_match = MACRO_RULES_RE.search(line)
            if macro_match:
                macro_name = macro_match.group(1)
                custom_macros.append({"line": i + 1, "name": macro_name})
                if "unsafe" in macro_name.lower() and not _has_doc_comment_before(
                    lines, i
                ):
                    problematic_patterns.append(
                        {
                            "line": i + 1,
                            "type": "undocumented_unsafe_macro",
                            "name": macro_name,
                            "description": ("Unsafe macro without documentation"),
                        }
                    )

            if "macro_rules!" in line:
                hidden_return = _hidden_return_issue(lines, i)
                if hidden_return is not None:
                    problematic_patterns.append(hidden_return)

        return {
            "custom_macros": custom_macros,
            "derive_macros": derive_macros,
            "problematic_patterns": problematic_patterns,
        }

    def analyze_traits(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Analyze trait implementations.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with trait analysis
        """
        content = context.get_file_content(file_path)
        trait_definitions: list[dict[str, Any]] = []
        object_safety_issues: list[dict[str, Any]] = []
        missing_methods: list[str] = []

        lines = self._get_lines(content)
        current_trait = None
        trait_methods: list[str] = []

        for i, line in enumerate(lines):
            trait_match = TRAIT_DEF_RE.search(line) if "impl" not in line else None
            if trait_match:
                current_trait = trait_match.group(1)
                trait_methods = []
                trait_definitions.append({"line": i + 1, "name": current_trait})

            if current_trait:
                method_match = TRAIT_METHOD_RE.search(line)
                if method_match:
                    trait_methods.append(method_match.group(1))
                    object_safety_issues.extend(
                        _object_safety_issues(line, i + 1, current_trait)
                    )

            if current_trait and line.strip() == "}":
                current_trait = None

        implementations = _trait_impls(lines)
        return {
            "trait_definitions": trait_definitions,
            "implementations": implementations,
            "object_safety_issues": object_safety_issues,
            "missing_methods": missing_methods,
        }

    def analyze_const_generics(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Analyze const generic usage.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with const generic analysis
        """
        content = context.get_file_content(file_path)
        const_generic_structs = []
        bounded_generics = []
        unconstrained_usage = []

        lines = self._get_lines(content)
        current_struct = None
        for i, line in enumerate(lines):
            struct_match = CONST_GENERIC_STRUCT_RE.search(line)
            if struct_match:
                current_struct = struct_match.group(1)
                struct_entry, unconstrained = _const_generic_struct(
                    lines, i, struct_match
                )
                const_generic_structs.append(struct_entry)
                if unconstrained is not None:
                    unconstrained_usage.append(unconstrained)
            if CONST_MAX_RE.search(line):
                bounded_generics.append(
                    {"line": i + 1, "description": "Const generic with bounds"}
                )
            if "PhantomData" in line and current_struct:
                unconstrained_usage.append(
                    {
                        "line": i + 1,
                        "struct": current_struct,
                        "issue": "PhantomData usage - may indicate unconstrained type",
                    }
                )

        return {
            "const_generic_structs": const_generic_structs,
            "bounded_generics": bounded_generics,
            "unconstrained_usage": unconstrained_usage,
        }


def _has_doc_comment_before(lines: list[str], index: int) -> bool:
    """Return True when any of the five lines above ``index`` is a doc comment."""
    return any(DOC_COMMENT_RE.search(lines[j]) for j in range(max(0, index - 5), index))


def _hidden_return_issue(lines: list[str], index: int) -> dict[str, Any] | None:
    """Return a finding for the first uncommented ``return`` in a macro.

    Scans the 20 lines starting at the ``macro_rules!`` line at ``index``.
    """
    for j in range(index, min(len(lines), index + 20)):
        if "return" in lines[j] and not lines[j].strip().startswith("//"):
            return {
                "line": j + 1,
                "type": "hidden_control_flow",
                "description": ("Macro contains hidden return statement"),
            }
    return None


def _object_safety_issues(line: str, line_num: int, trait: str) -> list[dict[str, Any]]:
    """Return the object-safety findings for one trait method line.

    A generic method and a static method returning a value without
    ``self`` each make the trait unusable as ``dyn Trait``.
    """
    issues: list[dict[str, Any]] = []
    if GENERIC_METHOD_RE.search(line):
        issues.append(
            {
                "line": line_num,
                "trait": trait,
                "issue": "Generic method - not object-safe",
            }
        )
    if STATIC_METHOD_RE.search(line) and "->" in line and "self" not in line:
        issues.append(
            {
                "line": line_num,
                "trait": trait,
                "issue": "Static method - not object-safe",
            }
        )
    return issues


def _const_param_used_in_body(lines: list[str], index: int, const_param: str) -> bool:
    """Return True when ``const_param`` appears inside its struct's body.

    A const generic is in scope for its struct's body, not an arbitrary
    10-line window. Scan from the declaration at ``index`` until the
    struct's braces close, so a const used late in a large struct is not
    falsely flagged as unconstrained.
    """
    depth = 0
    body_started = False
    for j in range(index, len(lines)):
        if j != index and const_param in lines[j]:
            return True
        for ch in lines[j]:
            if ch == "{":
                depth += 1
                body_started = True
            elif ch == "}":
                depth -= 1
        if body_started and depth <= 0:
            break
    return False


def _trait_impls(lines: list[str]) -> list[dict[str, Any]]:
    """Return each ``impl Trait for Type`` line with its trait and type."""
    implementations: list[dict[str, Any]] = []
    for i, line in enumerate(lines):
        impl_match = IMPL_FOR_RE.search(line)
        if impl_match:
            trait_name, type_name = impl_match.groups()
            implementations.append(
                {"line": i + 1, "trait": trait_name, "type": type_name}
            )
    return implementations


def _const_generic_struct(
    lines: list[str], index: int, struct_match: re.Match[str]
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Describe a const-generic struct and flag its parameter if unused.

    Returns the struct record, then an unconstrained-usage finding when
    the const parameter never appears in the struct's body, else None.
    """
    struct_name = struct_match.group(1)
    const_param = struct_match.group(2)
    entry = {"line": index + 1, "name": struct_name, "const_param": const_param}
    if _const_param_used_in_body(lines, index, const_param):
        return entry, None
    return entry, {
        "line": index + 1,
        "struct": struct_name,
        "issue": (f"Const generic {const_param} unconstrained"),
    }
