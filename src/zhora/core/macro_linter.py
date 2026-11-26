"""Linter de macros C (#define) y análisis de efectos colaterales usando Tree-Sitter AST."""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional, Tuple

import tree_sitter_c as tsc
from tree_sitter import Language, Parser, Node

from zhora.core.models import MacroIssue
from zhora.core.preprocesador import enmascarar_bloques_inactivos

_C_LANGUAGE: Optional[Language] = None
_PARSER: Optional[Parser] = None


def get_c_parser() -> Parser:
    global _C_LANGUAGE, _PARSER
    if _PARSER is None:
        _C_LANGUAGE = Language(tsc.language())
        _PARSER = Parser(_C_LANGUAGE)
    return _PARSER


_LITERAL = re.compile(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'")


def _usos_sin_proteger(param: str, cuerpo: str) -> int:
    """Cuenta los usos de `param` que un argumento con operadores de menor precedencia alteraría.

    Un uso está protegido si es el único contenido de unos paréntesis/corchetes o
    un argumento completo de una llamada (`(x)`, `f(x, y)`, `a[x]`). No se
    reportan los operandos de `#`/`##` (no admiten paréntesis) ni los de `++`/`--`
    (exigen un lvalue, así que un argumento con operadores no compilaría). La
    comprobación previa buscaba la subcadena `(x)` en el cuerpo: `(++x)` la
    incumplía y `((x) + x)` la cumplía pese a tener un uso sin proteger.
    """
    limpio = _LITERAL.sub(lambda m: " " * len(m.group()), cuerpo)
    limpio = re.sub(r"\\\r?\n", "  ", limpio)
    sin_proteger = 0
    for m in re.finditer(rf"\b{re.escape(param)}\b", limpio):
        antes = limpio[:m.start()].rstrip()
        despues = limpio[m.end():].lstrip()
        if antes.endswith("#") or despues.startswith("##"):
            continue
        if antes.endswith(("++", "--")) or despues.startswith(("++", "--")):
            continue
        previo, siguiente = antes[-1:], despues[:1]
        if previo and previo in "([," and siguiente and siguiente in ")],":
            continue
        sin_proteger += 1
    return sin_proteger


_DO_WHILE_0 = re.compile(r"^do\s*\{.*\}\s*while\s*\(\s*0\s*\)$", re.DOTALL)


def _sin_continuaciones(cuerpo: str) -> str:
    return re.sub(r"\\\r?\n", " ", cuerpo).strip()


def es_multisentencia(cuerpo: str) -> bool:
    """El cuerpo tiene más de una sentencia (`;` en el medio) o un bloque `{ }` suelto."""
    limpio = _LITERAL.sub(lambda m: " " * len(m.group()), _sin_continuaciones(cuerpo))
    if _DO_WHILE_0.match(limpio):
        return False
    return ";" in limpio.rstrip(";") or limpio.startswith("{")


def sugerir_inline(nombre: str, params: List[str], cuerpo: str) -> Optional[str]:
    """La función `static inline` equivalente a una macro de expresión (QoL #1088). Los tipos no
    se pueden deducir de la macro: se propone `int` y hay que ajustarlos."""
    limpio = _sin_continuaciones(cuerpo)
    if not params or "#" in limpio or ";" in limpio or "{" in limpio:
        return None
    expresion = limpio
    for p in params:
        expresion = re.sub(rf"\(\s*{re.escape(p)}\s*\)", p, expresion)
    if expresion.startswith("(") and expresion.endswith(")"):
        expresion = expresion[1:-1].strip()
    argumentos = ", ".join(f"int {p}" for p in params)
    return f"static inline int {nombre.lower()}({argumentos})  /* ajustá los tipos */\n{{\n    return {expresion};\n}}"


def lint_macro_definition(
    macro_name: str,
    params_str: str | None,
    body: str,
    file_path: str,
    line_no: int,
    raw_line: str
) -> List[MacroIssue]:
    """Analiza una definición de macro individual."""
    issues = []
    body_clean = body.strip()

    # Si es macro de guarda de inclusión, ignorar
    if not params_str and not body_clean:
        return []

    # ZH001: Macro con punto y coma final
    if body_clean.endswith(";"):
        issues.append(MacroIssue(
            code="ZH001",
            severity="ERROR",
            macro_name=macro_name,
            file_path=file_path,
            line_number=line_no,
            raw_macro=raw_line,
            message=f"La macro '{macro_name}' finaliza con punto y coma (';').",
            suggestion="Eliminá el punto y coma final del #define para evitar errores sintácticos al invocarla dentro de sentencias if/else."
        ))

    # ZH005 (QoL #1089): varias sentencias sin `do { ... } while (0)`
    if es_multisentencia(body_clean):
        issues.append(MacroIssue(
            code="ZH005",
            severity="ERROR",
            macro_name=macro_name,
            file_path=file_path,
            line_number=line_no,
            raw_macro=raw_line,
            message=f"La macro '{macro_name}' tiene varias sentencias sin 'do {{ ... }} while (0)': dentro de un if sin llaves solo la primera queda condicionada, y con un else no compila.",
            suggestion=f"Envolvé el cuerpo: #define {macro_name}{'(' + params_str + ')' if params_str is not None else ''} do {{ ... }} while (0)",
        ))

    # Si tiene parámetros (macro tipo función)
    if params_str is not None:
        params = [p.strip() for p in params_str.split(",") if p.strip()]
        body_no_literals = _LITERAL.sub(lambda m: " " * len(m.group()), body_clean)
        body_no_str_op = re.sub(r"#\s*[a-zA-Z_]\w*", " ", body_no_literals)

        for p in params:
            # Buscar si el parámetro aparece más de una vez fuera de literales y #p (riesgo de side effects: x++)
            occurrences = len(re.findall(rf'\b{re.escape(p)}\b', body_no_str_op))
            if occurrences > 1:
                issues.append(MacroIssue(
                    code="ZH002",
                    severity="WARNING",
                    macro_name=macro_name,
                    file_path=file_path,
                    line_number=line_no,
                    raw_macro=raw_line,
                    message=f"El parámetro '{p}' se evalúa {occurrences} veces en el cuerpo de la macro (riesgo de efectos de lado con 'x++').",
                    suggestion="Reemplazá la macro por una función 'static inline' o asegurate de que los argumentos se evalúen una única vez."
                ))

            # Verificar si no está encerrado entre paréntesis defensivos
            if _usos_sin_proteger(p, body_clean):
                issues.append(MacroIssue(
                    code="ZH003",
                    severity="ERROR",
                    macro_name=macro_name,
                    file_path=file_path,
                    line_number=line_no,
                    raw_macro=raw_line,
                    message=f"El parámetro '{p}' no está protegido con paréntesis defensivos en '{body_clean}'.",
                    suggestion=f"Escribí '({p})' en cada uso dentro del cuerpo de la macro para evitar alteraciones de precedencia de operadores."
                ))

        # ZH004: Cuerpo global de expresión matemática no protegido (solo en macros de expresión, no multisentencia ni do-while)
        es_do_while = bool(_DO_WHILE_0.match(_sin_continuaciones(body_no_literals)))
        if (
            not es_do_while
            and not es_multisentencia(body_clean)
            and any(op in body_no_literals for op in ['+', '-', '*', '/', '%', '<<', '>>', '&', '|', '^'])
            and not (body_clean.startswith("(") and body_clean.endswith(")"))
        ):
            issues.append(MacroIssue(
                code="ZH004",
                severity="WARNING",
                macro_name=macro_name,
                file_path=file_path,
                line_number=line_no,
                raw_macro=raw_line,
                message=f"El cuerpo completo de la macro '{macro_name}' no está envuelto en paréntesis externos.",
                suggestion=f"Envolvé toda la expresión en '(' y ')': #define {macro_name}(...) ({body_clean})"
            ))

    # Las macros de expresión riesgosas (ZH002 a ZH004) llevan la función equivalente (QoL #1088).
    if params_str is not None:
        inline = sugerir_inline(macro_name, [p.strip() for p in params_str.split(",") if p.strip()], body_clean)
        for issue in issues:
            if issue.code in ("ZH002", "ZH003", "ZH004"):
                issue.suggested_inline = inline

    return issues


def lint_file_macros(file_path: Path) -> List[MacroIssue]:
    """Escanea y audita todas las macros en un archivo C o H usando Tree-Sitter AST."""
    return escanear_macros(file_path)[0]


def escanear_macros(file_path: Path) -> Tuple[List[MacroIssue], int]:
    """Audita un archivo y devuelve (hallazgos, cantidad de macros `#define` analizadas)."""
    issues: List[MacroIssue] = []
    total = 0
    content = file_path.read_text(encoding="utf-8", errors="replace")

    try:
        from yutani.ts_queries import ejecutar_consulta, texto_nodo

        matches = ejecutar_consulta(
            content,
            "[(preproc_def) @macro (preproc_function_def) @macro]",
            filtrar_if0=True,
        )
        nodos_macro = [m["macro"][0] for m in matches if m.get("macro")]
        nodos_macro.sort(key=lambda n: n.start_byte)
    except ImportError:
        masked = enmascarar_bloques_inactivos(content)
        tree = get_c_parser().parse(masked.encode("utf-8"))
        nodos_macro = []

        def _traverse(node: Node) -> None:
            if node.type in ("preproc_def", "preproc_function_def"):
                nodos_macro.append(node)
            for child in node.children:
                _traverse(child)

        _traverse(tree.root_node)

        def texto_nodo(n: Optional[Node]) -> str:  # type: ignore[misc]
            return (n.text or b"").decode("utf-8", errors="replace") if n else ""

    for node in nodos_macro:
        total += 1
        hijos = node.children
        name_node = next((c for c in hijos if c.type == "identifier"), None)
        params_node = next((c for c in hijos if c.type == "preproc_params"), None)
        val_node = next((c for c in hijos if c.type == "preproc_arg"), None)

        macro_name = texto_nodo(name_node) or "ANON_MACRO"
        params_str = None
        if params_node:
            raw_p = texto_nodo(params_node).strip()
            if raw_p.startswith("(") and raw_p.endswith(")"):
                raw_p = raw_p[1:-1]
            params_str = raw_p

        body_str = texto_nodo(val_node)
        line_no = node.start_point.row + 1
        raw_line = texto_nodo(node)

        issues.extend(lint_macro_definition(
            macro_name, params_str, body_str, str(file_path), line_no, raw_line
        ))

    return issues, total
