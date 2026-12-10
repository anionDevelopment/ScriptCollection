import ast
import io
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch
from ..ScriptCollection.GeneralUtilities import GeneralUtilities

# Verifies the specification "console-output-encoding". The entry points are read from the source-code and are not executed,
# because executing an entry point which does not switch the streams would run the command.

_codeunit_folder = Path(__file__).resolve().parent.parent
_package_folder = _codeunit_folder / "ScriptCollection"
_required_call = "GeneralUtilities.reconfigure_standard_input_and_outputs()"

# Entry points which only write ASCII-text which is part of the source-code: name of the entry point -> reason.
_exceptions: dict[str, str] = {}


def _get_functions_of_commands() -> dict[str, ast.FunctionDef]:
    scripts = tomllib.loads((_codeunit_folder / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
    result: dict[str, ast.FunctionDef] = {}
    for target in scripts.values():
        module_name, function_name = target.split(":")
        module_file = _codeunit_folder.joinpath(*module_name.split(".")).with_suffix(".py")
        module = ast.parse(module_file.read_text(encoding="utf-8"))
        result[target] = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == function_name)
    return result


def _get_functions_of_script_classes() -> dict[str, ast.FunctionDef]:
    result: dict[str, ast.FunctionDef] = {}
    for module_file in (_package_folder / "TFCPS").rglob("*.py"):
        module = ast.parse(module_file.read_text(encoding="utf-8"))
        for class_node in (node for node in module.body if isinstance(node, ast.ClassDef) and node.name.endswith("_CLI")):
            for function in (node for node in class_node.body if isinstance(node, ast.FunctionDef)):
                if any(isinstance(node, ast.Attribute) and node.attr == "parse_args" for node in ast.walk(function)):
                    result[f"{class_node.name}.{function.name}"] = function
    return result


def _starts_with_required_call(function: ast.FunctionDef) -> bool:
    has_docstring = ast.get_docstring(function) is not None
    first_statement = function.body[1 if has_docstring else 0]
    return isinstance(first_statement, ast.Expr) and ast.unparse(first_statement) == _required_call


class TFCPSScriptEntryPointsTests(unittest.TestCase):

    def test_every_command_starts_with_switching_its_streams_to_utf8(self) -> None:
        # arrange
        functions = _get_functions_of_commands()

        # act
        missing = [name for name, function in functions.items() if name not in _exceptions and not _starts_with_required_call(function)]

        # assert
        self.assertGreater(len(functions), 0)
        self.assertEqual([], sorted(missing))

    def test_every_script_class_starts_with_switching_its_streams_to_utf8(self) -> None:
        # arrange
        functions = _get_functions_of_script_classes()

        # act
        missing = [name for name, function in functions.items() if name not in _exceptions and not _starts_with_required_call(function)]

        # assert
        self.assertGreater(len(functions), 0)
        self.assertEqual([], sorted(missing))

    def test_non_ascii_output_can_be_written_after_switching_the_streams(self) -> None:
        # arrange
        output_bytes = io.BytesIO()
        standard_input = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
        standard_output = io.TextIOWrapper(output_bytes, encoding="cp1252")
        standard_error = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
        with patch("sys.stdin", standard_input), patch("sys.stdout", standard_output), patch("sys.stderr", standard_error):

            # act
            GeneralUtilities.reconfigure_standard_input_and_outputs()
            standard_output.write("✓")
            standard_output.flush()

        # assert
        self.assertEqual("✓".encode("utf-8"), output_bytes.getvalue())
