import errno
import os
import sys
from subprocess import DEVNULL, PIPE, Popen
from threading import Thread
from typing import IO
from .GeneralUtilities import GeneralUtilities
from .ProgramRunnerBase import ProgramRunnerBase


class ProgramRunnerPopen(ProgramRunnerBase):

    def __get_process_start_information(self, program: str, arguments_as_array: list[str], env_vars: dict) -> tuple[list[str], dict]:
        """Returns the argument-list and the environment with which the given program is started."""
        arguments_for_process = [program]
        arguments_for_process.extend(arguments_as_array)
        # "shell=True" is not allowed because it is not recommended and also something like
        # "ScriptCollectionCore().run_program('curl', 'https://example.com/dataset?id=1&format=json')"
        # would not be possible anymore because the ampersand will be treated as shell-command.
        # Always pass an explicit environment (instead of inheriting os.environ implicitly) so that relative
        # temp-folder-environment-variables - which some Linux-build-containers set - are normalized to an absolute path.
        # Otherwise spawned child-processes (e.g. .NET-tools resolving Path.GetTempPath()) would create temp-content
        # relative to their working-directory (e.g. a leftover 'tmp/<guid>'-folder inside a codeunit-folder).
        base_environment = GeneralUtilities._internal_with_absolute_temp_folder_environment_variables(os.environ)
        # A started python-program has to write UTF-8, because its output is read through a pipe, for which python would otherwise use the
        # encoding of the system-locale (e.g. cp1252 on Windows) and fail on characters which this encoding does not know. Only the
        # standard-streams are affected, not the encoding of files. The variable is inherited by the child-processes of the program.
        encoding_environment = {"PYTHONIOENCODING": "utf-8"}
        env = {**base_environment, **encoding_environment, **(env_vars if env_vars is not None else {})}
        return arguments_for_process, env

    @GeneralUtilities.check_arguments
    def run_program_argsasarray_async_helper(self, program: str, arguments_as_array: list[str] = [], working_directory: str = None, custom_argument: object = None, interactive: bool = False, env_vars: dict = None, stdin_input: str = None) -> Popen:
        GeneralUtilities.assert_condition(not (interactive and stdin_input is not None), "interactive and stdin_input can not be combined because both use the standard-input of the program.")
        arguments_for_process, env = self.__get_process_start_information(program, arguments_as_array, env_vars)
        try:
            # The output is read as bytes (no text=True) and decoded by the reader using GeneralUtilities.decode_program_output.
            # With text=True Python would decode it using the encoding of the system-locale (e.g. cp1252 on Windows), but most
            # programs (e.g. git) write UTF-8, so non-ascii-characters (e.g. umlauts in author-names) would be garbled.
            if interactive:
                result = Popen(arguments_for_process, cwd=working_directory, stdout=PIPE, stderr=PIPE, shell=False, stdin=sys.stdin, env=env)  # pylint: disable=consider-using-with
            elif stdin_input is not None:
                result = Popen(arguments_for_process, cwd=working_directory, stdout=PIPE, stderr=PIPE, shell=False, stdin=PIPE, env=env)  # pylint: disable=consider-using-with
            else:
                result = Popen(arguments_for_process, cwd=working_directory, stdout=PIPE, stderr=PIPE, shell=False, env=env)  # pylint: disable=consider-using-with
        except FileNotFoundError as fileNotFoundError:
            raise FileNotFoundError(f"Starting '{program}' in '{working_directory}' resulted in a FileNotFoundError: '{str(fileNotFoundError)}'")
        except NotADirectoryError as notADirectoryError:
            raise NotADirectoryError(f"Starting '{program}' in '{working_directory}' resulted in a NotADirectoryError: '{str(notADirectoryError)}'")
        if stdin_input is not None:
            # The input is written in a separate thread because the caller reads stdout and stderr only after this function returned:
            # if the input is larger than the pipe-buffer and the program writes output before it read its whole input, then writing
            # the input in this thread would block forever.
            # The handle is removed from the process-object so that the writer-thread is its only user: otherwise Popen.communicate
            # and Popen.__exit__ would close it as well, possibly while the writer-thread still writes to it.
            stdin: IO = result.stdin
            result.stdin = None
            Thread(target=ProgramRunnerPopen.__write_to_stdin, args=(stdin, stdin_input), daemon=True).start()
        return result

    @staticmethod
    def __write_to_stdin(stdin: IO, stdin_input: str) -> None:
        """Writes the given input UTF-8-encoded to the given standard-input of a program and closes it, so that the program gets an end-of-file.
        If the program terminated without reading its whole input then the remaining input is discarded; its exit-code and its output are
        evaluated by the caller."""
        try:
            stdin.write(stdin_input.encode("utf-8"))
        except OSError as error:
            ProgramRunnerPopen.__raise_if_error_is_not_caused_by_terminated_program(error)
        finally:
            try:
                stdin.close()
            except OSError as error:
                ProgramRunnerPopen.__raise_if_error_is_not_caused_by_terminated_program(error)

    @staticmethod
    def __raise_if_error_is_not_caused_by_terminated_program(error: OSError) -> None:
        """Writing to the standard-input of a program which already terminated raises a BrokenPipeError, on Windows an OSError with
        errno EINVAL (subprocess.Popen.communicate handles both cases in the same way). Every other error is raised again."""
        if isinstance(error, BrokenPipeError) or error.errno == errno.EINVAL:
            return
        raise error

    # Return-values program_runner: Exitcode, StdOut, StdErr, Pid
    @GeneralUtilities.check_arguments
    def wait(self, process: Popen, custom_argument: object) -> tuple[int, str, str, int]:
        pid = process.pid
        stdout, stderr = process.communicate()
        exit_code = process.wait()
        stdout = GeneralUtilities.decode_program_output(stdout).replace('\r', '')
        stderr = GeneralUtilities.decode_program_output(stderr).replace('\r', '')
        result = (exit_code, stdout, stderr, pid)
        return result

    @GeneralUtilities.check_arguments
    def run_program_argsasarray(self, program: str, arguments_as_array: list[str] = [], working_directory: str = None, custom_argument: object = None, interactive: bool = False, env_vars: dict = None, stdin_input: str = None) -> tuple[int, str, str, int]:
        process: Popen = self.run_program_argsasarray_async_helper(program, arguments_as_array, working_directory, custom_argument, interactive, env_vars, stdin_input)
        return self.wait(process, custom_argument)

    @GeneralUtilities.check_arguments
    def run_program(self, program: str, arguments: str = "", working_directory: str = None, custom_argument: object = None, interactive: bool = False, env_vars: dict = None) -> tuple[int, str, str, int]:
        return self.run_program_argsasarray(program, GeneralUtilities.arguments_to_array(arguments), working_directory, custom_argument, interactive, env_vars)

    @GeneralUtilities.check_arguments
    def run_program_argsasarray_async(self, program: str, arguments_as_array: list[str] = [], working_directory: str = None, custom_argument: object = None, interactive: bool = False, env_vars: dict = None) -> int:
        """Starts a program which keeps running after this function returned and returns its process-id.

The standard-output and the standard-error of the started program are discarded instead of being connected to a pipe.
A program which is started asynchronously is started to keep running, but nobody reads the pipes of such a program:
it would be stopped by the operating-system as soon as the pipe is full, and it would be terminated as soon as this
process ends and closes its end of the pipe. Both would end the program although it is supposed to outlive the caller."""
        arguments_for_process, env = self.__get_process_start_information(program, arguments_as_array, env_vars)
        try:
            if interactive:
                process = Popen(arguments_for_process, cwd=working_directory, stdout=DEVNULL, stderr=DEVNULL, shell=False, text=True, stdin=sys.stdin, env=env)  # pylint: disable=consider-using-with
            else:
                process = Popen(arguments_for_process, cwd=working_directory, stdout=DEVNULL, stderr=DEVNULL, shell=False, text=True, env=env)  # pylint: disable=consider-using-with
        except FileNotFoundError as fileNotFoundError:
            raise FileNotFoundError(f"Starting '{program}' in '{working_directory}' resulted in a FileNotFoundError: '{str(fileNotFoundError)}'")
        except NotADirectoryError as notADirectoryError:
            raise NotADirectoryError(f"Starting '{program}' in '{working_directory}' resulted in a NotADirectoryError: '{str(notADirectoryError)}'")
        return process.pid

    @GeneralUtilities.check_arguments
    def run_program_async(self, program: str, arguments: str = "", working_directory: str = None, custom_argument: object = None, interactive: bool = False, env_vars: dict = None) -> int:
        return self.run_program_argsasarray_async(program, GeneralUtilities.arguments_to_array(arguments), working_directory, custom_argument, interactive, env_vars)

    @GeneralUtilities.check_arguments
    def will_be_executed_locally(self) -> bool:
        return True
