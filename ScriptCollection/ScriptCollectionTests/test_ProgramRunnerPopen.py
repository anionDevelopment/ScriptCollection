import errno
import os
import sys
import unittest
from unittest.mock import patch
from ..ScriptCollection.ProgramRunnerPopen import ProgramRunnerPopen


class StdinWhichFailsOnWrite:
    """Simulates the standard-input of a program whose write fails with the given error."""
    error: OSError = None
    closed: bool = False

    def __init__(self, error: OSError):
        self.error = error

    def write(self, data: bytes) -> int:
        raise self.error

    def close(self) -> None:
        self.closed = True


class ProgramRunnerPopenTests(unittest.TestCase):

    def test_started_python_program_can_write_non_ascii_output_independent_of_the_encoding_of_the_system(self) -> None:
        # arrange
        runner = ProgramRunnerPopen()
        with patch.dict(os.environ, {"PYTHONIOENCODING": "cp1252"}):

            # act
            exit_code, stdout, _, _ = runner.run_program_argsasarray(sys.executable, ["-c", "print(chr(0x2713))"])

        # assert
        self.assertEqual(0, exit_code)
        self.assertEqual(chr(0x2713), stdout.strip())

    def test_encoding_which_is_given_by_the_caller_is_used(self) -> None:
        # arrange
        runner = ProgramRunnerPopen()

        # act
        exit_code, stdout, _, _ = runner.run_program_argsasarray(sys.executable, ["-c", "import sys; print(sys.stdout.encoding)"], env_vars={"PYTHONIOENCODING": "cp1252"})

        # assert
        self.assertEqual(0, exit_code)
        self.assertEqual("cp1252", stdout.strip())

    def test_stdin_input_is_passed_to_the_standard_input_of_the_program(self) -> None:
        # arrange
        runner = ProgramRunnerPopen()

        # act
        exit_code, stdout, _, _ = runner.run_program_argsasarray(sys.executable, ["-c", "import sys; print(sys.stdin.read())"], stdin_input="my-secret-value")

        # assert
        self.assertEqual(0, exit_code)
        self.assertEqual("my-secret-value", stdout.strip())

    def test_stdin_input_which_is_larger_than_the_pipe_buffer_does_not_block(self) -> None:
        # arrange
        runner = ProgramRunnerPopen()
        stdin_input = "x" * (4 * 1024 * 1024)
        # The program echoes its input chunk by chunk, so it writes output before it read its whole input.
        program = "import sys\nwhile True:\n    chunk = sys.stdin.read(65536)\n    if len(chunk) == 0:\n        break\n    sys.stdout.write(chunk)\n"

        # act
        exit_code, stdout, _, _ = runner.run_program_argsasarray(sys.executable, ["-c", program], stdin_input=stdin_input)

        # assert
        self.assertEqual(0, exit_code)
        self.assertEqual(len(stdin_input), len(stdout))

    def test_stdin_input_can_not_be_combined_with_interactive(self) -> None:
        # arrange
        runner = ProgramRunnerPopen()

        # act & assert
        with self.assertRaises(ValueError):
            runner.run_program_argsasarray(sys.executable, ["-c", "pass"], interactive=True, stdin_input="my-secret-value")

    def test_program_which_terminates_without_reading_its_stdin_input_returns_its_result(self) -> None:
        # arrange
        runner = ProgramRunnerPopen()
        stdin_input = "x" * (4 * 1024 * 1024)

        # act
        exit_code, stdout, _, _ = runner.run_program_argsasarray(sys.executable, ["-c", "print('done')"], stdin_input=stdin_input)

        # assert
        self.assertEqual(0, exit_code)
        self.assertEqual("done", stdout.strip())

    def test_writing_stdin_input_to_a_terminated_program_on_windows_is_not_an_error(self) -> None:
        # arrange
        stdin = StdinWhichFailsOnWrite(OSError(errno.EINVAL, "Invalid argument"))

        # act
        ProgramRunnerPopen._ProgramRunnerPopen__write_to_stdin(stdin, "my-secret-value")

        # assert
        self.assertTrue(stdin.closed)

    def test_writing_stdin_input_raises_an_error_which_is_not_caused_by_a_terminated_program(self) -> None:
        # arrange
        stdin = StdinWhichFailsOnWrite(OSError(errno.EIO, "Input/output error"))

        # act & assert
        with self.assertRaises(OSError):
            ProgramRunnerPopen._ProgramRunnerPopen__write_to_stdin(stdin, "my-secret-value")
        self.assertTrue(stdin.closed)
