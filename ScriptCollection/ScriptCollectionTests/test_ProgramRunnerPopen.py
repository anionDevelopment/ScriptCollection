import os
import sys
import unittest
from unittest.mock import patch
from ..ScriptCollection.ProgramRunnerPopen import ProgramRunnerPopen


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
