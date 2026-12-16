"""Added tests: cases chosen because they separate the sample implementations.

Every expected output follows from the specification rules alone, and the
benchmark reference solution passes all of them."""

from __future__ import annotations

from pathlib import Path

import pytest

try:
    from .helpers import assert_success_and_output, run_l2m, write_tex
except ImportError:  # pragma: no cover - snapshot harness import mode
    from helpers import assert_success_and_output, run_l2m, write_tex


def _check(entrypoint_argv, tmp_path, name, tex, args, expected):
    source = write_tex(tmp_path, f"{name}.tex", tex)
    result = run_l2m(entrypoint_argv, source, *args, cwd=tmp_path)
    assert_success_and_output(result, tmp_path / f"{name}.md", expected)


MATH_INSIDE_MKDOCS = [
    pytest.param('\\begin{definition}\nLead\n\\[a+b\\]\nTail\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    Lead\n    $$\n    a+b\n    $$\n    Tail', id='definition_mkdocs__math_on_own_line'),
    pytest.param('\\begin{definition}\nLead\nAvant\\[a+b\\]apres\nTail\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    Lead\n    Avant\n    $$\n    a+b\n    $$\n    apres\n    Tail', id='definition_mkdocs__math_sharing_a_line'),
    pytest.param('\\begin{definition}\nLead\n\\[\na+b\n\\]\nTail\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    Lead\n    $$\n    a+b\n    $$\n    Tail', id='definition_mkdocs__math_over_several_lines'),
    pytest.param('\\begin{solution}\nLead\n\\[a+b\\]\nTail\n\\end{solution}\n', ['--mkdocs'], '!!!tip "Solution:"\n\n    Lead\n    $$\n    a+b\n    $$\n    Tail', id='solution_mkdocs__math_on_own_line'),
    pytest.param('\\begin{solution}\nLead\nAvant\\[a+b\\]apres\nTail\n\\end{solution}\n', ['--mkdocs'], '!!!tip "Solution:"\n\n    Lead\n    Avant\n    $$\n    a+b\n    $$\n    apres\n    Tail', id='solution_mkdocs__math_sharing_a_line'),
    pytest.param('\\begin{solution}\nLead\n\\[\na+b\n\\]\nTail\n\\end{solution}\n', ['--mkdocs'], '!!!tip "Solution:"\n\n    Lead\n    $$\n    a+b\n    $$\n    Tail', id='solution_mkdocs__math_over_several_lines'),
    pytest.param('\\begin{exercice}[Titre][3]\nLead\n\\[a+b\\]\nTail\n\\end{exercice}\n', ['--mkdocs'], '!!!info "Exercice 1: Titre /3 points"\n\n    Lead\n    $$\n    a+b\n    $$\n    Tail', id='exercice_mkdocs__math_on_own_line'),
    pytest.param('\\begin{exercice}[Titre][3]\nLead\nAvant\\[a+b\\]apres\nTail\n\\end{exercice}\n', ['--mkdocs'], '!!!info "Exercice 1: Titre /3 points"\n\n    Lead\n    Avant\n    $$\n    a+b\n    $$\n    apres\n    Tail', id='exercice_mkdocs__math_sharing_a_line'),
    pytest.param('\\begin{exercice}[Titre][3]\nLead\n\\[\na+b\n\\]\nTail\n\\end{exercice}\n', ['--mkdocs'], '!!!info "Exercice 1: Titre /3 points"\n\n    Lead\n    $$\n    a+b\n    $$\n    Tail', id='exercice_mkdocs__math_over_several_lines'),
    pytest.param('\\begin{definition}\n\\begin{solution}\nLead\n\\[a+b\\]\nTail\n\\end{solution}\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    !!!tip "Solution:"\n    \n        Lead\n        $$\n        a+b\n        $$\n        Tail', id='solution_in_definition_mkdocs__math_on_own_line'),
    pytest.param('\\begin{definition}\n\\begin{solution}\nLead\nAvant\\[a+b\\]apres\nTail\n\\end{solution}\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    !!!tip "Solution:"\n    \n        Lead\n        Avant\n        $$\n        a+b\n        $$\n        apres\n        Tail', id='solution_in_definition_mkdocs__math_sharing_a_line'),
    pytest.param('\\begin{definition}\n\\begin{solution}\nLead\n\\[\na+b\n\\]\nTail\n\\end{solution}\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    !!!tip "Solution:"\n    \n        Lead\n        $$\n        a+b\n        $$\n        Tail', id='solution_in_definition_mkdocs__math_over_several_lines'),
    pytest.param('\\begin{definition}\n\\begin{enumerate}\n\\item Lead\n\\[a+b\\]\nTail\n\\item Fin\n\\end{enumerate}\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    **1.** Lead\n    $$\n    a+b\n    $$\n    Tail\n    \n    **2.** Fin', id='enumerate_item_in_definition_mkdocs__math_on_own_line'),
    pytest.param('\\begin{definition}\n\\begin{enumerate}\n\\item Lead\nAvant\\[a+b\\]apres\nTail\n\\item Fin\n\\end{enumerate}\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    **1.** Lead\n    Avant\n    $$\n    a+b\n    $$\n    apres\n    Tail\n    \n    **2.** Fin', id='enumerate_item_in_definition_mkdocs__math_sharing_a_line'),
    pytest.param('\\begin{definition}\n\\begin{enumerate}\n\\item Lead\n\\[\na+b\n\\]\nTail\n\\item Fin\n\\end{enumerate}\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    **1.** Lead\n    $$\n    a+b\n    $$\n    Tail\n    \n    **2.** Fin', id='enumerate_item_in_definition_mkdocs__math_over_several_lines'),
]

@pytest.mark.functionality
@pytest.mark.parametrize(("tex", "args", "expected"), MATH_INSIDE_MKDOCS)
def test_display_math_inside_mkdocs_block(
    entrypoint_argv: list[str], tmp_path: Path, request: pytest.FixtureRequest,
    tex: str, args: list[str], expected: str,
) -> None:
    """Display math inside a MkDocs admonition keeps the four-space prefix on every line."""
    _check(entrypoint_argv, tmp_path, request.node.callspec.id, tex, args, expected)


UNKNOWN_ENV_INSIDE_MKDOCS = [
    pytest.param('\\begin{definition}\nLead\n\\begin{lemma}\nTexte\n\\end{lemma}\nTail\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    Lead\n    \\begin{lemma}\n    Texte\n    \\end{lemma}\n    Tail', id='definition_mkdocs__unknown_environment'),
    pytest.param('\\begin{solution}\nLead\n\\begin{lemma}\nTexte\n\\end{lemma}\nTail\n\\end{solution}\n', ['--mkdocs'], '!!!tip "Solution:"\n\n    Lead\n    \\begin{lemma}\n    Texte\n    \\end{lemma}\n    Tail', id='solution_mkdocs__unknown_environment'),
    pytest.param('\\begin{exercice}[Titre][3]\nLead\n\\begin{lemma}\nTexte\n\\end{lemma}\nTail\n\\end{exercice}\n', ['--mkdocs'], '!!!info "Exercice 1: Titre /3 points"\n\n    Lead\n    \\begin{lemma}\n    Texte\n    \\end{lemma}\n    Tail', id='exercice_mkdocs__unknown_environment'),
    pytest.param('\\begin{definition}\n\\begin{solution}\nLead\n\\begin{lemma}\nTexte\n\\end{lemma}\nTail\n\\end{solution}\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    !!!tip "Solution:"\n    \n        Lead\n        \\begin{lemma}\n        Texte\n        \\end{lemma}\n        Tail', id='solution_in_definition_mkdocs__unknown_environment'),
    pytest.param('\\begin{definition}\n\\begin{enumerate}\n\\item Lead\n\\begin{lemma}\nTexte\n\\end{lemma}\nTail\n\\item Fin\n\\end{enumerate}\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    **1.** Lead\n    \\begin{lemma}\n    Texte\n    \\end{lemma}\n    Tail\n    \n    **2.** Fin', id='enumerate_item_in_definition_mkdocs__unknown_environment'),
]

@pytest.mark.functionality
@pytest.mark.parametrize(("tex", "args", "expected"), UNKNOWN_ENV_INSIDE_MKDOCS)
def test_unknown_environment_inside_mkdocs_block(
    entrypoint_argv: list[str], tmp_path: Path, request: pytest.FixtureRequest,
    tex: str, args: list[str], expected: str,
) -> None:
    """An unknown environment inside a MkDocs admonition is content: every line gets the prefix."""
    _check(entrypoint_argv, tmp_path, request.node.callspec.id, tex, args, expected)


LINEBREAK_COMMAND = [
    pytest.param('\\textbf{First\\\\} after\n', [], '**First\\\\** after', id='textbf_argument_ends_with_linebreak'),
    pytest.param('\\emph{a\\\\} b\n', [], '_a\\\\_ b', id='emph_argument_ends_with_linebreak'),
    pytest.param('\\parbox{2cm}{x\\\\} y\n', [], 'x\\\\ y', id='parbox_argument_ends_with_linebreak'),
    pytest.param('Line one\\\\[2pt]\nLine two\n', [], 'Line one\\\\[2pt]\nLine two', id='linebreak_with_spacing'),
    pytest.param('\\textbf{x}\\\\[1em]\nsuite\n', [], '**x**\\\\[1em]\nsuite', id='linebreak_with_spacing_after_bold'),
    pytest.param('\\begin{enumerate}\n\\item Un\\\\[2pt]\n\\item Deux\n\\end{enumerate}\n', [], '**1.** Un\\\\[2pt]\n\n**2.** Deux', id='linebreak_with_spacing_in_item'),
    pytest.param('\\begin{definition}\n\\textbf{First\\\\} after\n\\end{definition}\n', ['--mkdocs'], '!!!tip "Definition"\n\n    **First\\\\** after', id='textbf_linebreak_inside_mkdocs_definition'),
    pytest.param('\\section{Titre\\\\}\n', [], '## Titre\\\\', id='section_argument_ends_with_linebreak'),
    pytest.param('\\def\\NL{\\\\}\n\\begin{document}\na\\NL b\n\\end{document}\n', [], '\na\\\\ b', id='def_macro_is_a_linebreak'),
    pytest.param('\\newcommand{\\br}{\\\\}\n\\begin{document}\nx\\br y\n\\end{document}\n', [], '\nx\\\\ y', id='newcommand_macro_is_a_linebreak'),
    pytest.param('\\[x\\\\[2pt]y\\]\n', [], '$$\nx\\\\[2pt]y\n$$', id='display_math_contains_linebreak_spacing'),
]

@pytest.mark.functionality
@pytest.mark.parametrize(("tex", "args", "expected"), LINEBREAK_COMMAND)
def test_linebreak_command_is_not_an_escape(
    entrypoint_argv: list[str], tmp_path: Path, request: pytest.FixtureRequest,
    tex: str, args: list[str], expected: str,
) -> None:
    """A LaTeX line break (two backslashes) does not escape the brace or bracket after it."""
    _check(entrypoint_argv, tmp_path, request.node.callspec.id, tex, args, expected)
