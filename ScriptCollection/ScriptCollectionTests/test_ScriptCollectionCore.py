import os
import re
import sys
import time
from typing import NoReturn
import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
import uuid
import xml.etree.ElementTree as ET
from PIL import Image
from ..ScriptCollection.GeneralUtilities import GeneralUtilities
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore, TranslationState
from ..ScriptCollection.ProgramRunnerBase import ProgramRunnerBase
from ..ScriptCollection.ProgramRunnerSudo import SudoPopen


class BytesOutputPopen:
    """Simulates a popen-object of a program-runner whose stdout and stderr are bytes instead of readable text-streams."""
    returncode: int = 0
    pid: int = 0
    stdout: bytes = b"output"
    stderr: bytes = b""

    def poll(self) -> object:
        return self.returncode

    def kill(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        pass


class SimulatedRemoteProgramRunner(ProgramRunnerBase):  # pylint: disable=abstract-method
    """Simulates a program-runner which executes programs not locally, by returning a predefined result for every program-call.
    This test-double deliberately implements only the methods which are required by the testcases which use it."""
    popen_factory = None
    executed_calls: list[tuple[str, list[str], str]] = None

    def __init__(self, popen_factory):
        self.popen_factory = popen_factory
        self.executed_calls = []

    def run_program_argsasarray_async_helper(self, program: str, arguments_as_array: list[str] = [], working_directory: str = None, custom_argument: object = None, interactive: bool = False, env_vars: dict = None, stdin_input: str = None):
        self.executed_calls.append((program, arguments_as_array, stdin_input))
        return self.popen_factory()

    def will_be_executed_locally(self) -> bool:
        return False


class ScriptCollectionCoreTests(unittest.TestCase):

    encoding = "utf-8"
    testfileprefix = "testfile_"
    svg_namespace = "http://www.w3.org/2000/svg"

    @staticmethod
    def __create_scriptcollectioncore_with_isolated_configuration(configuration_folder: str) -> ScriptCollectionCore:
        """Returns a ScriptCollectionCore which reads the machine-wide configuration from the given folder instead of from the real
        configuration of the machine which runs this test. Both sources of that configuration have to be replaced: the
        configuration-folder of the current user and the folder a host mounts into a build-container, which has precedence over it
        (see ScriptCollectionCore.get_environment_variables_file_in_container). Replacing only the first one would leave a testcase
        depending on where it runs, because these testcases themselves run inside a build-container whose host mounted its real
        configuration into it."""
        result = ScriptCollectionCore()
        setattr(result, "get_scriptcollection_configuration_folder", lambda: configuration_folder)
        setattr(result, "get_environment_variables_file_in_container", lambda: os.path.join(configuration_folder, "NotMounted", "EnvironmentVariables.csv"))
        return result

    def test_get_docker_registry_credentials_from_environment_variables_returns_empty_list_when_nothing_is_declared(self) -> None:
        with tempfile.TemporaryDirectory() as configuration_folder:
            # arrange
            #the machine-wide configuration is isolated from the real one of the machine which runs this test, and the environment is
            #cleared, so that registries which are declared for real on this machine (for example the ones of the developer who runs
            #this test) do not leak into this test and make it non-deterministic.
            sc = ScriptCollectionCoreTests.__create_scriptcollectioncore_with_isolated_configuration(configuration_folder)
            with patch.dict(os.environ, {}, clear=True):

                # act
                actual_result = sc.get_docker_registry_credentials_from_environment_variables()

                # assert
                assert not actual_result

    def test_get_docker_registry_credentials_from_environment_variables_returns_declared_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as configuration_folder:
            # arrange
            sc = ScriptCollectionCoreTests.__create_scriptcollectioncore_with_isolated_configuration(configuration_folder)
            declarations = {
                "OCIRegistry_MyRegistry_Address": "https://myregistry.example.com",
                "OCIRegistry_MyRegistry_Username": "MyUser",
                "OCIRegistry_MyRegistry_Password": "MyPassword",
                "OCIRegistry_MyOtherRegistry_Address": "myotherregistry.example.com",
                "OCIRegistry_MyOtherRegistry_Username": "MyOtherUser",
                "OCIRegistry_MyOtherRegistry_Password": "MyOtherPassword",
            }
            with patch.dict(os.environ, declarations, clear=True):

                # act
                actual_result = sc.get_docker_registry_credentials_from_environment_variables()

                # assert
                #the scheme is removed because docker expects the address of a registry without it.
                assert actual_result == [("myotherregistry.example.com", "MyOtherUser", "MyOtherPassword"), ("myregistry.example.com", "MyUser", "MyPassword")]

    def test_get_docker_registry_credentials_from_environment_variables_skips_a_registry_whose_values_can_not_be_resolved(self) -> None:
        with tempfile.TemporaryDirectory() as configuration_folder:
            # arrange
            sc = ScriptCollectionCoreTests.__create_scriptcollectioncore_with_isolated_configuration(configuration_folder)
            declarations = {
                "OCIRegistry_IncompleteRegistry_Address": "incompleteregistry.example.com",
                "OCIRegistry_IncompleteRegistry_Username": "MyUser",
                "OCIRegistry_UsableRegistry_Address": "usableregistry.example.com",
                "OCIRegistry_UsableRegistry_Username": "MyOtherUser",
                "OCIRegistry_UsableRegistry_Password": "MyOtherPassword",
            }
            with patch.dict(os.environ, declarations, clear=True):

                # act
                actual_result = sc.get_docker_registry_credentials_from_environment_variables()

                # assert
                #the registries are machine-wide, so a declaration which can not be resolved here (its password is missing) must not break
                #a build which does not even need that registry; it is skipped with a warning and its images fall back to the upstream-registry.
                assert actual_result == [("usableregistry.example.com", "MyOtherUser", "MyOtherPassword")]

    def test_resolve_environment_variables_falls_back_to_the_environment_when_the_configured_source_is_not_available(self) -> None:
        with tempfile.TemporaryDirectory() as configuration_folder:
            # arrange
            #this is the situation inside a build-container: it gets the configuration-file of the host mounted, but not the secret-file
            #which an entry of that file points to (that file only exists on the host). The host resolved the value before it started the
            #container and forwarded it by name, so the environment is the remaining source.
            sc = ScriptCollectionCoreTests.__create_scriptcollectioncore_with_isolated_configuration(configuration_folder)
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(configuration_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "MyVariable;file;~/.pp/ASecretFileWhichOnlyExistsOnTheHost.txt",
            ])
            with patch.dict(os.environ, {"MyVariable": "TheValueForwardedByTheHost"}, clear=True):

                # act
                actual_result = sc.resolve_environment_variables(["MyVariable"], "a test")

                # assert
                assert actual_result == {"MyVariable": "TheValueForwardedByTheHost"}

    def test_resolve_environment_variables_throws_exception_when_neither_the_configured_source_nor_the_environment_is_available(self) -> None:
        with tempfile.TemporaryDirectory() as configuration_folder:
            # arrange
            sc = ScriptCollectionCoreTests.__create_scriptcollectioncore_with_isolated_configuration(configuration_folder)
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(configuration_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "MyVariable;file;~/.pp/ASecretFileWhichDoesNotExistAnywhere.txt",
            ])
            with patch.dict(os.environ, {}, clear=True):

                # act & assert
                #the fallback must not hide a value which is really unavailable: then the resolution still fails.
                with self.assertRaises(ValueError):
                    sc.resolve_environment_variables(["MyVariable"], "a test")

    def test_resolve_optional_environment_variables_resolves_only_the_defined_variables(self) -> None:
        with tempfile.TemporaryDirectory() as configuration_folder:
            # arrange
            sc = ScriptCollectionCoreTests.__create_scriptcollectioncore_with_isolated_configuration(configuration_folder)
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(configuration_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "VariableFromTheFile;literal;ValueFromTheFile",
            ])
            with patch.dict(os.environ, {"VariableFromTheEnvironment": "ValueFromTheEnvironment", "EmptyVariable": ""}, clear=True):

                # act
                actual_result = sc.resolve_optional_environment_variables(["VariableFromTheFile", "VariableFromTheEnvironment", "EmptyVariable", "UndefinedVariable"], "a test")

                # assert
                #an empty or undefined variable is omitted instead of letting the resolution fail.
                assert actual_result == {"VariableFromTheFile": "ValueFromTheFile", "VariableFromTheEnvironment": "ValueFromTheEnvironment"}

    def test_resolve_optional_environment_variables_prefers_the_configuration_file(self) -> None:
        with tempfile.TemporaryDirectory() as configuration_folder:
            # arrange
            sc = ScriptCollectionCoreTests.__create_scriptcollectioncore_with_isolated_configuration(configuration_folder)
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(configuration_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "MyVariable;literal;ValueFromTheFile",
            ])
            with patch.dict(os.environ, {"MyVariable": "ValueFromTheEnvironment"}, clear=True):

                # act
                actual_result = sc.resolve_optional_environment_variables(["MyVariable"], "a test")

                # assert
                assert actual_result == {"MyVariable": "ValueFromTheFile"}

    def test_resolve_optional_environment_variables_throws_exception_when_a_defined_variable_can_not_be_resolved(self) -> None:
        with tempfile.TemporaryDirectory() as configuration_folder:
            # arrange
            sc = ScriptCollectionCoreTests.__create_scriptcollectioncore_with_isolated_configuration(configuration_folder)
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(configuration_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "MyVariable;file;~/.pp/ASecretFileWhichDoesNotExistAnywhere.txt",
            ])
            with patch.dict(os.environ, {}, clear=True):

                # act & assert
                #the file states that the value exists, so it must not be omitted silently.
                with self.assertRaises(ValueError):
                    sc.resolve_optional_environment_variables(["MyVariable"], "a test")

    def test_get_environment_variables_from_configuration_file_resolves_every_defined_variable(self) -> None:
        with tempfile.TemporaryDirectory() as configuration_folder:
            # arrange
            sc = ScriptCollectionCoreTests.__create_scriptcollectioncore_with_isolated_configuration(configuration_folder)
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(configuration_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "Dependency_CSharp_MyFeed_URL;literal;https://example.com/nuget/index.json",
                "Dependency_CSharp_MyFeed_Password;file;Secrets/MyFeedToken.txt",
            ])
            secret_file = os.path.join(configuration_folder, "TFCPS", "Secrets", "MyFeedToken.txt")
            GeneralUtilities.ensure_directory_exists(os.path.dirname(secret_file))
            GeneralUtilities.write_text_to_file(secret_file, "MyTokenFromTheSecretFile\n")
            with patch.dict(os.environ, {}, clear=True):

                # act
                actual_result = sc.get_environment_variables_from_configuration_file("a test")

                # assert
                assert actual_result == {"Dependency_CSharp_MyFeed_URL": "https://example.com/nuget/index.json", "Dependency_CSharp_MyFeed_Password": "MyTokenFromTheSecretFile"}

    def test_get_environment_variables_from_configuration_file_returns_empty_dictionary_when_the_file_does_not_exist(self) -> None:
        with tempfile.TemporaryDirectory() as configuration_folder:
            # arrange
            sc = ScriptCollectionCoreTests.__create_scriptcollectioncore_with_isolated_configuration(configuration_folder)
            with patch.dict(os.environ, {"MyVariable": "MyValue"}, clear=True):

                # act
                actual_result = sc.get_environment_variables_from_configuration_file("a test")

                # assert
                self.assertEqual({}, actual_result)

    def test_get_docker_registry_credentials_from_environment_variables_resolves_a_secret_file_relative_to_the_configuration_file(self) -> None:
        with tempfile.TemporaryDirectory() as configuration_folder:
            # arrange
            #this is what a build inside a container does: it reads the configuration-file which the host mounted, so a 'file'-value with a
            #relative path (the recommended form) must resolve against the folder of that file and not against the host-path it came from.
            sc = ScriptCollectionCoreTests.__create_scriptcollectioncore_with_isolated_configuration(configuration_folder)
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(configuration_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "OCIRegistry_MyRegistry_Address;literal;myregistry.example.com",
                "OCIRegistry_MyRegistry_Username;literal;MyUser",
                "OCIRegistry_MyRegistry_Password;file;Secrets/MyRegistryToken.txt",
            ])
            secret_file = os.path.join(configuration_folder, "TFCPS", "Secrets", "MyRegistryToken.txt")
            GeneralUtilities.ensure_directory_exists(os.path.dirname(secret_file))
            GeneralUtilities.write_text_to_file(secret_file, "MyTokenFromTheSecretFile\n")
            with patch.dict(os.environ, {}, clear=True):

                # act
                actual_result = sc.get_docker_registry_credentials_from_environment_variables()

                # assert
                assert actual_result == [("myregistry.example.com", "MyUser", "MyTokenFromTheSecretFile")]

    @staticmethod
    def __create_scriptcollectioncore_for_registry_login(configuration_folder: str, mounted_environment_variables_file: str) -> tuple[ScriptCollectionCore, list[str]]:
        """Returns a ScriptCollectionCore which reads its machine-wide configuration from the given folder instead of from the
        configuration-folder of the user who runs the test, and which looks for the environment-variables-configuration-file mounted by
        the host at the given path instead of at the path a real build-container has.
        The program-calls are collected instead of being executed, because a testcase must not depend on an installed docker.
        Returns the instance and the list of the collected calls (as the arguments the docker-client was called with, followed by the input which was written to its standard-input)."""
        result = ScriptCollectionCore()
        setattr(result, "get_scriptcollection_configuration_folder", lambda: configuration_folder)
        setattr(result, "get_environment_variables_file_in_container", lambda: mounted_environment_variables_file)
        executed_calls: list[str] = []

        def run_program_argsasarray(program: str, arguments_as_array: list[str], *args, stdin_input: str = None, **kwargs) -> tuple[int, str, str, int]:
            executed_calls.append(f"{program} {' '.join(arguments_as_array)} (stdin: {stdin_input})")
            return (0, GeneralUtilities.empty_string, GeneralUtilities.empty_string, 0)
        setattr(result, "run_program_argsasarray", run_program_argsasarray)
        return (result, executed_calls)

    @staticmethod
    def __write_environment_variables_configuration_file(file: str, lines: list[str]) -> None:
        GeneralUtilities.ensure_directory_exists(os.path.dirname(file))
        GeneralUtilities.write_lines_to_file(file, ["EnvVariableName;Kind;Value"]+lines)

    def test_login_uses_the_environment_variables_configuration_file_of_the_configuration_folder_when_nothing_is_mounted(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            sc, executed_calls = ScriptCollectionCoreTests.__create_scriptcollectioncore_for_registry_login(temporary_folder, os.path.join(temporary_folder, "NotMounted.csv"))
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(temporary_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "OCIRegistry_MyRegistry_Address;literal;myregistry.example.com",
                "OCIRegistry_MyRegistry_Username;literal;MyUser",
                "OCIRegistry_MyRegistry_Password;literal;MyPassword",
            ])
            #cleared so that registries which are declared in the real environment do not leak into this test.
            with patch.dict(os.environ, {}, clear=True):

                # act
                sc.login_to_defined_docker_registries()

                # assert
                assert executed_calls == ["docker login myregistry.example.com --username MyUser --password-stdin (stdin: MyPassword)"]

    def test_login_uses_the_environment_variables_configuration_file_which_was_mounted_into_the_container(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            mounted_file = os.path.join(temporary_folder, "Mounted.csv")
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(mounted_file, [
                "OCIRegistry_MountedRegistry_Address;literal;mountedregistry.example.com",
                "OCIRegistry_MountedRegistry_Username;literal;MountedUser",
                "OCIRegistry_MountedRegistry_Password;literal;MountedPassword",
            ])
            sc, executed_calls = ScriptCollectionCoreTests.__create_scriptcollectioncore_for_registry_login(temporary_folder, mounted_file)
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(temporary_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "OCIRegistry_MyRegistry_Address;literal;myregistry.example.com",
                "OCIRegistry_MyRegistry_Username;literal;MyUser",
                "OCIRegistry_MyRegistry_Password;literal;MyPassword",
            ])
            with patch.dict(os.environ, {}, clear=True):

                # act
                sc.login_to_defined_docker_registries()

                # assert
                #the file of the configuration-folder is not used in addition: inside a container that folder belongs to the
                #container-user and therefore never contains the configuration of the machine on which the build was started.
                assert executed_calls == ["docker login mountedregistry.example.com --username MountedUser --password-stdin (stdin: MountedPassword)"]

    def test_login_uses_the_credentials_of_the_file_and_of_the_environment_together(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            sc, executed_calls = ScriptCollectionCoreTests.__create_scriptcollectioncore_for_registry_login(temporary_folder, os.path.join(temporary_folder, "NotMounted.csv"))
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(temporary_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "OCIRegistry_MyRegistry_Address;literal;myregistry.example.com",
                "OCIRegistry_MyRegistry_Username;literal;MyUser",
                "OCIRegistry_MyRegistry_Password;literal;MyPassword",
            ])
            declarations = {
                "OCIRegistry_MyOtherRegistry_Address": "myotherregistry.example.com",
                "OCIRegistry_MyOtherRegistry_Username": "MyOtherUser",
                "OCIRegistry_MyOtherRegistry_Password": "MyOtherPassword",
            }
            with patch.dict(os.environ, declarations, clear=True):

                # act
                sc.login_to_defined_docker_registries()

                # assert
                #a registry which is declared only in the file and a registry which is declared only in the environment are both used;
                #sorted alphabetically by address, which is what makes the log-output deterministic.
                assert executed_calls == ["docker login myotherregistry.example.com --username MyOtherUser --password-stdin (stdin: MyOtherPassword)", "docker login myregistry.example.com --username MyUser --password-stdin (stdin: MyPassword)"]

    def test_login_prefers_the_file_over_the_environment_for_the_same_registry(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            sc, executed_calls = ScriptCollectionCoreTests.__create_scriptcollectioncore_for_registry_login(temporary_folder, os.path.join(temporary_folder, "NotMounted.csv"))
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(temporary_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "OCIRegistry_MyRegistry_Address;literal;myregistry.example.com",
                "OCIRegistry_MyRegistry_Username;literal;FileUser",
                "OCIRegistry_MyRegistry_Password;literal;FilePassword",
            ])
            declarations = {
                "OCIRegistry_MyRegistry_Address": "myregistry.example.com",
                "OCIRegistry_MyRegistry_Username": "EnvironmentUser",
                "OCIRegistry_MyRegistry_Password": "EnvironmentPassword",
            }
            with patch.dict(os.environ, declarations, clear=True):

                # act
                sc.login_to_defined_docker_registries()

                # assert
                #the configuration-file has precedence, consistent with every other value resolved through resolve_environment_variables.
                assert executed_calls == ["docker login myregistry.example.com --username FileUser --password-stdin (stdin: FilePassword)"]

    def test_login_is_only_executed_once_per_instance(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            sc, executed_calls = ScriptCollectionCoreTests.__create_scriptcollectioncore_for_registry_login(temporary_folder, os.path.join(temporary_folder, "NotMounted.csv"))
            ScriptCollectionCoreTests.__write_environment_variables_configuration_file(os.path.join(temporary_folder, "TFCPS", "EnvironmentVariables.csv"), [
                "OCIRegistry_MyRegistry_Address;literal;myregistry.example.com",
                "OCIRegistry_MyRegistry_Username;literal;MyUser",
                "OCIRegistry_MyRegistry_Password;literal;MyPassword",
            ])
            with patch.dict(os.environ, {}, clear=True):

                # act
                sc.login_to_defined_docker_registries()
                sc.login_to_defined_docker_registries()

                # assert
                #the credentials do not change while a process runs and everything which accesses a registry ensures the login, so
                #without this the same login would be executed over and over again.
                assert executed_calls == ["docker login myregistry.example.com --username MyUser --password-stdin (stdin: MyPassword)"]

    def test_export_filemetadata(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        tests_folder = tempfile.gettempdir()+os.path.sep+str(uuid.uuid4())
        try:
            GeneralUtilities.ensure_directory_exists(tests_folder)
            target_file = os.path.join(tests_folder, "test.csv")
            assert not os.path.isfile(target_file)
            dir_path = os.path.dirname(os.path.realpath(__file__))
            folder_for_export = GeneralUtilities.resolve_relative_path("../Other/Reference", dir_path)

            # act
            sc.export_filemetadata(folder_for_export, target_file)

            # assert
            assert os.path.isfile(target_file)
            # TODO add more assertions
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(tests_folder)

    def test_ls_for_folder_content(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        tests_folder = tempfile.gettempdir()+os.path.sep+str(uuid.uuid4())
        try:
            GeneralUtilities.ensure_directory_exists(tests_folder)
            filename1 = "test1.csv"
            target_file1 = os.path.join(tests_folder, filename1)
            filename2 = "test2.csv"
            target_file2 = os.path.join(tests_folder, filename2)
            GeneralUtilities.ensure_file_exists(target_file1)
            GeneralUtilities.ensure_file_exists(target_file2)

            # act
            lines: list[str] = sc.run_ls_for_folder_content(tests_folder)

            # assert
            assert len(lines) == 2
            assert filename1 in lines[0]
            assert filename2 in lines[1]
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(tests_folder)

    def test_ls_for_folder(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        tests_folder = tempfile.gettempdir()+os.path.sep+str(uuid.uuid4())
        try:
            GeneralUtilities.ensure_directory_exists(tests_folder)
            filename1 = "test1.csv"
            target_file = os.path.join(tests_folder, filename1)
            filename2 = "test2.csv"
            target_file = os.path.join(tests_folder, filename2)
            GeneralUtilities.ensure_file_exists(target_file)

            # act
            line: str = sc.run_ls_for_folder(tests_folder)

            # assert
            assert filename1 not in line
            assert filename2 not in line
            assert os.path.basename(tests_folder) in line
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(tests_folder)

    def test_run_command_in_folder_rejects_path_traversal(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        base_folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        try:
            GeneralUtilities.ensure_directory_exists(base_folder)
            # actual_folder textually starts with base_folder but climbs out of it via "..".
            escaping_actual_folder = os.path.join(base_folder, "..", "..", "..", "OtherProject")

            # act & assert
            # The path-traversal must be detected and rejected before any command is executed.
            with self.assertRaises(ValueError):
                sc.run_command_in_folder(base_folder, "echo", "", escaping_actual_folder)
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(base_folder)

    def test_run_command_in_folder_rejects_sibling_with_shared_prefix(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        unique = str(uuid.uuid4())
        base_folder = os.path.join(tempfile.gettempdir(), unique)
        # sibling-folder whose path shares the textual prefix of base_folder but is not inside it.
        sibling_folder = base_folder + "_evil"
        try:
            GeneralUtilities.ensure_directory_exists(base_folder)
            GeneralUtilities.ensure_directory_exists(sibling_folder)

            # act & assert
            with self.assertRaises(ValueError):
                sc.run_command_in_folder(base_folder, "echo", "", sibling_folder)
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(base_folder)
            GeneralUtilities.ensure_directory_does_not_exist(sibling_folder)

    def test_run_command_in_folder_rejects_excluded_subfolder(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        base_folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        try:
            excluded_subfolder = os.path.join(base_folder, ".git")
            GeneralUtilities.ensure_directory_exists(excluded_subfolder)

            # act & assert
            # ".git" lies inside base_folder but is explicitly excluded, so it must be rejected.
            with self.assertRaises(ValueError):
                sc.run_command_in_folder(base_folder, "echo", "", excluded_subfolder, [".git", ".claude"])
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(base_folder)

    def test_run_command_in_folder_supports_absolute_excluded_folder(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        base_folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        try:
            absolute_excluded_folder = os.path.join(base_folder, ".git")
            GeneralUtilities.ensure_directory_exists(absolute_excluded_folder)

            # act & assert
            # An excluded folder may also be given as an absolute path (it is resolved against base_folder, which is a
            # no-op for an already-absolute path), so a folder inside it must be rejected.
            with self.assertRaises(ValueError):
                sc.run_command_in_folder(base_folder, "echo", "", absolute_excluded_folder, [absolute_excluded_folder])
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(base_folder)

    def test_run_command_in_folder_passes_actual_folder_with_spaces_as_one_argument(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        base_folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        executed_calls: list[list[str]] = []
        try:
            GeneralUtilities.ensure_directory_exists(base_folder)
            # An actual_folder which contains spaces must not be able to inject further arguments into the command.
            actual_folder_with_injected_argument = ". -c core.fsmonitor=injected"

            # act
            with patch.object(ScriptCollectionCore, "run_program_argsasarray", lambda _, program, arguments, *__, **___: executed_calls.append([program]+arguments) or (0, "", "", 0)):
                sc.run_command_in_folder(base_folder, "git", "-C {actual_folder} status", actual_folder_with_injected_argument)

            # assert
            expected_actual_folder = GeneralUtilities.resolve_relative_path(actual_folder_with_injected_argument, base_folder)
            assert executed_calls == [["git", "-C", expected_actual_folder, "status"]]
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(base_folder)

    def test_path_is_allowed_within_base_folder(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        base_folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))

        # act & assert
        # base_folder itself is allowed.
        assert sc.path_is_allowed_within_base_folder(base_folder, base_folder, [".git", ".claude"])
        # A path inside base_folder that is not inside any excluded folder is allowed.
        assert sc.path_is_allowed_within_base_folder(os.path.join(base_folder, "src", "main.py"), base_folder, [".git", ".claude"])
        # A path inside an excluded folder is not allowed.
        assert not sc.path_is_allowed_within_base_folder(os.path.join(base_folder, ".git", "config"), base_folder, [".git", ".claude"])
        # A ".."-trick that resolves back into an excluded folder is not allowed.
        assert not sc.path_is_allowed_within_base_folder(os.path.join(base_folder, ".claude", "..", ".claude", "x"), base_folder, [".claude"])
        # A path outside base_folder is not allowed.
        assert not sc.path_is_allowed_within_base_folder(os.path.join(tempfile.gettempdir(), str(uuid.uuid4())), base_folder, [])
        # An absolute excluded folder is supported (resolved against base_folder, which is a no-op for absolute paths).
        assert not sc.path_is_allowed_within_base_folder(os.path.join(base_folder, ".git", "x"), base_folder, [os.path.join(base_folder, ".git")])

    def test_git_commit_is_ancestor(self) -> None:
        sc = ScriptCollectionCore()
        folder_of_this_file = os.path.dirname(__file__)
        repository = GeneralUtilities.resolve_relative_path("../..", folder_of_this_file)
        assert sc.git_commit_is_ancestor(repository, "d64bc41f9d818d665993758fcdf38477e7086c3f", "c5f8e93bd6f237297d8a75faba8ff5aa6eeb5c08")
        assert not sc.git_commit_is_ancestor(repository, "c5f8e93bd6f237297d8a75faba8ff5aa6eeb5c08", "d64bc41f9d818d665993758fcdf38477e7086c3f")

    def __create_git_repository_with_one_commit(self, folder: str) -> str:
        sc = ScriptCollectionCore()
        GeneralUtilities.ensure_directory_exists(folder)
        sc.run_program_argsasarray("git", ["init", "--initial-branch", "main"], folder)
        sc.run_program_argsasarray("git", ["config", "user.name", "Testuser"], folder)
        sc.run_program_argsasarray("git", ["config", "user.email", "testuser@example.com"], folder)
        GeneralUtilities.ensure_file_exists(os.path.join(folder, "File.txt"))
        sc.run_program_argsasarray("git", ["add", "."], folder)
        sc.run_program_argsasarray("git", ["commit", "-m", "Initial commit"], folder)
        return sc.run_program_argsasarray("git", ["rev-parse", "HEAD"], folder)[1].strip()

    def test_get_semver_version_increases_the_version_according_to_the_prefix_of_the_branch(self) -> None:
        for branch_name, expected_version in (("major/next", "2.0.0"), ("epic/next", "2.0.0"), ("minor/next", "1.3.0"), ("feature/next", "1.3.0"), ("fix/next", "1.2.4"), ("other/next", "1.2.4")):
            with self.subTest(branch_name=branch_name):
                # arrange
                folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
                try:
                    sc = ScriptCollectionCore()
                    self.__create_git_repository_with_one_commit(folder)
                    sc.run_program_argsasarray("git", ["tag", "v1.2.3"], folder)
                    sc.run_program_argsasarray("git", ["checkout", "-b", branch_name], folder)
                    GeneralUtilities.ensure_file_exists(os.path.join(folder, "UncommittedFile.txt"))

                    # act
                    actual_version = sc.get_semver_version(folder)

                    # assert
                    assert expected_version == actual_version
                finally:
                    GeneralUtilities.ensure_directory_does_not_exist(folder)

    def test_get_semver_version_throws_exception_when_the_prefix_of_the_branch_is_not_allowed(self) -> None:
        # arrange
        folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        try:
            sc = ScriptCollectionCore()
            self.__create_git_repository_with_one_commit(folder)
            sc.run_program_argsasarray("git", ["tag", "v1.2.3"], folder)
            sc.run_program_argsasarray("git", ["checkout", "-b", "release/next"], folder)
            GeneralUtilities.ensure_file_exists(os.path.join(folder, "UncommittedFile.txt"))

            # act & assert
            with self.assertRaises(ValueError):
                sc.get_semver_version(folder)
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(folder)

    def test_ensure_branch_is_checked_out_checks_out_the_branch_of_the_pipeline_when_the_repository_is_in_a_detached_head_state(self) -> None:
        # arrange
        folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        try:
            sc = ScriptCollectionCore()
            commit_id = self.__create_git_repository_with_one_commit(folder)
            sc.run_program_argsasarray("git", ["checkout", "--detach", commit_id], folder)
            #the environment is not cleared because the called git-commands require the environment of the testrunner.
            with patch.dict(os.environ, {"CI_COMMIT_REF_NAME": "other/maintenance"}):

                # act
                sc._ScriptCollectionCore__ensure_branch_is_checked_out(folder, "CI_COMMIT_REF_NAME")

                # assert
                assert "other/maintenance" == sc.run_program_argsasarray("git", ["symbolic-ref", "--short", "HEAD"], folder)[1].strip()
                assert commit_id == sc.run_program_argsasarray("git", ["rev-parse", "HEAD"], folder)[1].strip()
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(folder)

    def test_ensure_branch_is_checked_out_checks_out_the_branch_of_the_pipeline_when_that_branch_already_exists(self) -> None:
        # arrange
        folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        try:
            sc = ScriptCollectionCore()
            #this is the situation in which the runner reuses the build-directory of a previous pipeline-run of the same branch.
            commit_id = self.__create_git_repository_with_one_commit(folder)
            sc.run_program_argsasarray("git", ["checkout", "--detach", commit_id], folder)
            with patch.dict(os.environ, {"CI_COMMIT_REF_NAME": "main"}):

                # act
                sc._ScriptCollectionCore__ensure_branch_is_checked_out(folder, "CI_COMMIT_REF_NAME")

                # assert
                assert "main" == sc.run_program_argsasarray("git", ["symbolic-ref", "--short", "HEAD"], folder)[1].strip()
                assert commit_id == sc.run_program_argsasarray("git", ["rev-parse", "HEAD"], folder)[1].strip()
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(folder)

    def test_ensure_branch_is_checked_out_throws_exception_when_the_branchname_is_not_available_in_the_environment(self) -> None:
        # arrange
        folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        try:
            sc = ScriptCollectionCore()
            self.__create_git_repository_with_one_commit(folder)
            with patch.dict(os.environ, {}):
                os.environ.pop("CI_COMMIT_REF_NAME", None)

                # act and assert
                with self.assertRaises(ValueError):
                    sc._ScriptCollectionCore__ensure_branch_is_checked_out(folder, "CI_COMMIT_REF_NAME")
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(folder)

    def test_to_list_none(self):
        # arrange
        testinput = None
        expected = []

        # act
        actual = GeneralUtilities.to_list(testinput, ",")

        # assert
        assert expected == actual

    def test_to_list_empty(self):
        # arrange
        testinput = "   "
        expected = []

        # act
        actual = GeneralUtilities.to_list(testinput, ",")

        # assert
        assert expected == actual

    def test_to_list_one_item(self):
        # arrange
        testinput = " a "
        expected = ["a"]

        # act
        actual = GeneralUtilities.to_list(testinput, ",")

        # assert
        assert expected == actual

    def test_to_list_multiple_items(self):
        # arrange
        testinput = " a , b , c "
        expected = ["a", "b", "c"]

        # act
        actual = GeneralUtilities.to_list(testinput, ",")

        # assert
        assert expected == actual

    def test_get_advanced_errormessage_for_os_error_FileNotFoundError(self):
        # arrange
        filename = "somefile.txt"
        exception = FileNotFoundError()
        exception.filename = filename
        assert isinstance(exception, OSError)
        expected = f"Related path(s): {filename}"

        # act
        actual = GeneralUtilities.get_advanced_errormessage_for_os_error(exception)

        # assert
        assert expected == actual

    def test_get_advanced_errormessage_for_os_error_NotADirectoryError(self):
        # arrange
        filename = "somedirectory"
        exception = NotADirectoryError()
        exception.filename = filename
        assert isinstance(exception, OSError)
        expected = f"Related path(s): {filename}"

        # act
        actual = GeneralUtilities.get_advanced_errormessage_for_os_error(exception)

        # assert
        assert expected == actual

    def test_sc_organize_lines_in_file_test_basic(self) -> None:
        # arrange
        testfile = ScriptCollectionCoreTests.testfileprefix+"test_sc_organize_lines_in_file_test_basic.txt"
        try:
            example_input = ["line1", "line2", "line3"]
            expected_output = ["line1", "line2", "line3"]
            GeneralUtilities.write_lines_to_file(testfile, example_input)

            # act
            ScriptCollectionCore().organize_lines_in_file(testfile, ScriptCollectionCoreTests.encoding, True, True, True, True)
            # arguments: sort ,remove_duplicated_lines, ignore_first_line, remove_empty_lines, ignored_character

            # assert
            assert expected_output == GeneralUtilities.read_lines_from_file(testfile)
        finally:
            os.remove(testfile)

    def test_sc_organize_lines_in_file_test_emptylineandignorefirstline(self) -> None:
        # arrange
        testfile = ScriptCollectionCoreTests.testfileprefix+"test_sc_organize_lines_in_file_test_emptylineandignorefirstline.txt"
        try:
            example_input = ["line1", GeneralUtilities.empty_string, "line3"]
            expected_output = ["line1", "line3"]
            GeneralUtilities.ensure_file_exists(testfile)
            GeneralUtilities.write_lines_to_file(testfile, example_input)

            # act
            ScriptCollectionCore().organize_lines_in_file(testfile, ScriptCollectionCoreTests. encoding, True, True, True, True)
            # arguments: sort ,remove_duplicated_lines, ignore_first_line, remove_empty_lines, ignored_character

            # assert
            assert expected_output == GeneralUtilities.read_lines_from_file(testfile)
        finally:
            os.remove(testfile)

    def test_sc_organize_lines_in_file_test_emptyline(self) -> None:
        # arrange
        testfile = ScriptCollectionCoreTests.testfileprefix+"test_sc_organize_lines_in_file_test_emptyline.txt"
        try:
            example_input = ["line1", GeneralUtilities.empty_string, "line3"]
            expected_output = ["line1", "line3"]
            GeneralUtilities.ensure_file_exists(testfile)
            GeneralUtilities.write_lines_to_file(testfile, example_input)

            # act
            ScriptCollectionCore().organize_lines_in_file(testfile, ScriptCollectionCoreTests.encoding, True, True, False, True, [])
            # arguments: sort ,remove_duplicated_lines, ignore_first_line, remove_empty_lines, ignored_character

            # assert
            assert expected_output == GeneralUtilities. read_lines_from_file(testfile)
        finally:
            os.remove(testfile)

    def test_sc_organize_lines_in_file_with_ignored_character(self) -> None:
        # arrange
        testfile = ScriptCollectionCoreTests.testfileprefix+"test_sc_organize_lines_in_file_test_emptyline.txt"
        try:
            example_input = ["line5", " line4", "line3", "#line2", "# line6", "line7", "line1"]
            expected_output = ["line1", "#line2", "line3", " line4", "line5", "# line6", "line7"]
            GeneralUtilities.write_lines_to_file(testfile, example_input)

            # act
            ScriptCollectionCore().organize_lines_in_file(testfile,  ScriptCollectionCoreTests.encoding, True, True, False, True, ["#", " "])
            # arguments: sort ,remove_duplicated_lines, ignore_first_line, remove_empty_lines, ignored_character

            # assert
            assert expected_output == GeneralUtilities.read_lines_from_file(testfile)
        finally:
            os.remove(testfile)

    def test_simple_program_call_is_mockable(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        sc.mock_program_calls = True
        sc.register_mock_program_call("p", "a1", "/tmp", 0, "out 1", "err 1", 40)
        sc.register_mock_program_call("p", "a2", "/tmp", 0, "out 2", "err 2", 44)

        # act
        result1 = sc.run_program("p", "a1", "/tmp")
        result2 = sc.run_program("p", "a2", "/tmp")

        # assert
        assert result1 == (0, "out 1", "err 1", 40)
        assert result2 == (0, "out 2", "err 2", 44)
        sc.verify_no_pending_mock_program_calls()

    def test_run_program_matches_mock_against_original_argument_string(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        sc.mock_program_calls = True
        sc.register_mock_program_call("p", re.escape('-c "/folder/file.txt" -v'), "/tmp", 0, "out", "err", 40)

        # act
        result = sc.run_program("p", '-c "/folder/file.txt" -v', "/tmp")

        # assert
        assert result == (0, "out", "err", 40)
        sc.verify_no_pending_mock_program_calls()

    def test_run_program_async_matches_mock_against_original_argument_string(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        sc.mock_program_calls = True
        sc.register_mock_program_call("p", re.escape('-c "/folder/file.txt" -v'), "/tmp", 0, "out", "err", 40)

        # act
        result = sc.run_program_async("p", '-c "/folder/file.txt" -v', "/tmp")

        # assert
        assert result == (0, "out", "err", 40)
        sc.verify_no_pending_mock_program_calls()

    def test_run_program_argsasarray_matches_mock_against_joined_arguments(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        sc.mock_program_calls = True
        sc.register_mock_program_call("p", re.escape("-c /folder/file.txt -v"), "/tmp", 0, "out", "err", 40)

        # act
        result = sc.run_program_argsasarray("p", ["-c", "/folder/file.txt", "-v"], "/tmp")

        # assert
        assert result == (0, "out", "err", 40)
        sc.verify_no_pending_mock_program_calls()

    def test_simple_program_call(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        dir_path = os.path.dirname(os.path.realpath(__file__))

        # act
        (exit_code, stdout, stderr, _3) = sc.run_program("git", "rev-parse HEAD", dir_path)

        # assert
        assert exit_code == 0
        assert len(stdout) == 40
        assert stderr == GeneralUtilities.empty_string

    def test_file_is_git_ignored_1(self) -> None:

        # arrange
        sc = ScriptCollectionCore()
        repository = str(Path(__file__).parent.parent.parent.absolute())

        # act
        result = sc.file_is_git_ignored(os.path.join("ScriptCollection", "pyproject.toml"), repository)

        # assert
        assert result is False

    def test_file_is_git_ignored_2(self) -> None:

        # arrange
        sc = ScriptCollectionCore()
        repository = str(Path(__file__).parent.parent.parent.absolute())

        # act
        result = sc.file_is_git_ignored(os.path.join("ScriptCollection", "ScriptCollection.egg-info", "entry_points.txt"), repository)

        # assert
        assert result is True

    def test_file_is_git_ignored_3(self) -> NoReturn:
        tests_folder = tempfile.gettempdir()+os.path.sep+str(uuid.uuid4())
        GeneralUtilities.ensure_directory_exists(tests_folder)
        sc = ScriptCollectionCore()
        sc.run_program("git", "init", tests_folder)

        ignored_logfolder_name = "logfolder"
        ignored_logfolder = tests_folder+os.path.sep+ignored_logfolder_name
        GeneralUtilities.ensure_directory_exists(ignored_logfolder)

        gitignore_file = tests_folder+os.path.sep+".gitignore"
        GeneralUtilities.ensure_file_exists(gitignore_file)
        GeneralUtilities.write_lines_to_file(gitignore_file, [ignored_logfolder_name+"/**", "!"+ignored_logfolder_name+"/.gitkeep"])

        gitkeep_file = ignored_logfolder+os.path.sep+".gitkeep"
        GeneralUtilities.ensure_file_exists(gitkeep_file)

        log_file = ignored_logfolder+os.path.sep+"logfile.log"
        GeneralUtilities.ensure_file_exists(log_file)

        assert not sc.file_is_git_ignored(".gitignore", tests_folder)
        assert not sc.file_is_git_ignored(".gitkeep", tests_folder)
        assert sc.file_is_git_ignored(ignored_logfolder_name+os.path.sep+"logfile.log", tests_folder)

        GeneralUtilities.ensure_directory_does_not_exist(tests_folder)

    def test_program_call_returns_output_although_the_reading_starts_after_the_process_terminated(self) -> None:
        # arrange
        # The reader-threads which transfer the output of a process from its pipes into the internal queues can be
        # scheduled after the process already terminated. This happens in practice with short-running processes on
        # fast systems. The delay below simulates this scheduling-latency deterministically. The output of the
        # process must not get lost in this situation.
        sc = ScriptCollectionCore()
        dir_path = os.path.dirname(os.path.realpath(__file__))
        original_enqueue_output = ScriptCollectionCore._ScriptCollectionCore__enqueue_output

        def delayed_enqueue_output(file, queue) -> None:
            time.sleep(0.3)
            original_enqueue_output(file, queue)

        # act
        with patch.object(ScriptCollectionCore, "_ScriptCollectionCore__enqueue_output", staticmethod(delayed_enqueue_output)):
            (exit_code, stdout, stderr, _3) = sc.run_program("git", "rev-parse HEAD", dir_path)

        # assert
        assert exit_code == 0
        assert len(stdout) == 40
        assert stderr == GeneralUtilities.empty_string

    def test_program_call_with_timeout_raises_timeout_error_if_the_program_does_not_terminate(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        dir_path = os.path.dirname(os.path.realpath(__file__))

        # act & assert
        with self.assertRaises(TimeoutError):
            sc.run_program_argsasarray(sys.executable, ["-c", "import time; time.sleep(60)"], dir_path, timeoutInSeconds=1)

    def test_program_call_with_timeout_returns_the_output_if_the_program_terminates_in_time(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        dir_path = os.path.dirname(os.path.realpath(__file__))

        # act
        (exit_code, stdout, _2, _3) = sc.run_program_argsasarray(sys.executable, ["-c", "print('expected-output')"], dir_path, timeoutInSeconds=60)

        # assert
        assert exit_code == 0
        assert stdout == "expected-output"

    def test_program_call_decodes_utf8_output_independent_of_the_system_locale(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        dir_path = os.path.dirname(os.path.realpath(__file__))
        # the program writes the utf-8-bytes directly, so that the output does not depend on the encoding of the started python-process.
        script = "import sys; sys.stdout.buffer.write('schön'.encode('utf-8')); sys.stderr.buffer.write('Grüße'.encode('utf-8'))"

        # act
        (exit_code, stdout, stderr, _3) = sc.run_program_argsasarray(sys.executable, ["-c", script], dir_path, timeoutInSeconds=60)

        # assert
        assert exit_code == 0
        assert stdout == "schön"
        assert stderr == "Grüße"

    def test_program_call_with_direct_program_runner_call_decodes_utf8_output(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        sc.call_program_runner_directly = True
        dir_path = os.path.dirname(os.path.realpath(__file__))
        script = "import sys; sys.stdout.buffer.write('schön'.encode('utf-8'))"

        # act
        (exit_code, stdout, _2, _3) = sc.run_program_argsasarray(sys.executable, ["-c", script], dir_path)

        # assert
        assert exit_code == 0
        assert stdout == "schön"

    def test_program_call_returns_the_output_of_a_runner_which_returns_an_already_terminated_popen(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        sc.program_runner = SimulatedRemoteProgramRunner(lambda: SudoPopen(0, "line1\nline2\n", "warning\n", 0))

        # act
        (exit_code, stdout, stderr, _3) = sc.run_program_argsasarray("someprogram", ["--argument"])

        # assert
        assert exit_code == 0
        assert stdout == "line1\nline2"
        assert stderr == "warning"

    def test_program_call_raises_an_error_if_the_output_of_the_runner_is_not_readable(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        sc.program_runner = SimulatedRemoteProgramRunner(BytesOutputPopen)

        # act & assert
        with self.assertRaises(ValueError):
            sc.run_program_argsasarray("someprogram", ["--argument"])

    def test_list_content_returns_the_folders_of_a_folder_which_is_listed_by_a_not_local_runner(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        runner = SimulatedRemoteProgramRunner(lambda: SudoPopen(0, "Basic\r\nData\n\nTemp\n", "", 0))
        sc.program_runner = runner

        # act
        result = sc.list_content("/Workspace", False, True, True)

        # assert
        assert result == ["Basic", "Data", "Temp"]
        assert runner.executed_calls == [("sclistfoldercontent", ["--path", "/Workspace", "--excludefiles", "--printonlynamewithoutpath"], None)]

    def test_list_content_raises_an_error_which_names_the_folder_if_the_not_local_listing_fails(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        sc.program_runner = SimulatedRemoteProgramRunner(lambda: SudoPopen(1, "", "folder not found", 0))

        # act & assert
        with self.assertRaisesRegex(ValueError, "listing the content of folder '/NotExisting'.*folder not found"):
            sc.list_content("/NotExisting", True, True, False)

    def test_simple_program_call_argsasarray(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        dir_path = os.path.dirname(os.path.realpath(__file__))

        # act
        (exit_code, _, _2, _3) = sc.run_program_argsasarray("git", ["status"], dir_path)

        # assert
        assert exit_code == 0

    def test_format_html_content_trims_whitespace_in_text(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        input_content = "<b>  x  </b>"

        # act
        result = sc.format_html_content(input_content)

        # assert
        assert result == "<b>x</b>"

    def test_format_html_content_collapses_multiline_text(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        input_content = "<b>  \n   x  \n  </b>"

        # act
        result = sc.format_html_content(input_content)

        # assert
        assert result == "<b>x</b>"

    def test_format_html_content_collapses_multiline_text_with_inline_attribute(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        input_content = '<mat-checkbox formControlName="x">Can receive\n            ONVIF-commands.</mat-checkbox>'

        # act
        result = sc.format_html_content(input_content)

        # assert
        assert result == '<mat-checkbox formControlName="x">Can receive ONVIF-commands.</mat-checkbox>'

    def  test_format_html_content_trims_text_in_nested_elements(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        input_content = "<div>\n  <p>  hello   world  </p>\n  <span>  \n    test  \n  </span>\n</div>"

        # act
        result = sc.format_html_content(input_content)

        # assert
        assert result=="""<div>
  <p>hello world</p>
  <span>test</span>
</div>"""

    def test_format_html_content_keeps_the_and_operator_of_an_angular_expression(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        input_content = """@if (a!=null && b!=null) {
  <div>x</div>
}"""

        # act
        result = sc.format_html_content(input_content)

        # assert
        assert result == """@if (a!=null && b!=null) {
<div>x</div>
}"""

    def test_format_html_content_keeps_the_spaces_around_an_entity(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        input_content = "<div><b>x</b>Tom &amp; Jerry</div>"

        # act
        result = sc.format_html_content(input_content)

        # assert
        assert result == """<div>
  <b>x</b>
  Tom &amp; Jerry
</div>"""

    def test_format_html_content_adds_doctype_when_requested(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        input_content = "<html><body></body></html>"

        # act
        result = sc.format_html_content(input_content, add_html_declaration=True)

        # assert
        assert result.startswith("<!DOCTYPE html>")

    def test_format_html_content_does_not_add_second_doctype_when_existing_one_is_lowercase(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        input_content = "<!doctype html><html><body></body></html>"

        # act
        result = sc.format_html_content(input_content, add_html_declaration=True)

        # assert
        assert result.lower().count("<!doctype") == 1
        assert result.startswith("<!doctype html>")

    def test_format_html_content_does_not_add_doctype_by_default(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        input_content = "<html><body></body></html>"

        # act
        result = sc.format_html_content(input_content)

        # assert
        assert "DOCTYPE" not in result

    def test_format_html_content_indents_deeply_nested_elements(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        input_content = "<div><section><p>  hello  </p></section></div>"
        expected = "<div>\n  <section>\n    <p>hello</p>\n  </section>\n</div>"

        # act
        result = sc.format_html_content(input_content)

        # assert
        assert result == expected

    def test_format_markdown_content_reduces_several_empty_lines_to_one(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("a\n\n\n\nb\n\n\nc\n\nd\n")

        # assert
        self.assertEqual("a\n\nb\n\nc\n\nd\n", result)

    def test_format_markdown_content_ends_with_exactly_one_line_break(self) -> None:
        for content in ["a\n\nb", "a\n\nb\n", "a\n\nb\n\n\n", "a\n\nb  \n \n\t\n", "a\n\nb\r\n\r\n"]:
            with self.subTest(content=content):
                # act
                result = ScriptCollectionCore().format_markdown_content(content)

                # assert
                self.assertEqual("a\n\nb\n", result)

    def test_format_markdown_content_ends_with_exactly_one_line_break_after_code_and_comments(self) -> None:
        for content, expected in [("```sh\na\n```  \n\n", "```sh\na\n```\n"), ("```sh\na  \n\n", "```sh\na\n"), ("a\n<!-- b -->  \n\n", "a\n<!-- b -->\n")]:
            with self.subTest(content=content):
                # act
                result = ScriptCollectionCore().format_markdown_content(content)

                # assert
                self.assertEqual(expected, result)

    def test_format_markdown_content_keeps_content_without_visible_characters_empty(self) -> None:
        for content in ["", "\n", " \n\t\n\n"]:
            with self.subTest(content=content):
                # act
                result = ScriptCollectionCore().format_markdown_content(content)

                # assert
                self.assertEqual("", result)

    def test_format_markdown_content_inserts_empty_line_before_headings(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("# Title\nText\n## Section\nText\n\n### Subsection\n")

        # assert
        self.assertEqual("# Title\nText\n\n## Section\nText\n\n### Subsection\n", result)

    def test_format_markdown_content_does_not_treat_hashtag_without_whitespace_as_heading(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("Text\n#hashtag\n")

        # assert
        self.assertEqual("Text\n#hashtag\n", result)

    def test_format_markdown_content_gives_all_cells_of_a_column_the_same_width(self) -> None:
        # arrange
        content = "| a | long header |\n|---|:-:|\n| longer value | x |\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual("| a            | long header |\n| ------------ | :---------: |\n| longer value | x           |\n", result)

    def test_format_markdown_content_trims_the_values_of_table_cells(self) -> None:
        # arrange
        content = "|   a   |  b |\n|  :-  | -   |\n|   long value | x   |\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual("| a          | b   |\n| :--------- | --- |\n| long value | x   |\n", result)

    def test_format_markdown_content_keeps_escaped_pipes_and_fills_missing_cells(self) -> None:
        # arrange
        content = "| a | b |\n| - | -: |\n| x \\| y |\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual("| a      | b   |\n| ------ | --: |\n| x \\| y |     |\n", result)

    def test_format_markdown_content_keeps_lines_without_separator_row_unchanged(self) -> None:
        # arrange
        content = "| not | a table |\n| because | no separator |\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_does_not_change_headings_and_tables_in_code_blocks(self) -> None:
        # arrange
        content = "Text\n```bash\necho a\n# comment\n| a | b |\n|-|-|\n```\n~~~\n## no heading\n~~~\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_adds_space_behind_bullet_list_markers(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("-a\n  *b\n    +c\n- d\n-[ ] task\n-`code`\n-**bold**\n")

        # assert
        self.assertEqual("- a\n  * b\n    + c\n- d\n- [ ] task\n- `code`\n- **bold**\n", result)

    def test_format_markdown_content_adds_space_behind_numbered_list_markers(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("1.a\n2)b\n10.c\n3. d\n")

        # assert
        self.assertEqual("1. a\n2) b\n10. c\n3. d\n", result)

    def test_format_markdown_content_does_not_treat_other_content_as_list_item(self) -> None:
        # arrange
        content = "**bold**\n*emphasized* text\n***\n---\n-5 degrees\n-.5\n--flag\n-> arrow\n+49 123\n*.txt\n1.5 meters\n2026.12.10\n#1.a\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_does_not_change_list_markers_in_code_blocks(self) -> None:
        # arrange
        content = "```\n-a\n1.b\n```\n~~~\n*c\n~~~\n- ```\n  -d\n  ```\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_does_not_change_list_markers_in_indented_code_blocks(self) -> None:
        # arrange
        content = "Text\n\n    -a\n    1.b\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_does_not_change_inline_code_over_several_lines(self) -> None:
        # arrange
        content = "Run `command\n-a\n#b\n1.c` now.\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_does_not_change_inline_code_in_tables(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("|a|b|\n|-|-|\n|`x || y`|``  ` |  ``|\n")

        # assert
        self.assertEqual("| a        | b           |\n| -------- | ----------- |\n| `x || y` | ``  ` |  `` |\n", result)

    def test_format_markdown_content_keeps_empty_lines_in_code_blocks(self) -> None:
        # arrange
        content = "```\na\n\n\n\nb\n```\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_does_not_close_code_block_with_shorter_fence(self) -> None:
        # arrange
        content = "````\n```\n-a\n```\n````\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_moves_appended_closing_fence_to_own_line(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("```\ncode\ncode```\n-a\n")

        # assert
        self.assertEqual("```\ncode\ncode\n```\n- a\n", result)

    def test_format_markdown_content_indents_moved_closing_fence_like_the_opening_fence(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("- ~~~bash\n  code~~~\n")

        # assert
        self.assertEqual("- ~~~bash\n  code\n  ~~~\n", result)

    def test_format_markdown_content_keeps_backticks_which_belong_to_the_code(self) -> None:
        # arrange
        content = "```\na ```b```\n```\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_does_not_treat_inline_code_with_three_backticks_as_code_block(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("```a```\n-b\n")

        # assert
        self.assertEqual("```a```\n- b\n", result)

    def test_format_markdown_content_adds_space_behind_quote_markers(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content(">a\n>>b\n> >c\n  >d\n>`e`\n")

        # assert
        self.assertEqual("> a\n>> b\n> > c\n  > d\n> `e`\n", result)

    def test_format_markdown_content_reduces_spaces_behind_quote_markers_to_one(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content(">   a\n>\tb\n>  # c\n>   \n>\n")

        # assert
        self.assertEqual("> a\n> b\n> # c\n>\n>\n", result)

    def test_format_markdown_content_keeps_nesting_of_lists_in_quotes(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content(">- a\n>   - b\n>   c\n>\n> d\n\n>   - e\n>   - f\n>     - g\n")

        # assert
        self.assertEqual("> - a\n>   - b\n>   c\n>\n> d\n\n> - e\n> - f\n>   - g\n", result)

    def test_format_markdown_content_keeps_indented_code_blocks_in_quotes(self) -> None:
        # arrange
        content = "> a\n>\n>     b\n>      c\n\n    >d\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_does_not_change_code_blocks_in_quotes(self) -> None:
        # arrange
        content = "> ```\n>a\n>   b\n> -c\n> ```\n>~~~\n>>d\n>~~~\n```\n>e\n```\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_does_not_change_inline_code_over_several_quote_lines(self) -> None:
        # arrange
        content = "> `a\n>   b` c\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_moves_appended_closing_fence_in_quote_to_own_line(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content(">```\n>code```\n>d\n")

        # assert
        self.assertEqual(">```\n>code\n>```\n> d\n", result)

    def test_format_markdown_content_ends_code_block_with_end_of_quote(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("> ```\n> a\n\n-b\n")

        # assert
        self.assertEqual("> ```\n> a\n\n- b\n", result)

    def test_format_markdown_content_trims_lines_of_continuous_text(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("  a  \n\tb\t\n  # c  \n\n d\n    e\n")

        # assert
        self.assertEqual("a\nb\n\n# c\n\nd\ne\n", result)

    def test_format_markdown_content_removes_duplicated_empty_lines_after_trimming(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("a\n  \n\t\n \nb\n")

        # assert
        self.assertEqual("a\n\nb\n", result)

    def test_format_markdown_content_keeps_indentation_of_lists_when_trimming(self) -> None:
        # act
        result = ScriptCollectionCore().format_markdown_content("- a  \n  - b \nlazy \n    - c\n\n  d  \n\n e \n")

        # assert
        self.assertEqual("- a\n  - b\nlazy\n    - c\n\n  d\n\ne\n", result)

    def test_format_markdown_content_does_not_trim_code_and_quotes(self) -> None:
        # arrange
        content = "```\n  a  \n   \n\n\n```\n\n    b  \n  \n\n\n    c  \n\n> d  \n  > e  \n`f  \n  g` h\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_does_not_change_front_matter_and_pre_blocks(self) -> None:
        # arrange
        content = "---\ndescription: |\n  a  \n\n\n  b\ntags:\n-c\n---\n\n<pre>\n  d  \n-e\n</pre>\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_does_not_change_comments(self) -> None:
        # arrange
        content = "<!-- some comment -->\n\n<!--\n  a  \n\n\n-b\n# c\n|d|e|\n|-|-|\n```\n>f\n-->\n\ntext <!-- g  \n\n\n-h -->\n\n> <!--\n>i\n> -->\n\n  <!-- never closed\n\n\n-j  \nk\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual(content, result)

    def test_format_markdown_content_formats_content_around_comments(self) -> None:
        # arrange
        content = "<!--\na\n-->\n-b\n`<!--`\n-c\n- e <!--\nf\n-->\n\n  g  \n|h|<!-- i|j -->|\n|-|-|\n\ntext <!-- never closed\n-d\n"

        # act
        result = ScriptCollectionCore().format_markdown_content(content)

        # assert
        self.assertEqual("<!--\na\n-->\n- b\n`<!--`\n- c\n- e <!--\nf\n-->\n\n  g\n| h   | <!-- i|j --> |\n| --- | ------------ |\n\ntext <!-- never closed\n- d\n", result)

    def test_format_markdown_file_uses_lf_in_comments_and_code(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".md")
        GeneralUtilities.write_text_to_file(file, "<!--\r\n-a  \r-->\r\n```sh\r\nb\r\n```\r\n", self.encoding)

        try:
            # act
            sc.format_markdown_file(file)

            # assert
            self.assertEqual(b"<!--\n-a  \n-->\n```sh\nb\n```\n", GeneralUtilities.read_binary_from_file(file))
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_format_markdown_content_removes_empty_list_items_before_duplicated_empty_lines(self) -> None:
        content = "- a\n- \n*\n1.\n- b\n\n-\n\nc\n"
        result = ScriptCollectionCore().format_markdown_content(content)
        assert result == "- a\n- b\n\nc\n"

    def test_format_markdown_content_removes_empty_list_items_in_quotes(self) -> None:
        result = ScriptCollectionCore().format_markdown_content("> - a\n> -\n> - b\n")
        assert result == "> - a\n> - b\n"

    def test_format_markdown_content_keeps_lines_which_only_look_like_empty_list_items(self) -> None:
        content = "Title\n-\n\nsince\n2026.\n\n-\n  content\n\n- parent\n-\n  - child\n\n```sh\n-\n```\n"
        result = ScriptCollectionCore().format_markdown_content(content)
        assert result == content

    def test_format_markdown_content_removes_whitespace_from_opening_fences(self) -> None:
        content = "``` sh \na  \n```\n\n- ```\u200bsome trash\n  b\n  ```\n\n    ``` c\n"
        result = ScriptCollectionCore().format_markdown_content(content)
        assert result == "```sh\na  \n```\n\n- ```sometrash\n  b\n  ```\n\n    ``` c\n"

    def test_format_markdown_content_warns_about_code_blocks_without_language_and_empty_quotes(self) -> None:
        sc = ScriptCollectionCore()
        content = "``` \n>\n```\n\n>\n> \n\n> a\n>\n\n```sh\n```\n"
        with patch.object(sc.log, "log") as log:
            sc.format_markdown_content(content)
        assert [call.args[0] for call in log.call_args_list] == ["Line 1: The code-block has no programming-language.", "Line 5: The quote is empty."]

    def test_format_markdown_file_normalizes_line_endings_and_formats_content(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".md")
        GeneralUtilities.write_text_to_file(file, "# Title\r\nText\r\n## Section\r\n\r\n\r\n|a|b|\r\n|-|-|\r\n", self.encoding)

        try:
            # act
            sc.format_markdown_file(file)

            # assert
            self.assertEqual("# Title\nText\n\n## Section\n\n| a   | b   |\n| --- | --- |\n", GeneralUtilities.read_text_from_file(file, self.encoding))
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_format_json_file_indents_content(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".json")
        GeneralUtilities.write_text_to_file(file, '{"a":1,"b":[1,2]}', self.encoding)

        try:
            # act
            sc.format_json_file(file)

            # assert
            assert GeneralUtilities.read_text_from_file(file, self.encoding) == '{\n  "a": 1,\n  "b": [\n    1,\n    2\n  ]\n}\n'
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_format_json_file_keeps_property_order(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".json")
        GeneralUtilities.write_text_to_file(file, '{"b":1,"a":2}', self.encoding)

        try:
            # act
            sc.format_json_file(file)

            # assert
            assert GeneralUtilities.read_text_from_file(file, self.encoding) == '{\n  "b": 1,\n  "a": 2\n}\n'
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_format_json_file_uses_given_indentation(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".json")
        GeneralUtilities.write_text_to_file(file, '{"a":{"b":1}}', self.encoding)

        try:
            # act
            sc.format_json_file(file, 4)

            # assert
            assert GeneralUtilities.read_text_from_file(file, self.encoding) == '{\n    "a": {\n        "b": 1\n    }\n}\n'
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_format_json_file_keeps_non_ascii_characters_and_normalizes_line_endings(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".json")
        GeneralUtilities.write_text_to_file(file, '{\r\n"a":"ä"\r\n}', self.encoding)

        try:
            # act
            sc.format_json_file(file)

            # assert
            assert GeneralUtilities.read_binary_from_file(file) == '{\n  "a": "ä"\n}\n'.encode(self.encoding)
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_format_xml_file_keeps_namespace_of_root_element_as_default_namespace(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".nuspec")
        GeneralUtilities.write_text_to_file(file, '<package xmlns="http://schemas.microsoft.com/packaging/2011/10/nuspec.xsd"><metadata minClientVersion="2.12"><version>1.0.0</version></metadata></package>', self.encoding)

        try:
            # act
            sc.format_xml_file(file)

            # assert
            assert GeneralUtilities.read_text_from_file(file, self.encoding) == "<?xml version='1.0' encoding='utf-8'?>\n<package xmlns=\"http://schemas.microsoft.com/packaging/2011/10/nuspec.xsd\">\n  <metadata minClientVersion=\"2.12\">\n    <version>1.0.0</version>\n  </metadata>\n</package>\n"
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_format_xml_file_replaces_generated_namespace_prefix_by_default_namespace(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".nuspec")
        GeneralUtilities.write_text_to_file(file, '<ns0:package xmlns:ns0="http://schemas.microsoft.com/packaging/2011/10/nuspec.xsd"><ns0:metadata minClientVersion="2.12"><ns0:version>1.0.0</ns0:version></ns0:metadata></ns0:package>', self.encoding)

        try:
            # act
            sc.format_xml_file(file)

            # assert
            assert GeneralUtilities.read_text_from_file(file, self.encoding) == "<?xml version='1.0' encoding='utf-8'?>\n<package xmlns=\"http://schemas.microsoft.com/packaging/2011/10/nuspec.xsd\">\n  <metadata minClientVersion=\"2.12\">\n    <version>1.0.0</version>\n  </metadata>\n</package>\n"
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_format_xml_file_keeps_file_without_namespace_unchanged(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".csproj")
        GeneralUtilities.write_text_to_file(file, '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><Version>1.0.0</Version></PropertyGroup></Project>', self.encoding)

        try:
            # act
            sc.format_xml_file(file, add_xml_declaration=False)

            # assert
            assert GeneralUtilities.read_text_from_file(file, self.encoding) == "<Project Sdk=\"Microsoft.NET.Sdk\">\n  <PropertyGroup>\n    <Version>1.0.0</Version>\n  </PropertyGroup>\n</Project>\n"
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_replace_version_in_nuspec_file_replaces_version_in_prefixed_document(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".nuspec")
        GeneralUtilities.write_text_to_file(file, '<ns0:package xmlns:ns0="http://schemas.microsoft.com/packaging/2011/10/nuspec.xsd"><ns0:metadata><ns0:version>1.0.0</ns0:version></ns0:metadata></ns0:package>', self.encoding)

        try:
            # act
            sc.replace_version_in_nuspec_file(file, "2.3.4")

            # assert
            assert "<ns0:version>2.3.4</ns0:version>" in GeneralUtilities.read_text_from_file(file, self.encoding)
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_update_year_in_copyright_tags_updates_year_in_prefixed_document(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".nuspec")
        GeneralUtilities.write_text_to_file(file, '<ns0:package xmlns:ns0="http://schemas.microsoft.com/packaging/2011/10/nuspec.xsd"><ns0:metadata>\n<ns0:copyright>Copyright © 1999 by Someone</ns0:copyright>\n</ns0:metadata></ns0:package>', self.encoding)

        try:
            # act
            sc.update_year_in_copyright_tags(file)

            # assert
            assert f"<ns0:copyright>Copyright © {GeneralUtilities.get_now().year} by Someone</ns0:copyright>" in GeneralUtilities.read_text_from_file(file, self.encoding)
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_add_tooltips_to_chart_diagram_adds_title_for_datapoints(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".svg")
        content = '<svg xmlns="http://www.w3.org/2000/svg"><path aria-label="Date: 2026-01-01 00:00:00Z; Lines of Code: 42" aria-roledescription="point" d="M0,0"/></svg>'
        GeneralUtilities.write_text_to_file(file, content, self.encoding)

        try:
            # act
            amount_of_tooltips = sc.add_tooltips_to_chart_diagram(file)

            # assert
            assert amount_of_tooltips == 1
            titles = ET.XML(GeneralUtilities.read_text_from_file(file, self.encoding)).findall(f".//{{{self.svg_namespace}}}title")
            assert len(titles) == 1
            assert titles[0].text == "Date: 2026-01-01 00:00:00Z; Lines of Code: 42"
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    def test_add_tooltips_to_chart_diagram_ignores_elements_which_are_no_datapoints(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        file = os.path.join(tempfile.gettempdir(), str(uuid.uuid4())+".svg")
        content = '<svg xmlns="http://www.w3.org/2000/svg"><path aria-label="X-axis titled Date" aria-roledescription="axis" d="M0,0"/><path aria-roledescription="point" d="M0,0"/></svg>'
        GeneralUtilities.write_text_to_file(file, content, self.encoding)

        try:
            # act
            amount_of_tooltips = sc.add_tooltips_to_chart_diagram(file)

            # assert
            assert amount_of_tooltips == 0
            assert len(ET.XML(GeneralUtilities.read_text_from_file(file, self.encoding)).findall(f".//{{{self.svg_namespace}}}title")) == 0
        finally:
            GeneralUtilities.ensure_file_does_not_exist(file)

    xliff2_namespace = "urn:oasis:names:tc:xliff:document:2.0"

    def __write_xliff2_file(self, file: str, target_language: str, source: str, target: str) -> None:
        """An xliff2-file containing the single unit "greeting" with the given source-text, and - if target_language and target are
        given - with the given target-text in the state "translated". Used by the sync_xlf2_files-testcases below."""
        target_language_attribute = GeneralUtilities.empty_string if target_language is None else f' trgLang="{target_language}"'
        segment_content = f"<source>{source}</source>" if target is None else f'<source>{source}</source><target>{target}</target>'
        state_attribute = GeneralUtilities.empty_string if target is None else ' state="translated"'
        content = (
            '<?xml version="1.0" encoding="UTF-8" ?>'
            f'<xliff xmlns="{self.xliff2_namespace}" version="2.0" srcLang="en"{target_language_attribute}>'
            '<file id="flutterl10n" original="app_en.arb">'
            '<unit id="greeting">'
            f'<segment{state_attribute}>{segment_content}</segment>'
            '</unit></file></xliff>'
        )
        GeneralUtilities.write_text_to_file(file, content, self.encoding)

    def __read_segment_of_the_only_unit(self, file: str) -> ET.Element:
        return ET.XML(GeneralUtilities.read_text_from_file(file, self.encoding)).find(f".//{{{self.xliff2_namespace}}}segment")

    def test_sync_xlf2_files_updates_the_source_of_a_translated_unit_whose_source_changed(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        GeneralUtilities.ensure_directory_exists(folder)
        try:
            self.__write_xliff2_file(os.path.join(folder, "messages.xlf"), None, "Hello again", None)
            language_file = os.path.join(folder, "messages.de.xlf")
            self.__write_xliff2_file(language_file, "de", "Hello", "Hallo")

            # act
            sc.sync_xlf2_files("messages", ["de"], folder)

            # assert
            segment = self.__read_segment_of_the_only_unit(language_file)
            assert segment.find(f"{{{self.xliff2_namespace}}}source").text == "Hello again"
            #the translation which was written for the old source-text is not a translation of the new one, so the segment has to be
            #translated again; its target is kept until that happened.
            assert segment.get("state") == "initial"
            assert segment.find(f"{{{self.xliff2_namespace}}}target").text == "Hallo"
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(folder)

    def test_sync_xlf2_files_removes_the_files_of_languages_which_are_not_contained_anymore(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            self.__write_xliff2_file(os.path.join(folder, "messages.xlf"), None, "Hello", None)
            self.__write_xliff2_file(os.path.join(folder, "messages.de.xlf"), "de", "Hello", "Hallo")
            self.__write_xliff2_file(os.path.join(folder, "messages.ru.xlf"), "ru", "Hello", "Privet")
            self.__write_xliff2_file(os.path.join(folder, "messages.zh-CN.xlf"), "zh-CN", "Hello", "Ni hao")
            GeneralUtilities.write_text_to_file(os.path.join(folder, "messages.ru.txt"), "other file", self.encoding)

            # act
            ScriptCollectionCore().sync_xlf2_files("messages", ["de"], folder)

            # assert
            assert sorted(os.listdir(folder)) == ["messages.de.xlf", "messages.ru.txt", "messages.xlf"]

    def test_sync_xlf2_files_trims_the_texts_of_every_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            base_file = os.path.join(folder, "messages.xlf")
            language_file = os.path.join(folder, "messages.de.xlf")
            self.__write_xliff2_file(base_file, None, "  Hello \n", None)
            self.__write_xliff2_file(language_file, "de", "Hello", " Hallo ")

            # act
            ScriptCollectionCore().sync_xlf2_files("messages", ["de"], folder)

            # assert
            assert self.__read_segment_of_the_only_unit(base_file).find(f"{{{self.xliff2_namespace}}}source").text == "Hello"
            segment = self.__read_segment_of_the_only_unit(language_file)
            assert segment.find(f"{{{self.xliff2_namespace}}}target").text == "Hallo"
            assert segment.get("state") == "translated"

    def test_sync_xlf2_files_keeps_the_state_if_only_surrounding_whitespace_of_the_source_changed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            sc = ScriptCollectionCore()
            self.__write_xliff2_file(os.path.join(folder, "messages.xlf"), None, "Hello ", None)
            language_file = os.path.join(folder, "messages.de.xlf")
            self.__write_xliff2_file(language_file, "de", "Hello", "Hallo")

            # act
            sc.sync_xlf2_files("messages", ["de"], folder)

            # assert
            segment = self.__read_segment_of_the_only_unit(language_file)
            assert segment.get("state") == "translated"
            assert segment.find(f"{{{self.xliff2_namespace}}}source").text == "Hello"

    def test_sync_xlf2_files_fills_untranslated_units_by_the_two_stage_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            self.__write_xliff2_file(os.path.join(folder, "messages.xlf"), None, "Hello", None)
            for language in ["de", "de-AT", "fr", "fr-CH"]:
                self.__write_xliff2_file(os.path.join(folder, f"messages.{language}.xlf"), language, "Hello", None)
            self.__write_xliff2_file(os.path.join(folder, "messages.de.xlf"), "de", "Hello", "Hallo")

            # act
            ScriptCollectionCore().sync_xlf2_files("messages", ["de-AT", "de", "fr-CH", "fr"], folder)

            # assert
            for language, expected in [("de-AT", "Hallo"), ("fr", "Hello"), ("fr-CH", "Hello")]:
                segment = self.__read_segment_of_the_only_unit(os.path.join(folder, f"messages.{language}.xlf"))
                assert segment.find(f"{{{self.xliff2_namespace}}}target").text == expected, language
                assert segment.get("state") == "initial", language

    def test_sync_xlf2_files_returns_the_statistics_of_the_cultures_with_the_state_of_their_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            # A segment of a culture which shows the text of its language counts with the state of the language, because the
            # application shows that text. The segment itself stays in the state "initial", see __fill_untranslated_segments.
            self.__write_xliff2_file(os.path.join(folder, "messages.xlf"), None, "Hello", None)
            for language in ["de-AT", "fr", "fr-CH"]:
                self.__write_xliff2_file(os.path.join(folder, f"messages.{language}.xlf"), language, "Hello", None)
            self.__write_xliff2_file(os.path.join(folder, "messages.de.xlf"), "de", "Hello", "Hallo")

            # act
            statistics = ScriptCollectionCore().sync_xlf2_files("messages", ["de-AT", "de", "fr-CH", "fr"], folder)

            # assert
            assert sorted(statistics.keys()) == ["de", "de-AT", "fr", "fr-CH"]
            assert statistics["de-AT"][TranslationState.Translated] == 1.0
            assert statistics["fr-CH"][TranslationState.Initial] == 1.0
            assert self.__read_segment_of_the_only_unit(os.path.join(folder, "messages.de-AT.xlf")).get("state") == "initial"

    def test_sync_xlf2_files_updates_a_fallback_until_the_unit_is_translated(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            base_file = os.path.join(folder, "messages.xlf")
            language_file = os.path.join(folder, "messages.de.xlf")
            self.__write_xliff2_file(base_file, None, "Hello", None)
            self.__write_xliff2_file(language_file, "de", "Hello", None)
            sc = ScriptCollectionCore()
            sc.sync_xlf2_files("messages", ["de"], folder)
            self.__write_xliff2_file(base_file, None, "Good morning", None)

            # act
            sc.sync_xlf2_files("messages", ["de"], folder)

            # assert
            assert self.__read_segment_of_the_only_unit(language_file).find(f"{{{self.xliff2_namespace}}}target").text == "Good morning"

    def test_sync_xlf2_files_leaves_only_lf_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            base_file = os.path.join(folder, "messages.xlf")
            language_file = os.path.join(folder, "messages.de.xlf")
            self.__write_xliff2_file(base_file, None, "Hello", None)
            self.__write_xliff2_file(language_file, "de", "Hello", "Hallo")
            for file in (base_file, language_file):
                content = GeneralUtilities.read_binary_from_file(file).replace(b"\r\n", b"\n")
                GeneralUtilities.write_binary_to_file(file, content.replace(b"\n", b"\r\n"))

            # act
            ScriptCollectionCore().sync_xlf2_files("messages", ["de"], folder)

            # assert
            for file in (base_file, language_file):
                assert b"\r" not in GeneralUtilities.read_binary_from_file(file)

    def test_sync_xlf2_files_keeps_a_translated_unit_whose_source_did_not_change(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        GeneralUtilities.ensure_directory_exists(folder)
        try:
            self.__write_xliff2_file(os.path.join(folder, "messages.xlf"), None, "Hello", None)
            language_file = os.path.join(folder, "messages.de.xlf")
            self.__write_xliff2_file(language_file, "de", "Hello", "Hallo")

            # act
            sc.sync_xlf2_files("messages", ["de"], folder)

            # assert
            segment = self.__read_segment_of_the_only_unit(language_file)
            assert segment.find(f"{{{self.xliff2_namespace}}}source").text == "Hello"
            assert segment.get("state") == "translated"
            assert segment.find(f"{{{self.xliff2_namespace}}}target").text == "Hallo"
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(folder)

    def test_translate_xlf_files_in_folder_translates_the_languages_the_service_offers(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        GeneralUtilities.ensure_directory_exists(folder)
        try:
            self.__write_xliff2_file(os.path.join(folder, "messages.de.xlf"), "de", "Hello", None)
            self.__write_xliff2_file(os.path.join(folder, "messages.fr.xlf"), "fr", "Hello", None)

            # act
            with patch.object(ScriptCollectionCore, "get_supported_translation_languages", return_value={"de", "fr"}):
                with patch.object(ScriptCollectionCore, "translate", return_value="Hallo"):
                    sc.translate_xlf_files_in_folder(folder, "en", "https://translation-service.example.com")

            # assert
            for language in ["de", "fr"]:
                segment = self.__read_segment_of_the_only_unit(os.path.join(folder, f"messages.{language}.xlf"))
                assert segment.get("state") == "translated"
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(folder)

    def test_translate_xlf_files_in_folder_leaves_a_language_the_service_does_not_offer_untranslated(self) -> None:
        # arrange
        # A project states which languages it has; a translation-service knows a limited set of them. A language the
        # service does not know keeps its texts in the base-language and must not stop the languages it does know
        # from being translated.
        sc = ScriptCollectionCore()
        folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        GeneralUtilities.ensure_directory_exists(folder)
        try:
            unsupported_file = os.path.join(folder, "messages.tk.xlf")
            supported_file = os.path.join(folder, "messages.de.xlf")
            self.__write_xliff2_file(unsupported_file, "tk", "Hello", None)
            self.__write_xliff2_file(supported_file, "de", "Hello", None)

            # act
            with patch.object(ScriptCollectionCore, "get_supported_translation_languages", return_value={"de"}):
                with patch.object(ScriptCollectionCore, "translate", return_value="Hallo") as translate:
                    sc.translate_xlf_files_in_folder(folder, "en", "https://translation-service.example.com")

            # assert
            assert translate.call_count == 1
            assert self.__read_segment_of_the_only_unit(supported_file).get("state") == "translated"
            untranslated_segment = self.__read_segment_of_the_only_unit(unsupported_file)
            # A segment which was never translated has no state of its own, which is what "initial" means.
            assert untranslated_segment.get("state", "initial") == "initial"
            assert untranslated_segment.find(f"{{{self.xliff2_namespace}}}target") is None
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(folder)

    def test_translate_xlf_files_in_folder_does_not_use_a_translation_which_damages_the_placeholders(self) -> None:
        # arrange
        # A machine-translation can damage a placeholder (here "%1$s" becomes "%1$"). Such a text would let the
        # application show a wrong text or crash, so the segment has to stay untranslated.
        sc = ScriptCollectionCore()
        folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        GeneralUtilities.ensure_directory_exists(folder)
        try:
            language_file = os.path.join(folder, "messages.ru.xlf")
            self.__write_xliff2_file(language_file, "ru", "Version %1$s", None)

            # act
            with patch.object(ScriptCollectionCore, "get_supported_translation_languages", return_value={"ru"}):
                with patch.object(ScriptCollectionCore, "translate", return_value="Версия %1$"):
                    sc.translate_xlf_files_in_folder(folder, "en", "https://translation-service.example.com")

            # assert
            segment = self.__read_segment_of_the_only_unit(language_file)
            assert segment.get("state", "initial") == "initial"
            assert segment.find(f"{{{self.xliff2_namespace}}}target") is None
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(folder)

    def test_translate_xlf_files_in_folder_keeps_the_placeholders_of_the_source(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        folder = os.path.join(tempfile.gettempdir(), str(uuid.uuid4()))
        GeneralUtilities.ensure_directory_exists(folder)
        try:
            language_file = os.path.join(folder, "messages.de.xlf")
            self.__write_xliff2_file(language_file, "de", 'Objects of "<ph id="0" equiv="INTERPOLATION" disp="{{group}}"/>" for <ph id="1" equiv="{name}" disp="{name}"/>', None)

            # act
            with patch.object(ScriptCollectionCore, "get_supported_translation_languages", return_value={"de"}):
                with patch.object(ScriptCollectionCore, "translate", return_value='Objekte von "{ph0}" für {ph1}') as translate:
                    sc.translate_xlf_files_in_folder(folder, "en", "https://translation-service.example.com")

            # assert
            assert translate.call_args.args[0] == 'Objects of "{ph0}" for {ph1}'
            segment = self.__read_segment_of_the_only_unit(language_file)
            assert segment.get("state") == "translated"
            target = segment.find(f"{{{self.xliff2_namespace}}}target")
            assert target.text == 'Objekte von "'
            assert [placeholder.get("id") for placeholder in target] == ["0", "1"]
            assert target[0].get("disp") == "{{group}}"
            assert target[0].tail == '" für '
        finally:
            GeneralUtilities.ensure_directory_does_not_exist(folder)

    def test_split_image_address_and_tag_with_tag(self) -> None:
        # act
        result = ScriptCollectionCore.split_image_address_and_tag("myregistry.example.com/debian:12")

        # assert
        assert result == ("myregistry.example.com/debian", "12")

    def test_split_image_address_and_tag_without_tag(self) -> None:
        # act
        result = ScriptCollectionCore.split_image_address_and_tag("myregistry.example.com/debian")

        # assert
        assert result == ("myregistry.example.com/debian", "latest")

    def test_split_image_address_and_tag_with_port_and_tag(self) -> None:
        # act
        result = ScriptCollectionCore.split_image_address_and_tag("myregistry.example.com:5000/debian:12")

        # assert
        assert result == ("myregistry.example.com:5000/debian", "12")

    def test_split_image_address_and_tag_with_port_and_without_tag(self) -> None:
        # act
        result = ScriptCollectionCore.split_image_address_and_tag("myregistry.example.com:5000/debian")

        # assert
        assert result == ("myregistry.example.com:5000/debian", "latest")

    def test_error_is_timeout_error(self) -> None:
        # act & assert
        assert True == ScriptCollectionCore._ScriptCollectionCore__error_is_timeout_error(ValueError("net/http: TLS handshake timeout"))
        assert True == ScriptCollectionCore._ScriptCollectionCore__error_is_timeout_error(ValueError("dial tcp 192.0.2.1:443: i/o timeout"))
        assert True == ScriptCollectionCore._ScriptCollectionCore__error_is_timeout_error(ValueError("connect: connection timed out"))
        assert True == ScriptCollectionCore._ScriptCollectionCore__error_is_timeout_error(ValueError("context deadline exceeded"))
        assert False == ScriptCollectionCore._ScriptCollectionCore__error_is_timeout_error(ValueError("unauthorized: authentication required"))

    def test_docker_login_with_retry_retries_a_timeout_error(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        used_registries: list[str] = []

        def login_which_fails_with_a_timeout_in_the_first_attempt(sc_instance: ScriptCollectionCore, registry: str, username: str, password: str) -> None:
            used_registries.append(registry)
            if len(used_registries) == 1:
                raise ValueError("Program 'docker \"login\" ...' resulted in exitcode 1. (StdOut: '', StdErr: 'Error response from daemon: Get \"https://myregistry.example.com/v2/\": net/http: TLS handshake timeout')")

        with patch.object(ScriptCollectionCore, "docker_login", login_which_fails_with_a_timeout_in_the_first_attempt), patch.object(time, "sleep"):

            # act
            sc.docker_login_with_retry("myregistry.example.com", "user", "password")

        # assert
        assert used_registries == ["myregistry.example.com", "myregistry.example.com"]

    def test_docker_login_with_retry_does_not_retry_an_error_which_is_not_a_timeout_error(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        used_registries: list[str] = []

        def login_which_always_fails_with_wrong_credentials(sc_instance: ScriptCollectionCore, registry: str, username: str, password: str) -> NoReturn:
            used_registries.append(registry)
            raise ValueError("Program 'docker \"login\" ...' resulted in exitcode 1. (StdOut: '', StdErr: 'Error response from daemon: unauthorized: authentication required')")

        with patch.object(ScriptCollectionCore, "docker_login", login_which_always_fails_with_wrong_credentials), patch.object(time, "sleep"):

            # act & assert
            with self.assertRaises(ValueError):
                sc.docker_login_with_retry("myregistry.example.com", "user", "wrong-password")

        assert used_registries == ["myregistry.example.com"]

    def test_docker_login_passes_the_password_via_stdin_and_not_as_argument(self) -> None:
        # arrange
        program_runner = SimulatedRemoteProgramRunner(lambda: SudoPopen(0, GeneralUtilities.empty_string, GeneralUtilities.empty_string, 0))
        sc = ScriptCollectionCore()
        sc.program_runner = program_runner

        # act
        sc.docker_login("myregistry.example.com", "myuser", "mysecretpassword")

        # assert
        assert program_runner.executed_calls == [("docker", ["login", "myregistry.example.com", "--username", "myuser", "--password-stdin"], "mysecretpassword")]

    def test_increment_version_increments_the_patch_part(self) -> None:
        # arrange
        sc = ScriptCollectionCore()

        # act
        actual = sc.increment_version("1.2.9", False, False, True)

        # assert
        assert actual == "1.2.10"

    def test_increment_version_increments_the_minor_part_and_resets_the_patch_part(self) -> None:
        # arrange
        sc = ScriptCollectionCore()

        # act
        actual = sc.increment_version("1.2.3", False, True, False)

        # assert
        assert actual == "1.3.0"

    def test_increment_version_increments_the_major_part_and_resets_the_minor_and_patch_part(self) -> None:
        # arrange
        sc = ScriptCollectionCore()

        # act
        actual = sc.increment_version("1.2.3", True, False, False)

        # assert
        assert actual == "2.0.0"

    def test_increment_version_rejects_a_version_without_three_parts(self) -> None:
        # arrange
        sc = ScriptCollectionCore()

        # act & assert
        with self.assertRaises(ValueError):
            sc.increment_version("1.2", False, False, True)

    def test_is_patch_version_returns_true_for_a_version_with_a_patch_part_greater_zero(self) -> None:
        # act
        actual = ScriptCollectionCore.is_patch_version("1.2.10")

        # assert
        assert actual is True

    def test_is_patch_version_returns_false_for_a_version_with_patch_part_zero(self) -> None:
        # act
        actual = ScriptCollectionCore.is_patch_version("1.2.0")

        # assert
        assert actual is False

    def test_ensure_line_is_in_gitignore_creates_the_gitignore_file_when_it_does_not_exist(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as repository_folder:

            # act
            sc.ensure_line_is_in_gitignore(repository_folder, "Other/Artifacts")

            # assert
            assert GeneralUtilities.read_nonempty_lines_from_file(os.path.join(repository_folder, ".gitignore")) == ["Other/Artifacts"]

    def test_ensure_line_is_in_gitignore_appends_a_missing_line_and_keeps_the_existing_lines(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as repository_folder:
            gitignore_file = os.path.join(repository_folder, ".gitignore")
            GeneralUtilities.write_lines_to_file(gitignore_file, ["a", "b"])

            # act
            sc.ensure_line_is_in_gitignore(repository_folder, "c")

            # assert
            assert GeneralUtilities.read_nonempty_lines_from_file(gitignore_file) == ["a", "b", "c"]

    def test_ensure_line_is_in_gitignore_does_not_add_a_line_which_is_already_contained(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as repository_folder:
            gitignore_file = os.path.join(repository_folder, ".gitignore")
            GeneralUtilities.write_text_to_file(gitignore_file, "a\r\nb")

            # act
            sc.ensure_line_is_in_gitignore(repository_folder, "b")

            # assert
            assert GeneralUtilities.read_nonempty_lines_from_file(gitignore_file) == ["a", "b"]

    def test_path_is_allowed_within_base_folder_rejects_a_relative_path_which_climbs_out_of_the_base_folder(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as temp_folder:
            base_folder = os.path.join(temp_folder, "base")
            GeneralUtilities.ensure_directory_exists(base_folder)

            # act
            actual = sc.path_is_allowed_within_base_folder(os.path.join("..", "other", "file.txt"), base_folder, [])

        # assert
        assert actual is False

    def test_path_is_allowed_within_base_folder_rejects_the_excluded_folder_itself(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as base_folder:

            # act
            actual = sc.path_is_allowed_within_base_folder(os.path.join(base_folder, ".git"), base_folder, [".git"])

        # assert
        assert actual is False

    def test_path_is_allowed_within_base_folder_allows_a_sibling_whose_name_starts_with_the_name_of_an_excluded_folder(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as base_folder:

            # act
            actual = sc.path_is_allowed_within_base_folder(os.path.join(base_folder, ".github", "workflow.yml"), base_folder, [".git"])

        # assert
        # ".github" is not located inside ".git", it only shares its textual prefix.
        assert actual is True

    def test_check_python_ast_returns_no_findings_for_valid_files(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as folder:
            GeneralUtilities.write_text_to_file(os.path.join(folder, "valid.py"), "x = 1\n")

            # act
            actual = sc.check_python_ast(folder)

        # assert
        assert len(actual) == 0, actual

    def test_check_python_ast_reports_the_file_and_the_line_of_a_syntax_error(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as folder:
            invalid_file = os.path.join(folder, "sub", "invalid.py")
            GeneralUtilities.ensure_directory_exists(os.path.dirname(invalid_file))
            GeneralUtilities.write_text_to_file(invalid_file, "x = 1\ndef f(:\n")
            GeneralUtilities.write_text_to_file(os.path.join(folder, "notpython.txt"), "def f(:\n")

            # act
            actual = sc.check_python_ast(folder)

        # assert
        assert len(actual) == 1
        assert actual[0][0] == invalid_file
        assert actual[0][1] == 2

    def test_check_python_ast_rejects_a_path_which_does_not_exist(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as folder:
            missing_path = os.path.join(folder, "missing")

            # act & assert
            with self.assertRaises(ValueError):
                sc.check_python_ast(missing_path)

    def test_get_real_git_folder_returns_the_git_folder_of_a_normal_repository(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as repository_folder:
            git_folder = os.path.join(repository_folder, ".git")
            GeneralUtilities.ensure_directory_exists(git_folder)

            # act
            actual = sc.get_real_git_folder(repository_folder)

        # assert
        assert actual == git_folder

    def test_get_real_git_folder_resolves_a_relative_gitdir_of_a_git_file(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as temp_folder:
            repository_folder = os.path.join(temp_folder, "submodule")
            real_git_folder = os.path.join(temp_folder, "modules", "submodule")
            GeneralUtilities.ensure_directory_exists(repository_folder)
            GeneralUtilities.ensure_directory_exists(real_git_folder)
            GeneralUtilities.write_text_to_file(os.path.join(repository_folder, ".git"), "gitdir: ../modules/submodule\n")

            # act
            actual = sc.get_real_git_folder(repository_folder)

        # assert
        assert os.path.normcase(actual) == os.path.normcase(os.path.normpath(real_git_folder))

    def test_get_real_git_folder_rejects_a_git_file_without_gitdir_entry(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as repository_folder:
            GeneralUtilities.write_text_to_file(os.path.join(repository_folder, ".git"), "something else\n")

            # act & assert
            with self.assertRaises(ValueError):
                sc.get_real_git_folder(repository_folder)

    def test_get_real_git_folder_rejects_a_gitdir_which_does_not_exist(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as repository_folder:
            GeneralUtilities.write_text_to_file(os.path.join(repository_folder, ".git"), "gitdir: ../does-not-exist\n")

            # act & assert
            with self.assertRaises(ValueError):
                sc.get_real_git_folder(repository_folder)

    def test_get_real_git_folder_rejects_a_folder_which_is_no_repository(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        with tempfile.TemporaryDirectory() as folder:

            # act & assert
            with self.assertRaises(ValueError):
                sc.get_real_git_folder(folder)


    @staticmethod
    def __create_webp_file(file: str, color: tuple[int, int, int]) -> None:
        Image.new("RGB", (4, 3), color).save(file, "WEBP", lossless=True)

    def test_convert_webp_to_png_creates_png_with_same_content(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            input_file = os.path.join(folder, "input.webp")
            output_file = os.path.join(folder, "output.png")
            ScriptCollectionCoreTests.__create_webp_file(input_file, (10, 20, 30))
            ScriptCollectionCore().convert_webp_to_png(input_file, output_file, False)
            with Image.open(output_file) as result:
                self.assertEqual("PNG", result.format)
                self.assertEqual((4, 3), result.size)
                self.assertEqual((10, 20, 30), result.convert("RGB").getpixel((0, 0)))

    def test_convert_webp_to_png_fails_if_output_file_exists_and_replace_is_not_set(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            input_file = os.path.join(folder, "input.webp")
            output_file = os.path.join(folder, "output.png")
            ScriptCollectionCoreTests.__create_webp_file(input_file, (10, 20, 30))
            GeneralUtilities.write_binary_to_file(output_file, b"existing")
            with self.assertRaises(ValueError):
                ScriptCollectionCore().convert_webp_to_png(input_file, output_file, False)
            self.assertEqual(b"existing", GeneralUtilities.read_binary_from_file(output_file))

    def test_convert_webp_to_png_overwrites_output_file_if_replace_is_set(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            input_file = os.path.join(folder, "input.webp")
            output_file = os.path.join(folder, "output.png")
            ScriptCollectionCoreTests.__create_webp_file(input_file, (10, 20, 30))
            GeneralUtilities.write_binary_to_file(output_file, b"existing")
            ScriptCollectionCore().convert_webp_to_png(input_file, output_file, True)
            with Image.open(output_file) as result:
                self.assertEqual("PNG", result.format)

    def test_convert_webp_to_png_fails_if_input_file_does_not_exist(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            output_file = os.path.join(folder, "output.png")
            with self.assertRaises(ValueError):
                ScriptCollectionCore().convert_webp_to_png(os.path.join(folder, "missing.webp"), output_file, False)
            self.assertFalse(os.path.exists(output_file))

    def test_convert_webp_to_png_fails_if_input_file_is_not_webp(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            input_file = os.path.join(folder, "input.webp")
            output_file = os.path.join(folder, "output.png")
            Image.new("RGB", (4, 3), (10, 20, 30)).save(input_file, "PNG")
            with self.assertRaises(ValueError):
                ScriptCollectionCore().convert_webp_to_png(input_file, output_file, False)
            self.assertFalse(os.path.exists(output_file))

    @staticmethod
    def __create_jpeg_file(file: str, size: tuple[int, int], minimal_file_size: int) -> bytes:
        """Creates a jpeg-file with exif-data and returns these exif-data. The file is filled up to the minimal file-size with bytes after the end of the image."""
        exif = Image.Exif()
        exif[0x0110] = "TestCamera"  # model
        exif[0x0112] = 6  # orientation
        exif.get_ifd(0x8769)[0x9003] = "2026:12:31 12:00:00"  # date of the recording
        exif.get_ifd(0x8825)[1] = "N"  # gps-latitude-reference
        Image.new("RGB", size, (10, 20, 30)).save(file, "JPEG", exif=exif, icc_profile=b"test-profile")
        content = GeneralUtilities.read_binary_from_file(file)
        GeneralUtilities.write_binary_to_file(file, content + bytes(max(0, minimal_file_size - len(content))))
        with Image.open(file) as image:
            return image.info["exif"]

    def test_compress_image_scales_down_and_preserves_metadata(self) -> None:
        for size, expected_size in [((4000, 3000), (2000, 1500)), ((3000, 4000), (1500, 2000)), ((2001, 1000), (2000, 1000))]:
            with self.subTest(size=size), tempfile.TemporaryDirectory() as folder:
                file = os.path.join(folder, "photo.jpg")
                exif = ScriptCollectionCoreTests.__create_jpeg_file(file, size, 1000000)
                self.assertTrue(ScriptCollectionCore().compress_image(file))
                with Image.open(file) as result:
                    self.assertEqual("JPEG", result.format)
                    self.assertEqual(expected_size, result.size)
                    self.assertEqual(exif, result.info["exif"])
                    self.assertEqual(b"test-profile", result.info["icc_profile"])
                self.assertEqual(["photo.jpg"], os.listdir(folder))

    def test_compress_image_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = os.path.join(folder, "photo.jpg")
            # noise can hardly be compressed, so the file is still larger than 1 MB after the first run
            Image.effect_noise((3000, 3000), 100).save(file, "JPEG", quality=95)
            self.assertTrue(ScriptCollectionCore().compress_image(file))
            content_after_first_run = GeneralUtilities.read_binary_from_file(file)
            self.assertGreater(len(content_after_first_run), 1000000)
            self.assertFalse(ScriptCollectionCore().compress_image(file))
            self.assertEqual(content_after_first_run, GeneralUtilities.read_binary_from_file(file))

    def test_compress_image_does_not_change_file_if_not_both_limits_are_reached(self) -> None:
        for size, file_size in [((2000, 2000), 1500000), ((4000, 3000), 999999)]:
            with self.subTest(size=size), tempfile.TemporaryDirectory() as folder:
                file = os.path.join(folder, "photo.jpg")
                ScriptCollectionCoreTests.__create_jpeg_file(file, size, file_size)
                content = GeneralUtilities.read_binary_from_file(file)
                self.assertEqual(file_size, len(content))
                self.assertFalse(ScriptCollectionCore().compress_image(file))
                self.assertEqual(content, GeneralUtilities.read_binary_from_file(file))

    def test_compress_image_supports_mpo_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = os.path.join(folder, "photo.jpg")
            noise = Image.effect_noise((3000, 2000), 100)
            noise.save(file, "MPO", save_all=True, append_images=[noise.resize((300, 200))])
            self.assertTrue(ScriptCollectionCore().compress_image(file))
            with Image.open(file) as result:
                self.assertEqual("JPEG", result.format)
                self.assertEqual((2000, 1333), result.size)

    def test_compress_image_fails_if_file_is_not_a_jpeg_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            file = os.path.join(folder, "photo.jpg")
            Image.new("RGB", (4, 3), (10, 20, 30)).save(file, "PNG")
            content = GeneralUtilities.read_binary_from_file(file)
            with self.assertRaises(ValueError):
                ScriptCollectionCore().compress_image(file)
            self.assertEqual(content, GeneralUtilities.read_binary_from_file(file))

    def test_compress_image_fails_if_file_does_not_exist(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                ScriptCollectionCore().compress_image(os.path.join(folder, "missing.jpg"))

    def test_push_nuget_build_artifact_runs_outside_of_the_folder_of_the_package(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            # a NuGet.config with "<clear />" next to the package would hide the package-sources of the user-level-configuration if the push
            # was done in that folder, so the push must be done from the temp-folder and the package must be given by its absolute path.
            nupkg_file = os.path.join(folder, "MyPackage.1.0.0.nupkg")
            GeneralUtilities.write_binary_to_file(nupkg_file, b"")
            sc = ScriptCollectionCore()
            with patch.object(sc, "run_program_argsasarray") as run_program_argsasarray:
                # act
                sc.push_nuget_build_artifact(nupkg_file, "MySource", "MyApiKey")
                # assert
                run_program_argsasarray.assert_called_once()
                arguments = run_program_argsasarray.call_args.args
                self.assertEqual("dotnet", arguments[0])
                self.assertEqual(["nuget", "push", os.path.abspath(nupkg_file), "--force-english-output", "--source", "MySource", "--api-key", "MyApiKey"], arguments[1])
                self.assertEqual(GeneralUtilities.get_temp_folder(), arguments[2])
                self.assertNotIn("MyApiKey", run_program_argsasarray.call_args.kwargs["arguments_for_log"])

    def test_push_nuget_build_artifact_without_api_key_does_not_pass_an_api_key(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            nupkg_file = os.path.join(folder, "MyPackage.1.0.0.nupkg")
            GeneralUtilities.write_binary_to_file(nupkg_file, b"")
            sc = ScriptCollectionCore()
            with patch.object(sc, "run_program_argsasarray") as run_program_argsasarray:
                # act
                sc.push_nuget_build_artifact(nupkg_file, "MySource")
                # assert
                self.assertNotIn("--api-key", run_program_argsasarray.call_args.args[1])

    def test_format_markdown_files_in_folder_with_consider_git_formats_only_not_ignored_and_not_excluded_markdown_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            sc = ScriptCollectionCore()
            sc.run_program_argsasarray("git", ["init"], folder)
            GeneralUtilities.write_text_to_file(os.path.join(folder, ".gitignore"), "Ignored.md\n", self.encoding)
            formatted = ["File.md", "Sub/File.MD", "Sub/Other/Keep.md"]
            unchanged = ["File.txt", "Ignored.md", "Excluded/File.md", "Sub/Excluded/Deeper/File.md", "Sub/Skipped.md", "Skipped.md"]
            for file in formatted+unchanged:
                path = os.path.join(folder, file)
                GeneralUtilities.ensure_directory_exists(os.path.dirname(path))
                GeneralUtilities.write_text_to_file(path, "-a\n", self.encoding)

            # act
            sc.format_markdown_files_in_folder(folder, ["Excluded/", "Sub/Excluded", "**/Skipped.md"], True)

            # assert
            for file in formatted:
                self.assertEqual("- a\n", GeneralUtilities.read_text_from_file(os.path.join(folder, file), self.encoding), file)
            for file in unchanged:
                self.assertEqual("-a\n", GeneralUtilities.read_text_from_file(os.path.join(folder, file), self.encoding), file)

    def test_format_markdown_files_in_folder_applies_the_ignore_file_of_the_repository_only_with_consider_git(self) -> None:
        for consider_git, expected_content_of_excluded_files in [(True, "-a\n"), (False, "- a\n")]:
            with self.subTest(consider_git=consider_git), tempfile.TemporaryDirectory() as folder:
                # arrange
                sc = ScriptCollectionCore()
                sc.run_program_argsasarray("git", ["init"], folder)
                ignore_file = os.path.join(folder, ".ScriptCollection", "MarkdownFormatterIgnore.txt")
                GeneralUtilities.ensure_directory_exists(os.path.dirname(ignore_file))
                GeneralUtilities.write_text_to_file(ignore_file, "# comment\n\n  Excluded/  \n**/Skipped.md\n", self.encoding)
                excluded = ["Excluded/File.md", "Sub/Skipped.md"]
                for file in excluded+["File.md"]:
                    path = os.path.join(folder, file)
                    GeneralUtilities.ensure_directory_exists(os.path.dirname(path))
                    GeneralUtilities.write_text_to_file(path, "-a\n", self.encoding)

                # act
                sc.format_markdown_files_in_folder(folder, [], consider_git)

                # assert
                self.assertEqual("- a\n", GeneralUtilities.read_text_from_file(os.path.join(folder, "File.md"), self.encoding))
                for file in excluded:
                    self.assertEqual(expected_content_of_excluded_files, GeneralUtilities.read_text_from_file(os.path.join(folder, file), self.encoding), file)

    def test_format_markdown_files_in_folder_without_consider_git_formats_also_ignored_files_without_repository(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            formatted = ["File.md", "Ignored.md", "Sub/File.MD"]
            unchanged = ["File.txt", ".git/File.md", "Excluded/File.md"]
            GeneralUtilities.write_text_to_file(os.path.join(folder, ".gitignore"), "Ignored.md\n", self.encoding)
            for file in formatted+unchanged:
                path = os.path.join(folder, file)
                GeneralUtilities.ensure_directory_exists(os.path.dirname(path))
                GeneralUtilities.write_text_to_file(path, "-a\n", self.encoding)

            # act
            ScriptCollectionCore().format_markdown_files_in_folder(folder, ["Excluded"], False)

            # assert
            for file in formatted:
                self.assertEqual("- a\n", GeneralUtilities.read_text_from_file(os.path.join(folder, file), self.encoding), file)
            for file in unchanged:
                self.assertEqual("-a\n", GeneralUtilities.read_text_from_file(os.path.join(folder, file), self.encoding), file)

    def test_format_markdown_files_in_folder_with_consider_git_fails_if_folder_is_not_a_repository(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            file = os.path.join(folder, "File.md")
            GeneralUtilities.write_text_to_file(file, "-a\n", self.encoding)

            # act and assert
            with self.assertRaises(ValueError):
                ScriptCollectionCore().format_markdown_files_in_folder(folder, [], True)
            self.assertEqual("-a\n", GeneralUtilities.read_text_from_file(file, self.encoding))

    def test_format_markdown_files_in_folder_fails_if_folder_does_not_exist(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                ScriptCollectionCore().format_markdown_files_in_folder(os.path.join(folder, "Missing"), [], False)

    def test_normalize_invisible_characters_of_files_in_folder_lists_the_files_only_once_and_normalizes_only_matching_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            sc = ScriptCollectionCore()
            sc.run_program_argsasarray("git", ["init"], folder)
            GeneralUtilities.write_binary_to_file(os.path.join(folder, ".gitignore"), b"Ignored.md\n")
            markdown_file = os.path.join(folder, "File.md")
            json_file = os.path.join(folder, "File.json")
            jsonl_file = os.path.join(folder, "File.jsonl")
            other_file = os.path.join(folder, "File.cs")
            ignored_file = os.path.join(folder, "Ignored.md")
            for file in [markdown_file, json_file, jsonl_file, other_file, ignored_file]:
                GeneralUtilities.write_binary_to_file(file, b"a\r\nb\r\n")
            with patch.object(sc, "get_not_git_ignored_files_of_folder", wraps=sc.get_not_git_ignored_files_of_folder) as get_not_git_ignored_files_of_folder:
                # act
                sc.normalize_invisible_characters_of_files_in_folder(folder, ["md", "json"])
                # assert
                self.assertEqual(1, get_not_git_ignored_files_of_folder.call_count)
            self.assertEqual(b"a\nb\n", GeneralUtilities.read_binary_from_file(markdown_file))
            self.assertEqual(b"a\nb\n", GeneralUtilities.read_binary_from_file(json_file))
            self.assertEqual(b"a\r\nb\r\n", GeneralUtilities.read_binary_from_file(jsonl_file))
            self.assertEqual(b"a\r\nb\r\n", GeneralUtilities.read_binary_from_file(other_file))
            self.assertEqual(b"a\r\nb\r\n", GeneralUtilities.read_binary_from_file(ignored_file))

    def test_generate_certificate_generates_an_ecdsa_key_and_a_matching_key_usage(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            sc = ScriptCollectionCore()
            with patch.object(sc, "run_program_argsasarray") as run_program_argsasarray:
                # act
                sc.generate_certificate(folder, "example.test.local", "Example", "DE", "SubjST", "SubjL", "SubjO", "SubjOU")
            # assert
            key_generation_arguments = run_program_argsasarray.call_args_list[0].args[1]
            self.assertEqual(["genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-out", "Example.key"], key_generation_arguments)
            san_configuration = GeneralUtilities.read_text_from_file(os.path.join(folder, "Example.san.conf"))
            self.assertRegex(san_configuration, r"(?m)^keyUsage\s+= critical, digitalSignature\r?$")
            self.assertNotIn("keyEncipherment", san_configuration)

# TODO all testcases should be independent of epew
