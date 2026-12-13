import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from ..ScriptCollection.GeneralUtilities import GeneralUtilities
from ..ScriptCollection.OCIImages.OCIImageManager import OCIImageManager
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore
from ..ScriptCollection.SCLog import LogLevel
from ..ScriptCollection.TFCPS.TFCPS_CodeUnitSpecific_Base import TFCPS_CodeUnitSpecific_Base
from ..ScriptCollection.TFCPS.TFCPS_CodeUnit_BuildCodeUnits import TFCPS_CodeUnit_BuildCodeUnits
from ..ScriptCollection.TFCPS.TFCPS_ProjectLinting import TFCPS_ProjectLinting
from ..ScriptCollection.TFCPS.TFCPS_Tools_General import TFCPS_Tools_General, CommonProjectStructureVersion, SupportedCommonProjectStructureVersions
from ..ScriptCollection.TFCPS.Docker.TFCPS_CodeUnitSpecific_Docker import TFCPS_CodeUnitSpecific_Docker_Functions
from ..ScriptCollection.TFCPS.Flutter.TFCPS_CodeUnitSpecific_Flutter import TFCPS_CodeUnitSpecific_Flutter_Functions
from .test_OCIImageManager import create_oci_image_manager, create_repository


def rewrite_flutter_coverage_package_names(cobertura_xml_content: str, codeunit_name: str) -> str:
    """Calls the private TFCPS_CodeUnitSpecific_Flutter_Functions.__rewrite_flutter_coverage_package_names for a test,
    the same way generate_toc_md_file_content_for_toc_yml_content above accesses another private method."""
    # pylint:disable=protected-access
    rewrite = TFCPS_CodeUnitSpecific_Flutter_Functions._TFCPS_CodeUnitSpecific_Flutter_Functions__rewrite_flutter_coverage_package_names
    return rewrite(cobertura_xml_content, codeunit_name)


def rewrite_vendored_pubspec_path_dependencies(codeunit_folder: str) -> None:
    """Calls the private TFCPS_CodeUnitSpecific_Flutter_Functions.__rewrite_vendored_pubspec_path_dependencies for a
    test, the same way rewrite_flutter_coverage_package_names above accesses another private method."""
    # pylint:disable=protected-access
    rewrite = TFCPS_CodeUnitSpecific_Flutter_Functions._TFCPS_CodeUnitSpecific_Flutter_Functions__rewrite_vendored_pubspec_path_dependencies
    rewrite(codeunit_folder)


def get_build_arguments_for_images_of_repository(repository: str, oci_image_manager: OCIImageManager) -> list[str]:
    """Calls the private TFCPS_CodeUnitSpecific_Docker_Functions.__get_build_arguments_for_images_of_repository for a test,
    the same way rewrite_flutter_coverage_package_names above accesses another private method.
    The method only needs the repository-folder and the image-manager of its instance, so it is called with a stand-in which
    provides exactly these two instead of with a real codeunit, which would require a whole codeunit-folder on disk."""
    # pylint:disable=protected-access
    get_arguments = TFCPS_CodeUnitSpecific_Docker_Functions._TFCPS_CodeUnitSpecific_Docker_Functions__get_build_arguments_for_images_of_repository
    tfcps_tools_general = SimpleNamespace(oci_image_manager=oci_image_manager)
    return get_arguments(SimpleNamespace(get_repository_folder=lambda: repository, tfcps_Tools_General=tfcps_tools_general))


def build_image_archive(codeunit_folder: str, build_arguments: list[str], target_file: str) -> list[str]:
    """Calls the private TFCPS_CodeUnitSpecific_Docker_Functions.__build_image_archive for a test, the same way
    get_build_arguments_for_images_of_repository above accesses another private method, and returns the arguments docker was
    called with.
    Docker is replaced by a stand-in which only writes a file to the destination given in the output-argument, so the test does
    not require docker."""
    # pylint:disable=protected-access
    build_archive = TFCPS_CodeUnitSpecific_Docker_Functions._TFCPS_CodeUnitSpecific_Docker_Functions__build_image_archive
    recorded_arguments: list[str] = []

    def run_docker(program: str, arguments: list[str], working_directory: str, **_) -> None:
        recorded_arguments.extend([program, working_directory]+arguments)
        output_argument = arguments[arguments.index("--output")+1]
        GeneralUtilities.write_text_to_file(output_argument.removeprefix("type=docker,dest="), "image-archive")

    sc = SimpleNamespace(run_program_argsasarray_with_retry=run_docker)
    build_archive(SimpleNamespace(_protected_sc=sc, get_codeunit_folder=lambda: codeunit_folder, get_verbosity=lambda: LogLevel.Information), build_arguments, target_file)
    return recorded_arguments


def write_vendored_pubspec(dependent_codeunits_folder: str, codeunit_name: str, flavor: str, package_name: str, pubspec_content: str) -> str:
    """Writes pubspec_content as the vendored copy of package_name (of codeunit_name, in the given "SourceCode"- or
    "BuildResult_SourceCode"-flavor) inside dependent_codeunits_folder, the same shape
    copy_artifacts_from_dependent_code_units produces, and returns the written file's path."""
    package_folder = os.path.join(dependent_codeunits_folder, codeunit_name, flavor, package_name)
    GeneralUtilities.ensure_directory_exists(package_folder)
    pubspec_file = os.path.join(package_folder, "pubspec.yaml")
    GeneralUtilities.write_text_to_file(pubspec_file, pubspec_content)
    return pubspec_file


def get_bom_content(lockfile_content: str, codeunit_name: str, codeunit_version: str) -> str:
    """Writes lockfile_content as a "pubspec.lock" into a temporary folder and returns the bill-of-materials
    TFCPS_CodeUnitSpecific_Flutter_Functions generates for it, the same way rewrite_flutter_coverage_package_names
    above accesses another private method."""
    # pylint:disable=protected-access
    get_content = TFCPS_CodeUnitSpecific_Flutter_Functions._TFCPS_CodeUnitSpecific_Flutter_Functions__get_bom_content
    with tempfile.TemporaryDirectory() as temporary_folder:
        lockfile = os.path.join(temporary_folder, "pubspec.lock")
        GeneralUtilities.write_text_to_file(lockfile, lockfile_content)
        return get_content(lockfile, codeunit_name, codeunit_version)

def generate_toc_md_file_content_for_toc_yml_content(toc_yml_content: str) -> str:
    """Writes the given toc.yml-content to a temporary file and returns the generated toc.md-content for it."""
    # pylint:disable=protected-access
    generate_toc_md_file_content = TFCPS_CodeUnitSpecific_Base._TFCPS_CodeUnitSpecific_Base__generate_toc_md_file_content
    with tempfile.TemporaryDirectory() as temporary_folder:
        toc_file = os.path.join(temporary_folder, "toc.yml")
        GeneralUtilities.write_text_to_file(toc_file, toc_yml_content)
        return generate_toc_md_file_content(toc_file)


def write_product_information_file(repository: str, required_environment_variable_names: list[str], declare_required_environment_variables: bool = True) -> str:
    """Writes a minimal '<repository>/.ScriptCollection/ProductInformation.xml' which declares the given environment-variables as required.
    The declaration-element is always written (empty when no variable is given), because it is required; only a test which verifies
    exactly that sets 'declare_required_environment_variables' to false."""
    scriptcollection_folder = os.path.join(repository, ".ScriptCollection")
    GeneralUtilities.ensure_directory_exists(scriptcollection_folder)
    product_information_file = os.path.join(scriptcollection_folder, "ProductInformation.xml")
    if declare_required_environment_variables:
        declarations = GeneralUtilities.empty_string.join(f"<cps:requiredenvironmentvariable>{name}</cps:requiredenvironmentvariable>" for name in required_environment_variable_names)
        required_environment_variables_element = f"<cps:requiredenvironmentvariables>{declarations}</cps:requiredenvironmentvariables>"
    else:
        required_environment_variables_element = GeneralUtilities.empty_string
    GeneralUtilities.write_text_to_file(product_information_file, f"""<?xml version="1.0" encoding="UTF-8"?>
<cps:productinformation xmlns:cps="{TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)}">
    <cps:producttitle>TestProduct</cps:producttitle>
    <cps:remoteaddress>https://example.com/TestProduct</cps:remoteaddress>
    {required_environment_variables_element}
</cps:productinformation>
""")
    return product_information_file


def create_build_codeunits_for_folder(repository: str) -> TFCPS_CodeUnit_BuildCodeUnits:
    """Returns a TFCPS_CodeUnit_BuildCodeUnits for the given folder. The folder is turned into something the constructor accepts as a
    git-repository by creating its '.git'-folder, which is sufficient here because the tests which use this only exercise a single
    build-step and therefore never run a git-command."""
    GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
    return TFCPS_CodeUnit_BuildCodeUnits(repository, LogLevel.Information, "Development", None, True, False, False)


def update_openspec(build_codeunits: TFCPS_CodeUnit_BuildCodeUnits) -> None:
    """Runs the openspec-update-step of the given build."""
    # pylint:disable=protected-access
    build_codeunits._TFCPS_CodeUnit_BuildCodeUnits__update_openspec()


def write_openspec_configuration_file(repository: str) -> str:
    """Writes the file whose existence declares that the repository uses openspec."""
    openspec_folder = os.path.join(repository, "openspec")
    GeneralUtilities.ensure_directory_exists(openspec_folder)
    configuration_file = os.path.join(openspec_folder, "config.yaml")
    GeneralUtilities.write_text_to_file(configuration_file, "schema: spec-driven\n")
    return configuration_file


def write_openspec_skill(repository: str) -> None:
    """Writes a skill which openspec deploys during its initialization, which declares that openspec is already initialized in the repository."""
    skill_folder = os.path.join(repository, ".agents", "skills", "openspec-explore")
    GeneralUtilities.ensure_directory_exists(skill_folder)
    GeneralUtilities.write_text_to_file(os.path.join(skill_folder, "SKILL.md"), "content of an openspec-skill")


@contextmanager
def isolated_scriptcollection_configuration(configuration_folder: str):
    """Makes the given folder the machine-wide configuration of the code under test, instead of the real configuration of the machine
    which runs the test. Both sources of that configuration have to be replaced: the configuration-folder of the current user and the
    folder which a host mounts into a build-container, which has precedence over it (see
    ScriptCollectionCore.get_environment_variables_file_in_container). Replacing only the first one would leave a testcase depending on
    where it runs, because these testcases themselves run inside a build-container whose host mounted its real configuration into it."""
    not_mounted_file = os.path.join(configuration_folder, "NotMounted", "EnvironmentVariables.csv")
    with patch.object(GeneralUtilities, "get_scriptcollection_configuration_folder", return_value=configuration_folder), patch.object(ScriptCollectionCore, "get_environment_variables_file_in_container", lambda self: not_mounted_file):
        yield


def write_environment_variables_configuration_file(configuration_folder: str, lines: list[str]) -> str:
    """Writes the file which defines where the values of the required environment-variables come from into the given
    configuration-folder (which a test uses instead of the configuration-folder of the current user)."""
    file = os.path.join(configuration_folder, "TFCPS", "EnvironmentVariables.csv")
    GeneralUtilities.ensure_directory_exists(os.path.dirname(file))
    GeneralUtilities.write_lines_to_file(file, ["EnvVariableName;Kind;Value"]+lines)
    return file


def write_additional_required_environment_variables_file(configuration_folder: str, lines: list[str]) -> str:
    """Writes the file which declares the environment-variables which are additionally required for every codeunit-build on the
    machine into the given configuration-folder (which a test uses instead of the configuration-folder of the current user)."""
    file = os.path.join(configuration_folder, "TFCPS", "AdditionalRequiredEnvironmentVariables.txt")
    GeneralUtilities.ensure_directory_exists(os.path.dirname(file))
    GeneralUtilities.write_lines_to_file(file, lines)
    return file


def create_tools_with_recorded_certificate_commands() -> tuple[TFCPS_Tools_General, list[str]]:
    """Returns a TFCPS_Tools_General whose openssl-commands only record under which filename they were called instead of
    really running openssl, so a test can check whether a certificate would be generated (and under which name) without
    needing openssl and a certificate-authority on the machine which runs the test."""
    recorded_calls = []
    sc = ScriptCollectionCore()
    sc.generate_certificate = lambda folder, domain, filename, *arguments: recorded_calls.append(f"generate_certificate:{filename}")
    sc.generate_certificate_sign_request = lambda folder, domain, filename, *arguments: recorded_calls.append(f"generate_certificate_sign_request:{filename}")
    sc.sign_certificate = lambda folder, ca_folder, ca_name, domain, filename: recorded_calls.append(f"sign_certificate:{filename}")
    sc.find_last_file_by_extension = lambda folder, extension: os.path.join(folder, f"TestProductCA.{extension}")
    return (TFCPS_Tools_General(sc), recorded_calls)


def create_tools_with_recorded_npm_commands() -> tuple[TFCPS_Tools_General, list[str]]:
    """Returns a TFCPS_Tools_General whose epew-calls only record the arguments they were called with instead of really
    running npm, so a test can check whether do_npm_install would install the dependencies without needing npm and network-access.
    Like the real 'npm clean-install' every call ensures that the node_modules-folder exists."""
    recorded_calls = []
    sc = ScriptCollectionCore()

    def run_with_epew(program: str, arguments: str, working_directory: str, *other_arguments, **other_keyword_arguments) -> None:
        recorded_calls.append(f"{program} {arguments}")
        GeneralUtilities.ensure_directory_exists(os.path.join(working_directory, "node_modules"))
    sc.run_with_epew = run_with_epew
    return (TFCPS_Tools_General(sc), recorded_calls)


def write_npm_dependency_files(package_json_folder: str, package_json_content: str, package_lock_json_content: str) -> None:
    GeneralUtilities.write_text_to_file(os.path.join(package_json_folder, "package.json"), package_json_content)
    GeneralUtilities.write_text_to_file(os.path.join(package_json_folder, "package-lock.json"), package_lock_json_content)


def generate_certificate_for_development_purposes(tools: TFCPS_Tools_General, service_name: str, resources_folder: str, ca_folder: str) -> None:
    """Calls the private TFCPS_Tools_General.__generate_certificate_for_development_purposes for a test, the same way
    rewrite_flutter_coverage_package_names above accesses another private method."""
    # pylint:disable=protected-access
    tools._TFCPS_Tools_General__generate_certificate_for_development_purposes(service_name, resources_folder, ca_folder)


def add_github_api_key(tools: TFCPS_Tools_General, headers: dict) -> dict:
    """Calls the private TFCPS_Tools_General.__add_github_api_key_if_available for a test, the same way
    rewrite_flutter_coverage_package_names above accesses another private method."""
    # pylint:disable=protected-access
    return tools._TFCPS_Tools_General__add_github_api_key_if_available(headers)


class TasksForCommonProjectStructureTests(unittest.TestCase):

    def test_sort_codenits_1(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        function_input = {}
        expected_result = []

        # act
        actual_result = t._internal_get_sorted_codeunits_by_dict(function_input)

        # assert
        assert expected_result == actual_result

    def test_sort_codenits_2(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        function_input = {
            'codeunit_01': {}
        }
        expected_result = ['codeunit_01']

        # act
        actual_result = t._internal_get_sorted_codeunits_by_dict(function_input)

        # assert
        assert expected_result == actual_result

    def test_sort_codenits_3(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        function_input = {
            'codeunit_01': {},
            'codeunit_02': {'codeunit_01'}
        }
        expected_result = ['codeunit_01', 'codeunit_02']

        # act
        actual_result = t._internal_get_sorted_codeunits_by_dict(function_input)

        # assert
        assert expected_result == actual_result

    def test_sort_codenits_4(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        function_input = {
            'codeunit_01': {},
            'codeunit_02': {'codeunit_03', 'codeunit_01'},
            'codeunit_04': {'codeunit_01'},
            'codeunit_03': {'codeunit_04'}
        }
        expected_result = ['codeunit_01', 'codeunit_04', 'codeunit_03', 'codeunit_02']

        # act
        actual_result = t._internal_get_sorted_codeunits_by_dict(function_input)

        # assert
        assert expected_result == actual_result

    def test_write_version_to_codeunit_file_writes_lf_line_separators(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        namespace = TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)
        # the file is written with crlf, which is the state a build on windows produced before the line-separators were written independently of the operating-system.
        codeunit_file_content = f'<?xml version="1.0" encoding="UTF-8"?>\r\n<codeunit xmlns="{namespace}">\r\n  <version>1.0.0</version>\r\n</codeunit>\r\n'
        with tempfile.TemporaryDirectory() as temporary_folder:
            codeunit_file = os.path.join(temporary_folder, "TestCodeUnit.codeunit.xml")
            GeneralUtilities.write_binary_to_file(codeunit_file, codeunit_file_content.encode("utf-8"))

            # act
            t.write_version_to_codeunit_file(codeunit_file, "1.2.3")

            # assert
            written_content: bytes = GeneralUtilities.read_binary_from_file(codeunit_file)
            assert b"\r" not in written_content
            assert b"<version>1.2.3</version>" in written_content
            assert written_content.endswith(b"\n")

    def test_codeunit_is_enabled_returns_the_value_of_the_enabled_attribute(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        namespace = TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)
        with tempfile.TemporaryDirectory() as temporary_folder:
            codeunit_file = os.path.join(temporary_folder, "TestCodeUnit.codeunit.xml")
            GeneralUtilities.write_text_to_file(codeunit_file, f'<codeunit xmlns="{namespace}" codeunitspecificationversion="{CommonProjectStructureVersion}" enabled="false"><name>TestCodeUnit</name></codeunit>')

            # act
            actual_result = t.codeunit_is_enabled(codeunit_file)

            # assert
            self.assertFalse(actual_result)

    def test_codeunit_is_enabled_names_file_and_version_of_an_unsupported_codeunit_file(self) -> None:
        #the namespace contains the codeunit-specification-version, so nothing is found in a codeunit-file of another version.
        #That used to end in "IndexError: list index out of range", which names neither the file nor the reason.
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        unsupported_namespace = "https://projects.aniondev.de/PublicProjects/Common/ProjectTemplates/-/tree/main/Conventions/RepositoryStructure/CommonProjectStructure"
        with tempfile.TemporaryDirectory() as temporary_folder:
            codeunit_file = os.path.join(temporary_folder, "TestCodeUnit.codeunit.xml")
            GeneralUtilities.write_text_to_file(codeunit_file, f'<codeunit xmlns="{unsupported_namespace}" codeunitspecificationversion="3.0.0" enabled="true"><name>TestCodeUnit</name></codeunit>')

            # act
            with self.assertRaises(ValueError) as raised:
                t.codeunit_is_enabled(codeunit_file)

            # assert
            message = str(raised.exception)
            self.assertIn(codeunit_file, message)
            self.assertIn("'3.0.0'", message)
            self.assertIn(CommonProjectStructureVersion, message)

    def test_get_dependent_code_units_rejects_an_unsupported_codeunit_file(self) -> None:
        #without the check the dependencies of such a codeunit-file would silently be read as "none".
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        unsupported_namespace = "https://projects.aniondev.de/PublicProjects/Common/ProjectTemplates/-/tree/main/Conventions/RepositoryStructure/CommonProjectStructure"
        with tempfile.TemporaryDirectory() as temporary_folder:
            codeunit_file = os.path.join(temporary_folder, "TestCodeUnit.codeunit.xml")
            GeneralUtilities.write_text_to_file(codeunit_file, f'<codeunit xmlns="{unsupported_namespace}" codeunitspecificationversion="3.0.0" enabled="true"><dependentcodeunits><dependentcodeunit>Other</dependentcodeunit></dependentcodeunits></codeunit>')

            # act and assert
            with self.assertRaises(ValueError):
                t.get_dependent_code_units(codeunit_file)

    def test_sort_reference_folder(self) -> None:
        assert TFCPS_Tools_General.sort_reference_folder("/folder/Latest", "/folder/Latest") == 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v1.1.1", "/folder/Latest") > 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/Latest", "/folder/v1.1.1") < 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v3.5.7", "/folder/v4.6.8") < 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v4.6.8", "/folder/v3.5.7") > 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v3.3.5", "/folder/v3.3.4") > 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v3.3.5", "/folder/v3.3.5") == 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v3.3.5", "/folder/v3.3.6") < 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v3.3.5", "/folder/v3.3.17") < 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v3.3.5", "/folder/v3.8.0") < 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v3.3.5", "/folder/v3.3.05") == 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v3.0.0", "/folder/v4.0.0") < 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v4.0.0", "/folder/v3.0.0") > 0
        assert TFCPS_Tools_General.sort_reference_folder("/folder/v4.0.0", "/folder/v4.0.0") == 0

    def test_generate_toc_md_file_content_with_empty_toc(self) -> None:
        # arrange
        function_input = "### YamlMime:TableOfContent\nitems: []\n"
        expected_result = "# Table of contents\n"

        # act
        actual_result = generate_toc_md_file_content_for_toc_yml_content(function_input)

        # assert
        assert expected_result == actual_result

    def test_generate_toc_md_file_content_with_namespaces_and_types(self) -> None:
        # arrange
        function_input = """### YamlMime:TableOfContent
items:
- uid: Example.Core
  name: Example.Core
  type: Namespace
  items:
  - uid: Example.Core.Generic
    name: Generic
    type: Class
  - uid: Example.Core.GenericXMLSerializer`1
    name: GenericXMLSerializer<T>
    type: Class
- uid: Example.Core.Misc
  name: Example.Core.Misc
  type: Namespace
  items:
  - uid: Example.Core.Misc.Utilities
    name: Utilities
    type: Class
"""
        expected_result = """# Table of contents

## Example.Core

- [Generic](./Example.Core.Generic.yml)
- [GenericXMLSerializer&lt;T&gt;](./Example.Core.GenericXMLSerializer-1.yml)

## Example.Core.Misc

- [Utilities](./Example.Core.Misc.Utilities.yml)
"""

        # act
        actual_result = generate_toc_md_file_content_for_toc_yml_content(function_input)

        # assert
        assert expected_result == actual_result

    def test_generate_toc_md_file_content_with_namespace_without_types(self) -> None:
        # arrange
        function_input = """### YamlMime:TableOfContent
items:
- uid: Example.Core
  name: Example.Core
  type: Namespace
"""
        expected_result = """# Table of contents

## Example.Core

(This namespace does not contain any documented type.)
"""

        # act
        actual_result = generate_toc_md_file_content_for_toc_yml_content(function_input)

        # assert
        assert expected_result == actual_result

    def test_get_required_environment_variable_names_returns_empty_list_when_nothing_is_declared(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        #the configuration-folder is isolated from the real one of the machine which runs this test: otherwise a machine-local
        #"AdditionalRequiredEnvironmentVariables.txt" (see get_additional_required_environment_variable_names_for_this_machine) would leak
        #into the result and make this test non-deterministic depending on the machine it runs on.
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as configuration_folder:
            write_product_information_file(repository, [])
            with isolated_scriptcollection_configuration(configuration_folder):

                # act
                actual_result = t.get_required_environment_variable_names(repository)

                # assert
                assert not actual_result

    def test_get_required_environment_variable_names_returns_declared_names(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        #the configuration-folder is isolated from the real one of the machine which runs this test: otherwise a machine-local
        #"AdditionalRequiredEnvironmentVariables.txt" (see get_additional_required_environment_variable_names_for_this_machine) would leak
        #into the result and make this test non-deterministic depending on the machine it runs on.
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as configuration_folder:
            write_product_information_file(repository, ["MyFirstVariable", "MySecondVariable"])
            with isolated_scriptcollection_configuration(configuration_folder):

                # act
                actual_result = t.get_required_environment_variable_names(repository)

                # assert
                assert actual_result == ["MyFirstVariable", "MySecondVariable"]

    def test_get_required_environment_variable_names_throws_exception_when_the_declaration_is_missing(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as repository:
            write_product_information_file(repository, [], declare_required_environment_variables=False)

            # act & assert
            #a missing declaration is a mistake and must not be treated like the statement "this product does not need any environment-variable".
            with self.assertRaises(ValueError):
                t.get_required_environment_variable_names(repository)

    def test_get_required_environment_variable_names_includes_the_machine_local_additional_names(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as configuration_folder:
            write_product_information_file(repository, ["MyFirstVariable"])
            #comments and blank lines must be ignored, and a name which is already declared by the repository must not be duplicated.
            write_additional_required_environment_variables_file(configuration_folder, ["# a comment", "", "MyMachineLocalVariable", "MyFirstVariable"])
            with isolated_scriptcollection_configuration(configuration_folder):

                # act
                actual_result = t.get_required_environment_variable_names(repository)

                # assert
                #the names declared for the machine are required in addition to (not instead of) the ones declared by the repository, because they
                #are needed by machine-local tooling instead of by the repository itself.
                assert actual_result == ["MyFirstVariable", "MyMachineLocalVariable"]

    def test_get_required_environment_variable_names_does_not_require_a_machine_local_additional_names_file(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as configuration_folder:
            write_product_information_file(repository, ["MyFirstVariable"])
            with isolated_scriptcollection_configuration(configuration_folder):

                # act
                #the file which declares the machine-local additional names is optional: a machine which does not have any does not have to create an empty one.
                actual_result = t.get_required_environment_variable_names(repository)

                # assert
                assert actual_result == ["MyFirstVariable"]

    def test_get_required_environment_variables_returns_empty_dict_when_nothing_is_declared(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        #the configuration-folder is isolated from the real one of the machine which runs this test: otherwise a machine-local
        #"AdditionalRequiredEnvironmentVariables.txt" (see get_additional_required_environment_variable_names_for_this_machine) would leak
        #into the result and make this test non-deterministic depending on the machine it runs on.
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as configuration_folder:
            write_product_information_file(repository, [])
            with isolated_scriptcollection_configuration(configuration_folder):

                # act
                actual_result = t.get_required_environment_variables(repository)

                # assert
                assert not actual_result

    def test_ensure_required_environment_variables_are_set_does_nothing_when_nothing_is_declared(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        #the configuration-folder is isolated from the real one of the machine which runs this test: otherwise a machine-local
        #"AdditionalRequiredEnvironmentVariables.txt" (see get_additional_required_environment_variable_names_for_this_machine) would leak
        #into the result and make this test non-deterministic depending on the machine it runs on.
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as configuration_folder:
            write_product_information_file(repository, [])
            with isolated_scriptcollection_configuration(configuration_folder):

                # act
                t.ensure_required_environment_variables_are_set(repository)

                # assert
                assert "MyVariable" not in os.environ

    def test_get_required_environment_variables_resolves_the_configured_kinds(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as configuration_folder:
            write_product_information_file(repository, ["MyLiteralVariable", "MyHostVariable", "MySecretVariable"])
            write_environment_variables_configuration_file(configuration_folder, [
                "MyLiteralVariable;literal;MyLiteralValue",
                "MyHostVariable;hostenvvariable;MY_HOST_ENV_VARIABLE",
                "MySecretVariable;file;Secrets/MySecret.txt",
            ])
            secret_file = os.path.join(configuration_folder, "TFCPS", "Secrets", "MySecret.txt")
            GeneralUtilities.ensure_directory_exists(os.path.dirname(secret_file))
            GeneralUtilities.write_text_to_file(secret_file, "MySecretValue\n")
            with isolated_scriptcollection_configuration(configuration_folder), patch.dict(os.environ, {"MY_HOST_ENV_VARIABLE": "MyHostValue"}):

                # act
                actual_result = t.get_required_environment_variables(repository)

                # assert
                #a relative path of a secret-file is resolved against the configuration-folder, so it also resolves when that folder is mounted into a build-container.
                assert actual_result == {"MyLiteralVariable": "MyLiteralValue", "MyHostVariable": "MyHostValue", "MySecretVariable": "MySecretValue"}

    def test_get_required_environment_variables_prefers_the_configuration_file_over_the_environment(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as configuration_folder:
            write_product_information_file(repository, ["MyVariable"])
            write_environment_variables_configuration_file(configuration_folder, ["MyVariable;literal;ValueFromTheConfigurationFile"])
            with isolated_scriptcollection_configuration(configuration_folder), patch.dict(os.environ, {"MyVariable": "ValueFromTheEnvironment"}):

                # act
                actual_result = t.get_required_environment_variables(repository)

                # assert
                #the configuration-file has precedence so a resolved value does not depend on what happens to be set in the environment of the caller.
                assert actual_result == {"MyVariable": "ValueFromTheConfigurationFile"}

    def test_get_required_environment_variables_takes_the_value_from_the_environment_when_it_is_not_configured(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as configuration_folder:
            write_product_information_file(repository, ["MyVariableFromThePipeline"])
            with isolated_scriptcollection_configuration(configuration_folder), patch.dict(os.environ, {"MyVariableFromThePipeline": "MyValue"}):

                # act
                #this is the case in a build-pipeline which provides the value from its own secret-store and has no configuration-file at all.
                actual_result = t.get_required_environment_variables(repository)

                # assert
                assert actual_result == {"MyVariableFromThePipeline": "MyValue"}

    def test_get_required_environment_variables_throws_exception_when_the_value_is_neither_configured_nor_set(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as configuration_folder:
            write_product_information_file(repository, ["MyUnknownVariable"])
            with isolated_scriptcollection_configuration(configuration_folder):
                os.environ.pop("MyUnknownVariable", None)

                # act & assert
                with self.assertRaises(ValueError):
                    t.get_required_environment_variables(repository)

    def test_ensure_required_environment_variables_are_set_sets_the_resolved_values(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as configuration_folder:
            write_product_information_file(repository, ["MyVariableWhichHasToBeSet"])
            write_environment_variables_configuration_file(configuration_folder, ["MyVariableWhichHasToBeSet;literal;MyValue"])
            with isolated_scriptcollection_configuration(configuration_folder), patch.dict(os.environ, {}):

                # act
                t.ensure_required_environment_variables_are_set(repository)

                # assert
                #the value is set in the environment of the current process so every sub-process of the build inherits it.
                assert os.environ["MyVariableWhichHasToBeSet"] == "MyValue"

    def test_update_lock_files_of_dotnet_codeunit_restores_with_the_environment_variables_of_the_configuration_file(self) -> None:
        with tempfile.TemporaryDirectory() as codeunit_parent_folder:
            # arrange
            codeunit_folder = os.path.join(codeunit_parent_folder, "MyCodeUnit")
            GeneralUtilities.ensure_directory_exists(os.path.join(codeunit_folder, "MyCodeUnit"))
            GeneralUtilities.ensure_directory_exists(os.path.join(codeunit_folder, "MyCodeUnitTests"))
            GeneralUtilities.ensure_file_exists(os.path.join(codeunit_folder, "MyCodeUnit.sln"))
            sc = ScriptCollectionCore()
            configured_environment_variables = {"Dependency_CSharp_MyFeed_URL": "https://example.com/nuget/index.json"}
            setattr(sc, "get_environment_variables_from_configuration_file", lambda required_by: configured_environment_variables)
            executed_calls: list[tuple[str, list[str], dict]] = []

            def run_program_argsasarray(program: str, arguments_as_array: list[str], working_directory: str, **kwargs) -> tuple[int, str, str, int]:
                executed_calls.append((program, arguments_as_array, kwargs.get("env_vars")))
                return (0, GeneralUtilities.empty_string, GeneralUtilities.empty_string, 0)
            setattr(sc, "run_program_argsasarray", run_program_argsasarray)
            t = TFCPS_Tools_General(sc)

            # act
            t.update_lock_files_of_dotnet_codeunit(codeunit_folder)

            # assert
            #a NuGet.config can read the url and the credentials of a private package-source from these variables, so the restore must
            #get them independent of whether they are set in the shell the update was started from.
            assert len(executed_calls) == 1
            assert executed_calls[0][0] == "dotnet"
            assert executed_calls[0][1][0] == "restore"
            assert executed_calls[0][2] == configured_environment_variables

    def test_get_declared_package_sources_returns_empty_list_when_nothing_is_declared(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        #cleared so that package-sources which are declared in the real environment (for example inside a build-container which
        #declares real package-sources for its own dependency-resolution) do not leak into this test and make it non-deterministic.
        with patch.dict(os.environ, {"Dependency_CSharp_Incomplete_Username": "MyUser"}, clear=True):

            # act
            actual_result = t.get_declared_package_sources("CSharp")

            # assert
            #a source is declared by its url; a lonely username does not declare anything.
            assert not actual_result

    def test_get_declared_package_sources_returns_declared_sources(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        declarations = {
            "Dependency_CSharp_MyPrivateFeed_URL": "https://example.com/nuget/index.json",
            "Dependency_CSharp_MyPrivateFeed_Username": "MyUser",
            "Dependency_CSharp_MyPrivateFeed_Password": "MyPassword",
            "Dependency_CSharp_MyPublicFeed_URL": "https://example.com/public/index.json",
            "Dependency_Python_MyPythonFeed_URL": "https://example.com/pypi",
        }
        #cleared so that package-sources which are declared in the real environment (for example inside a build-container which
        #declares real package-sources for its own dependency-resolution) do not leak into this test and make it non-deterministic.
        with patch.dict(os.environ, declarations, clear=True):

            # act
            actual_result = t.get_declared_package_sources("CSharp")

            # assert
            #the names are normalized to lowercase because the case of the name of an environment-variable can not be preserved on all operating-systems.
            assert [package_source.name for package_source in actual_result] == ["myprivatefeed", "mypublicfeed"]
            assert actual_result[0].url == "https://example.com/nuget/index.json"
            assert actual_result[0].username == "MyUser"
            assert actual_result[0].password == "MyPassword"
            assert actual_result[0].has_credentials()
            #the source of another technology must not be returned and a source without credentials must be usable.
            assert not actual_result[1].has_credentials()

    def test_run_custom_script_if_available_does_nothing_when_script_does_not_exist(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as folder:

            # act
            t.run_custom_script_if_available(os.path.join(folder, "NotExisting.py"), ["--repository", folder])

            # assert
            assert not os.listdir(folder)

    def test_run_custom_script_if_available_runs_script_in_its_own_folder_with_the_given_arguments(self) -> None:
        # arrange
        t = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as folder:
            script_file = os.path.join(folder, "CustomScript.py")
            #the script writes its arguments and its working-directory into a file, so the test can verify both without mocking the program-runner.
            GeneralUtilities.write_text_to_file(script_file, "import os,sys\nopen('Result.txt','w',encoding='utf-8').write(os.getcwd()+'\\n'+' '.join(sys.argv[1:]))\n")

            # act
            t.run_custom_script_if_available(script_file, ["--repository", "MyRepository"])

            # assert
            result_lines = GeneralUtilities.read_lines_from_file(os.path.join(folder, "Result.txt"))
            assert os.path.realpath(result_lines[0]) == os.path.realpath(folder)
            assert result_lines[1] == "--repository MyRepository"

    def test_update_openspec_does_nothing_when_the_repository_does_not_use_openspec(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            build_codeunits = create_build_codeunits_for_folder(repository)
            with patch.object(build_codeunits.sc, "run_with_epew") as run_program:

                # act
                update_openspec(build_codeunits)

                # assert
                #a repository without "openspec/config.yaml" does not use openspec, so nothing may be run for it.
                run_program.assert_not_called()

    def test_update_openspec_updates_the_openspec_files_in_the_repository(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            write_openspec_configuration_file(repository)
            write_openspec_skill(repository)
            build_codeunits = create_build_codeunits_for_folder(repository)
            with patch.object(build_codeunits.sc, "run_with_epew") as run_program, patch.object(build_codeunits.sc, "get_git_submodules", return_value=[]):

                # act
                update_openspec(build_codeunits)

                # assert
                #"--force" is required because openspec skips the update when it considers the generated files up-to-date, and the update
                #must run in the repository because that is the folder whose openspec-files are meant. The openspec-cli is started using epew
                #because on windows it is a ".cmd"-file, which the direct process-start can not resolve.
                run_program.assert_called_once_with("openspec", "update --force", repository)

    def test_update_openspec_initializes_openspec_before_the_update_when_it_is_not_initialized_yet(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            write_openspec_configuration_file(repository)
            build_codeunits = create_build_codeunits_for_folder(repository)
            with patch.object(build_codeunits.sc, "run_with_epew") as run_program:

                # act
                update_openspec(build_codeunits)

                # assert
                #"openspec update" only updates the tools which are already set up in the repository, so without the initialization
                #a repository which only contains "openspec/config.yaml" would never get any openspec-skill.
                assert [call.args for call in run_program.call_args_list] == [
                    ("openspec", "init --tools claude,cline,github-copilot,vibe,opencode,codex,gemini,cursor --force", repository),
                    ("openspec", "update --force", repository),
                ]

    def test_update_openspec_does_not_initialize_openspec_when_a_legacy_openspec_skill_exists(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            write_openspec_configuration_file(repository)
            legacy_skill_folder = os.path.join(repository, ".claude", "skills", "openspec-explore")
            GeneralUtilities.ensure_directory_exists(legacy_skill_folder)
            GeneralUtilities.write_text_to_file(os.path.join(legacy_skill_folder, "SKILL.md"), "content of an openspec-skill")
            build_codeunits = create_build_codeunits_for_folder(repository)
            with patch.object(build_codeunits.sc, "run_with_epew") as run_program:

                # act
                update_openspec(build_codeunits)

                # assert
                #a skill in the skill-folder of a tool (written by an older openspec-version) already sets openspec up, "openspec update" migrates it.
                run_program.assert_called_once_with("openspec", "update --force", repository)

    def test_build_codeunits_in_container_passes_the_target_environment_type_into_the_container(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
            build_codeunits = TFCPS_CodeUnit_BuildCodeUnits(repository, LogLevel.Information, "Productive", None, True, False, False)
            with patch.object(build_codeunits, "_TFCPS_CodeUnit_BuildCodeUnits__run_scriptcollection_executable_in_container", return_value=(True, "")) as run_in_container:

                # act
                build_codeunits.build_codeunits_in_container(repository)

                # assert
                #without "-e" the build inside the container would silently use the default "QualityCheck".
                executable_arguments: list[str] = run_in_container.call_args.args[3]
                self.assertEqual("Productive", executable_arguments[executable_arguments.index("-e")+1])

    def test_update_dependencies_in_container_passes_the_target_environment_type_into_the_container(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
            build_codeunits = TFCPS_CodeUnit_BuildCodeUnits(repository, LogLevel.Information, "Productive", None, True, False, False)
            with patch.object(build_codeunits, "_TFCPS_CodeUnit_BuildCodeUnits__run_scriptcollection_executable_in_container", return_value=(True, "")) as run_in_container:

                # act
                build_codeunits.update_dependencies_in_container(repository)

                # assert
                #without "--targetenvironment" the update inside the container would silently use the default "QualityCheck".
                executable_arguments: list[str] = run_in_container.call_args.args[3]
                self.assertEqual("Productive", executable_arguments[executable_arguments.index("--targetenvironment")+1])

    def test_build_codeunits_in_container_passes_the_verbosity_into_the_container(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
            build_codeunits = TFCPS_CodeUnit_BuildCodeUnits(repository, LogLevel.Warning, "Productive", None, True, False, False)
            with patch.object(build_codeunits, "_TFCPS_CodeUnit_BuildCodeUnits__run_scriptcollection_executable_in_container", return_value=(True, "")) as run_in_container:

                # act
                build_codeunits.build_codeunits_in_container(repository)

                # assert
                #a fixed verbosity would for example always print the debug-output of the build inside the container.
                executable_arguments: list[str] = run_in_container.call_args.args[3]
                self.assertEqual(str(int(LogLevel.Warning)), executable_arguments[executable_arguments.index("-v")+1])

    def test_update_dependencies_in_container_passes_the_verbosity_into_the_container(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
            build_codeunits = TFCPS_CodeUnit_BuildCodeUnits(repository, LogLevel.Warning, "Productive", None, True, False, False)
            with patch.object(build_codeunits, "_TFCPS_CodeUnit_BuildCodeUnits__run_scriptcollection_executable_in_container", return_value=(True, "")) as run_in_container:

                # act
                build_codeunits.update_dependencies_in_container(repository)

                # assert
                executable_arguments: list[str] = run_in_container.call_args.args[3]
                self.assertEqual(str(int(LogLevel.Warning)), executable_arguments[executable_arguments.index("-v")+1])

    def test_update_dependencies_in_container_passes_the_ready_to_merge_and_fastlane_flags_into_the_container(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
            build_codeunits = TFCPS_CodeUnit_BuildCodeUnits(repository, LogLevel.Information, "Productive", None, True, False, False, True, True)
            with patch.object(build_codeunits, "_TFCPS_CodeUnit_BuildCodeUnits__run_scriptcollection_executable_in_container", return_value=(True, "")) as run_in_container:

                # act
                build_codeunits.update_dependencies_in_container(repository)

                # assert
                #the flags are evaluated by the build inside the container, so without forwarding them they would be silently ignored.
                executable_arguments: list[str] = run_in_container.call_args.args[3]
                self.assertIn("-m", executable_arguments)
                self.assertIn("-f", executable_arguments)

    def test_update_dependencies_in_container_does_not_pass_the_ready_to_merge_and_fastlane_flags_when_they_are_not_set(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
            build_codeunits = TFCPS_CodeUnit_BuildCodeUnits(repository, LogLevel.Information, "Productive", None, True, False, False)
            with patch.object(build_codeunits, "_TFCPS_CodeUnit_BuildCodeUnits__run_scriptcollection_executable_in_container", return_value=(True, "")) as run_in_container:

                # act
                build_codeunits.update_dependencies_in_container(repository)

                # assert
                executable_arguments: list[str] = run_in_container.call_args.args[3]
                self.assertNotIn("-m", executable_arguments)
                self.assertNotIn("-f", executable_arguments)

    def test_base_mount_arguments_bind_mount_the_folder_when_running_on_a_host(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
            build_codeunits = TFCPS_CodeUnit_BuildCodeUnits(repository, LogLevel.Information, "Productive", None, True, False, False)
            with patch.object(build_codeunits, "_TFCPS_CodeUnit_BuildCodeUnits__is_running_in_container", return_value=False):

                # act
                folders: tuple[str, str] = build_codeunits._TFCPS_CodeUnit_BuildCodeUnits__get_folders_inside_container(repository)
                arguments: list[str] = build_codeunits._TFCPS_CodeUnit_BuildCodeUnits__get_base_mount_arguments(repository, folders[0], folders[1])

                # assert
                self.assertEqual(f"/Workspace/Project/{os.path.basename(repository)}", folders[0])
                self.assertEqual(["-v", f"{repository}:{folders[0]}"], arguments)

    def test_base_mount_arguments_share_the_volumes_when_running_in_a_container(self) -> None:
        # arrange
        #a bind-mount would be resolved by the docker-daemon of the host, where the path of this container does not exist.
        with tempfile.TemporaryDirectory() as repository:
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
            build_codeunits = TFCPS_CodeUnit_BuildCodeUnits(repository, LogLevel.Information, "Productive", None, True, False, False)
            with patch.object(build_codeunits, "_TFCPS_CodeUnit_BuildCodeUnits__is_running_in_container", return_value=True), patch.object(build_codeunits.sc, "get_own_container_id", return_value="abc123"):

                # act
                folders: tuple[str, str] = build_codeunits._TFCPS_CodeUnit_BuildCodeUnits__get_folders_inside_container(repository)
                arguments: list[str] = build_codeunits._TFCPS_CodeUnit_BuildCodeUnits__get_base_mount_arguments(repository, folders[0], folders[1])

                # assert
                self.assertEqual(os.path.normpath(repository).replace(os.sep, "/"), folders[1])
                self.assertEqual(["--volumes-from", "abc123"], arguments)

    def test_copy_mounts_into_container_copies_files_and_folders_to_their_target_paths(self) -> None:
        # arrange
        #the daemon of the host can not resolve the paths of a container, so the sources are copied instead of bind-mounted.
        with tempfile.TemporaryDirectory() as repository, tempfile.TemporaryDirectory() as sources:
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
            build_codeunits = TFCPS_CodeUnit_BuildCodeUnits(repository, LogLevel.Information, "Productive", None, True, False, False)
            source_file = os.path.join(sources, "a.csv")
            GeneralUtilities.write_text_to_file(source_file, "content")
            source_folder = os.path.join(sources, "folder")
            GeneralUtilities.ensure_directory_exists(source_folder)
            GeneralUtilities.write_text_to_file(os.path.join(source_folder, "b.txt"), "b")
            copied: dict[str, str] = {}

            def fake_run(program: str, arguments: list[str], *args, **kwargs) -> tuple[int, str, str, int]:
                staging = arguments[1][:-2]
                for root, _, files in os.walk(staging):
                    for file in files:
                        full = os.path.join(root, file)
                        copied[os.path.relpath(full, staging)] = GeneralUtilities.read_text_from_file(full)
                return (0, "", "", 0)
            with patch.object(build_codeunits.sc, "run_program_argsasarray", side_effect=fake_run) as run_program:

                # act
                build_codeunits._TFCPS_CodeUnit_BuildCodeUnits__copy_mounts_into_container("cid", ["-v", f"{source_file}:/x/a.csv:ro", "-v", f"{source_folder}:/y/folder"])

                # assert
                self.assertEqual({os.path.join("x", "a.csv"): "content", os.path.join("y", "folder", "b.txt"): "b"}, copied)
                self.assertEqual("cid:/", run_program.call_args.args[1][2])

    def test_common_project_structure_version_is_supported(self) -> None:
        # assert
        #the version which ScriptCollection uses itself must always be one of the versions it supports.
        self.assertIn(CommonProjectStructureVersion, SupportedCommonProjectStructureVersions)

    def test_add_github_api_key_strips_trailing_newline_from_the_environment_variable(self) -> None:
        #the token-file and the environment-variable are both read into a Bearer-header without further processing, so a
        #trailing newline (the default on files written by most editors and on tokens piped from "gh auth token") would
        #silently corrupt the header and make GitHub treat the request as anonymous (60/h rate-limit).
        # arrange
        tools = TFCPS_Tools_General(ScriptCollectionCore())
        with patch.dict(os.environ, {"GITHUB_TOKEN": "ghp_token\n"}):

            # act
            actual_result = add_github_api_key(tools, {})

            # assert
            self.assertEqual("Bearer ghp_token", actual_result["Authorization"])

    def test_add_github_api_key_strips_trailing_newline_from_the_token_file(self) -> None:
        # arrange
        tools = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as home_folder:
            github_folder = os.path.join(home_folder, ".github")
            GeneralUtilities.ensure_directory_exists(github_folder)
            GeneralUtilities.write_text_to_file(os.path.join(github_folder, "token.txt"), "ghp_token_from_file\n")
            with patch.dict(os.environ, {}, clear=True), patch.object(Path, "home", return_value=Path(home_folder)):

                # act
                actual_result = add_github_api_key(tools, {})

                # assert
                self.assertEqual("Bearer ghp_token_from_file", actual_result["Authorization"])

    def test_add_github_api_key_falls_back_to_the_token_file_when_the_environment_variable_is_empty(self) -> None:
        #an empty GITHUB_TOKEN is effectively "not set"; the token-file must be consulted instead of sending an empty
        #Bearer-header, which GitHub would reject.
        # arrange
        tools = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as home_folder:
            github_folder = os.path.join(home_folder, ".github")
            GeneralUtilities.ensure_directory_exists(github_folder)
            GeneralUtilities.write_text_to_file(os.path.join(github_folder, "token.txt"), "ghp_token_from_file")
            with patch.dict(os.environ, {"GITHUB_TOKEN": ""}), patch.object(Path, "home", return_value=Path(home_folder)):

                # act
                actual_result = add_github_api_key(tools, {})

                # assert
                self.assertEqual("Bearer ghp_token_from_file", actual_result["Authorization"])

    def test_add_github_api_key_leaves_the_header_untouched_when_no_token_is_available(self) -> None:
        #no Authorization-header may be set when there is nothing to put in it: an empty "Bearer " would make GitHub
        #reject the request as malformed-auth instead of treating it anonymously.
        # arrange
        tools = TFCPS_Tools_General(ScriptCollectionCore())
        with tempfile.TemporaryDirectory() as home_folder:
            with patch.dict(os.environ, {}, clear=True), patch.object(Path, "home", return_value=Path(home_folder)):

                # act
                actual_result = add_github_api_key(tools, {})

                # assert
                self.assertNotIn("Authorization", actual_result)

    def test_get_expected_schemalocation_of_another_version_references_another_xsd(self) -> None:
        # act
        actual_result = TFCPS_CodeUnitSpecific_Base.get_expected_schemalocation("4.1.2")

        # assert
        self.assertIn("/-/raw/v4.1.2/", actual_result)
        self.assertNotIn("/-/raw/v3.0.0/", actual_result)

    def test_generate_toc_md_file_content_with_toc_without_items_property(self) -> None:
        # arrange
        function_input = """- uid: Example.Core
  name: Example.Core
  items:
  - uid: Example.Core.Utilities
    name: Utilities
"""
        expected_result = """# Table of contents

## Example.Core

- [Utilities](./Example.Core.Utilities.yml)
"""

        # act
        actual_result = generate_toc_md_file_content_for_toc_yml_content(function_input)

        # assert
        assert expected_result == actual_result

    def test_get_version_of_package_of_an_app_with_android_project_contains_the_version_code(self) -> None:
        # act
        result = TFCPS_CodeUnitSpecific_Flutter_Functions.get_version_of_package("1.3.0", True)

        # assert
        # The build-number is the versionCode a native android-app gets for the same version.
        assert "1.3.0+1003000" == result

    def test_get_version_of_package_without_android_project_contains_only_the_version(self) -> None:
        # act
        result = TFCPS_CodeUnitSpecific_Flutter_Functions.get_version_of_package("1.3.0", False)

        # assert
        assert "1.3.0" == result

    def test_get_version_of_package_increases_the_version_code_with_the_version(self) -> None:
        # act
        older = int(TFCPS_CodeUnitSpecific_Flutter_Functions.get_version_of_package("1.9.999", True).split("+")[1])
        newer = int(TFCPS_CodeUnitSpecific_Flutter_Functions.get_version_of_package("2.0.0", True).split("+")[1])

        # assert
        assert older < newer

    def test_set_version_in_pubspec_content_replaces_an_existing_build_number(self) -> None:
        # arrange
        content = "name: app\nversion: 1.2.0+7\nenvironment:\n  sdk: ^3.13.1\n"

        # act
        result = TFCPS_CodeUnitSpecific_Flutter_Functions.set_version_in_pubspec_content(content, "1.3.0", True)

        # assert
        assert "name: app\nversion: 1.3.0+1003000\nenvironment:\n  sdk: ^3.13.1\n" == result

    def test_set_version_in_pubspec_content_keeps_crlf_line_breaks(self) -> None:
        # arrange
        content = "name: app\r\nversion: 1.2.0\r\nenvironment:\r\n  sdk: ^3.13.1\r\n"

        # act
        result = TFCPS_CodeUnitSpecific_Flutter_Functions.set_version_in_pubspec_content(content, "1.3.0", True)

        # assert
        assert "name: app\r\nversion: 1.3.0+1003000\r\nenvironment:\r\n  sdk: ^3.13.1\r\n" == result

    def test_set_version_in_pubspec_content_changes_only_the_first_version_line(self) -> None:
        # arrange
        content = "version: 1.2.0\ndependencies:\n  some_package:\n    version: 4.5.6\n"

        # act
        result = TFCPS_CodeUnitSpecific_Flutter_Functions.set_version_in_pubspec_content(content, "1.3.0", False)

        # assert
        assert "version: 1.3.0\ndependencies:\n  some_package:\n    version: 4.5.6\n" == result

    def test_get_flutter_version_from_pubspec_content_returns_the_exact_version(self) -> None:
        # arrange
        content = "name: my_app\nenvironment:\n  sdk: \">=3.5.0 <4.0.0\"\n  flutter: \"3.47.4\"\n"

        # act
        result = TFCPS_CodeUnitSpecific_Flutter_Functions.get_flutter_version_from_pubspec_content(content, "pubspec.yaml")

        # assert
        assert "3.47.4" == result

    def test_get_flutter_version_from_pubspec_content_accepts_an_unquoted_version(self) -> None:
        assert "3.47.4" == TFCPS_CodeUnitSpecific_Flutter_Functions.get_flutter_version_from_pubspec_content("environment:\n  flutter: 3.47.4\n", "pubspec.yaml")

    def test_get_flutter_version_from_pubspec_content_fails_without_flutter_version(self) -> None:
        with self.assertRaises(ValueError):
            TFCPS_CodeUnitSpecific_Flutter_Functions.get_flutter_version_from_pubspec_content("name: my_app\nenvironment:\n  sdk: \">=3.5.0 <4.0.0\"\n", "pubspec.yaml")

    def test_get_flutter_version_from_pubspec_content_fails_for_a_range(self) -> None:
        with self.assertRaises(ValueError):
            TFCPS_CodeUnitSpecific_Flutter_Functions.get_flutter_version_from_pubspec_content("environment:\n  flutter: \">=3.0.0\"\n", "pubspec.yaml")

    def test_get_flutter_version_from_pubspec_content_fails_for_an_incomplete_version(self) -> None:
        # "3.47" without quotes is read as a number by yaml, so it is checked as text afterwards
        with self.assertRaises(ValueError):
            TFCPS_CodeUnitSpecific_Flutter_Functions.get_flutter_version_from_pubspec_content("environment:\n  flutter: 3.47\n", "pubspec.yaml")

    def test_get_command_which_checks_flutter_version(self) -> None:
        # act
        result = TFCPS_CodeUnitSpecific_Flutter_Functions.get_command_which_checks_flutter_version("3.47.4")

        # assert
        assert result.startswith("(set -e; flutter_version=\"$(flutter --version --machine | python3 -c ")
        assert "if [ \"$flutter_version\" != 3.47.4 ]; then" in result
        assert result.endswith("exit 1; fi)")

    def test_get_command_which_checks_flutter_version_rejects_a_range(self) -> None:
        with self.assertRaises(ValueError):
            TFCPS_CodeUnitSpecific_Flutter_Functions.get_command_which_checks_flutter_version(">=3.0.0")

    def test_rewrite_flutter_coverage_package_names_renames_the_root_package(self) -> None:
        # arrange
        cobertura_xml_content = '<packages><package line-rate="1.0" name="lib" complexity="0"><classes/></package></packages>'

        # act
        actual_result = rewrite_flutter_coverage_package_names(cobertura_xml_content, "AthenaTournamentManager")

        # assert
        self.assertIn(' name="AthenaTournamentManager"', actual_result)
        self.assertNotIn(' name="lib"', actual_result)

    def test_rewrite_flutter_coverage_package_names_renames_a_subfolder_package(self) -> None:
        # arrange
        cobertura_xml_content = '<packages><package line-rate="1.0" name="lib.chess" complexity="0"><classes/></package></packages>'

        # act
        actual_result = rewrite_flutter_coverage_package_names(cobertura_xml_content, "AthenaTournamentManager")

        # assert
        self.assertIn(' name="AthenaTournamentManager.chess"', actual_result)
        self.assertNotIn(' name="lib.chess"', actual_result)

    def test_rewrite_flutter_coverage_package_names_renames_every_package_of_a_multi_subfolder_codeunit(self) -> None:
        # This is the regression-scenario: as soon as a Flutter-codeunit's lib-folder has more than one subfolder,
        # lcov_cobertura produces one "lib"-package (for the files directly in "lib") plus one "lib.<subfolder>"-
        # package per subfolder. TFCPS_Tools_General.merge_packages only keeps a package whose name equals or is
        # dotted below the codeunit-name, so every one of them has to be renamed, not just the root one.
        # arrange
        cobertura_xml_content = (
            '<packages>'
            '<package line-rate="1.0" name="lib" complexity="0"><classes/></package>'
            '<package line-rate="1.0" name="lib.chess" complexity="0"><classes/></package>'
            '<package line-rate="1.0" name="lib.darts" complexity="0"><classes/></package>'
            '</packages>'
        )

        # act
        actual_result = rewrite_flutter_coverage_package_names(cobertura_xml_content, "AthenaTournamentManager")

        # assert
        self.assertIn(' name="AthenaTournamentManager"', actual_result)
        self.assertIn(' name="AthenaTournamentManager.chess"', actual_result)
        self.assertIn(' name="AthenaTournamentManager.darts"', actual_result)
        self.assertNotIn('lib', actual_result.replace("AthenaTournamentManager", ""))

    def test_rewrite_flutter_coverage_package_names_does_not_touch_other_attributes(self) -> None:
        # arrange
        cobertura_xml_content = '<packages><package line-rate="1.0" branch-rate="0.0" name="lib" complexity="0"><classes/></package></packages>'

        # act
        actual_result = rewrite_flutter_coverage_package_names(cobertura_xml_content, "AthenaTournamentManager")

        # assert
        self.assertEqual(
            '<packages><package line-rate="1.0" branch-rate="0.0" name="AthenaTournamentManager" complexity="0"><classes/></package></packages>',
            actual_result,
        )

    def test_rewrite_vendored_pubspec_path_dependencies_does_nothing_when_dependentcodeunits_folder_is_missing(self) -> None:
        # A codeunit with no dependent-codeunits at all (or one which was not yet prepared) has no
        # "Other/Resources/DependentCodeUnits"-folder; the function must not fail on that, just do nothing.
        # arrange
        with tempfile.TemporaryDirectory() as codeunit_folder:
            # act
            rewrite_vendored_pubspec_path_dependencies(codeunit_folder)
            # assert: no exception

    def test_rewrite_vendored_pubspec_path_dependencies_redirects_a_dangling_path_to_the_flat_sibling(self) -> None:
        # This is the regression-scenario: AthenaGameChess's own pubspec.yaml depends on athena_base via a path
        # which is only valid inside AthenaGameChess's own repository-layout; once vendored as a flat sibling of
        # AthenaBase inside another codeunit's DependentCodeUnits-folder, that path has to be redirected there.
        # arrange
        with tempfile.TemporaryDirectory() as codeunit_folder:
            dependent_codeunits_folder = os.path.join(codeunit_folder, "Other", "Resources", "DependentCodeUnits")
            write_vendored_pubspec(dependent_codeunits_folder, "AthenaBase", "SourceCode", "athena_base", "name: athena_base\nversion: 0.1.1\n")
            chess_pubspec_file = write_vendored_pubspec(
                dependent_codeunits_folder, "AthenaGameChess", "SourceCode", "athena_game_chess",
                "name: athena_game_chess\nversion: 0.1.1\n\ndependencies:\n  athena_base:\n    path: ../Other/Resources/DependentCodeUnits/AthenaBase/SourceCode/athena_base\n",
            )

            # act
            rewrite_vendored_pubspec_path_dependencies(codeunit_folder)

            # assert
            actual_content = GeneralUtilities.read_text_from_file(chess_pubspec_file)
            self.assertIn("path: ../../../AthenaBase/SourceCode/athena_base", actual_content)
            self.assertNotIn("DependentCodeUnits/AthenaBase", actual_content)

    def test_rewrite_vendored_pubspec_path_dependencies_also_rewrites_the_buildresult_sourcecode_copy(self) -> None:
        # build() (see TFCPS_CodeUnitSpecific_Flutter) publishes "BuildResult_SourceCode" as a copy of "SourceCode"
        # only to satisfy a generic artifact-naming check - its own pubspec.yaml has the same dangling path and
        # must be rewritten too, even though "pub get" never actually resolves this particular copy.
        # arrange
        with tempfile.TemporaryDirectory() as codeunit_folder:
            dependent_codeunits_folder = os.path.join(codeunit_folder, "Other", "Resources", "DependentCodeUnits")
            write_vendored_pubspec(dependent_codeunits_folder, "AthenaBase", "SourceCode", "athena_base", "name: athena_base\nversion: 0.1.1\n")
            chess_pubspec_content = (
                "name: athena_game_chess\nversion: 0.1.1\n\ndependencies:\n  athena_base:\n"
                "    path: ../Other/Resources/DependentCodeUnits/AthenaBase/SourceCode/athena_base\n"
            )
            write_vendored_pubspec(dependent_codeunits_folder, "AthenaGameChess", "SourceCode", "athena_game_chess", chess_pubspec_content)
            build_result_pubspec_file = write_vendored_pubspec(dependent_codeunits_folder, "AthenaGameChess", "BuildResult_SourceCode", "athena_game_chess", chess_pubspec_content)

            # act
            rewrite_vendored_pubspec_path_dependencies(codeunit_folder)

            # assert
            actual_content = GeneralUtilities.read_text_from_file(build_result_pubspec_file)
            self.assertIn("path: ../../../AthenaBase/SourceCode/athena_base", actual_content)

    def test_rewrite_vendored_pubspec_path_dependencies_leaves_an_already_correct_path_unchanged(self) -> None:
        # Idempotency: running the rewrite again on an already-correct pubspec.yaml must not change it further.
        # arrange
        with tempfile.TemporaryDirectory() as codeunit_folder:
            dependent_codeunits_folder = os.path.join(codeunit_folder, "Other", "Resources", "DependentCodeUnits")
            write_vendored_pubspec(dependent_codeunits_folder, "AthenaBase", "SourceCode", "athena_base", "name: athena_base\nversion: 0.1.1\n")
            already_correct_content = "name: athena_game_chess\nversion: 0.1.1\n\ndependencies:\n  athena_base:\n    path: ../../../AthenaBase/SourceCode/athena_base\n"
            chess_pubspec_file = write_vendored_pubspec(dependent_codeunits_folder, "AthenaGameChess", "SourceCode", "athena_game_chess", already_correct_content)

            # act
            rewrite_vendored_pubspec_path_dependencies(codeunit_folder)

            # assert
            self.assertEqual(already_correct_content, GeneralUtilities.read_text_from_file(chess_pubspec_file))

    def test_rewrite_vendored_pubspec_path_dependencies_leaves_a_dependency_with_no_known_vendored_sibling_untouched(self) -> None:
        # A "path"-dependency whose name does not match any vendored sibling (for example a typo, or a dependency
        # which is not itself a codeunit of this repository) must be left exactly as-is rather than guessed at.
        # arrange
        with tempfile.TemporaryDirectory() as codeunit_folder:
            dependent_codeunits_folder = os.path.join(codeunit_folder, "Other", "Resources", "DependentCodeUnits")
            original_content = "name: athena_game_chess\nversion: 0.1.1\n\ndependencies:\n  some_other_package:\n    path: ../not/a/vendored/sibling\n"
            chess_pubspec_file = write_vendored_pubspec(dependent_codeunits_folder, "AthenaGameChess", "SourceCode", "athena_game_chess", original_content)

            # act
            rewrite_vendored_pubspec_path_dependencies(codeunit_folder)

            # assert
            self.assertEqual(original_content, GeneralUtilities.read_text_from_file(chess_pubspec_file))

    def test_get_bom_content_contains_every_package_of_the_lockfile(self) -> None:
        # The bill-of-materials has to state every package the codeunit really uses, so a transitive package
        # belongs into it exactly like a direct one.
        # arrange
        lockfile_content = (
            "packages:\n"
            "  shared_preferences:\n"
            "    dependency: \"direct main\"\n"
            "    description:\n"
            "      name: shared_preferences\n"
            "      sha256: \"aabbcc\"\n"
            "      url: \"https://pub.dev\"\n"
            "    source: hosted\n"
            "    version: \"2.5.5\"\n"
            "  meta:\n"
            "    dependency: transitive\n"
            "    description:\n"
            "      name: meta\n"
            "      sha256: \"ddeeff\"\n"
            "      url: \"https://pub.dev\"\n"
            "    source: hosted\n"
            "    version: \"1.18.3\"\n"
            "sdks:\n"
            "  dart: \">=3.9.0 <4.0.0\"\n"
        )

        # act
        actual_result = get_bom_content(lockfile_content, "MatDarkmodeToggleButton", "0.1.1")

        # assert
        self.assertIn("<name>shared_preferences</name>", actual_result)
        self.assertIn("<name>meta</name>", actual_result)

    def test_get_bom_content_describes_a_package_of_the_registry_with_its_package_url_and_its_hash(self) -> None:
        # arrange
        lockfile_content = (
            "packages:\n"
            "  shared_preferences:\n"
            "    dependency: \"direct main\"\n"
            "    description:\n"
            "      name: shared_preferences\n"
            "      sha256: \"aabbcc\"\n"
            "      url: \"https://pub.dev\"\n"
            "    source: hosted\n"
            "    version: \"2.5.5\"\n"
        )

        # act
        actual_result = get_bom_content(lockfile_content, "MatDarkmodeToggleButton", "0.1.1")

        # assert
        self.assertIn("<purl>pkg:pub/shared_preferences@2.5.5</purl>", actual_result)
        self.assertIn("<hash alg=\"SHA-256\">aabbcc</hash>", actual_result)
        self.assertIn("<url>https://pub.dev/packages/shared_preferences/versions/2.5.5</url>", actual_result)

    def test_get_bom_content_does_not_give_a_package_which_is_not_published_a_package_url(self) -> None:
        # A package which comes from the sdk or from a local path does not exist under a package-url, so stating
        # one for it would claim an identity which can not be resolved by whoever reads the bill-of-materials.
        # arrange
        lockfile_content = (
            "packages:\n"
            "  flutter:\n"
            "    dependency: \"direct main\"\n"
            "    description: flutter\n"
            "    source: sdk\n"
            "    version: \"0.0.0\"\n"
        )

        # act
        actual_result = get_bom_content(lockfile_content, "MatDarkmodeToggleButton", "0.1.1")

        # assert
        self.assertIn("<name>flutter</name>", actual_result)
        self.assertNotIn("<purl>", actual_result)
        self.assertNotIn("<hashes>", actual_result)

    def test_get_bom_content_orders_the_packages_by_their_name(self) -> None:
        # Two builds of the same state have to result in the same document, so the order must not depend on the
        # order the lockfile happens to have.
        # arrange
        lockfile_content = (
            "packages:\n"
            "  zeta:\n"
            "    dependency: transitive\n"
            "    description:\n"
            "      name: zeta\n"
            "      url: \"https://pub.dev\"\n"
            "    source: hosted\n"
            "    version: \"1.0.0\"\n"
            "  alpha:\n"
            "    dependency: transitive\n"
            "    description:\n"
            "      name: alpha\n"
            "      url: \"https://pub.dev\"\n"
            "    source: hosted\n"
            "    version: \"1.0.0\"\n"
        )

        # act
        actual_result = get_bom_content(lockfile_content, "MatDarkmodeToggleButton", "0.1.1")

        # assert
        self.assertLess(actual_result.index("<name>alpha</name>"), actual_result.index("<name>zeta</name>"))

    def test_get_bom_content_states_the_codeunit_the_bill_of_materials_belongs_to(self) -> None:
        # arrange
        lockfile_content = "packages:\n"

        # act
        actual_result = get_bom_content(lockfile_content, "MatDarkmodeToggleButton", "0.1.1")

        # assert
        self.assertIn("<name>MatDarkmodeToggleButton</name>", actual_result)
        self.assertIn("<version>0.1.1</version>", actual_result)

    def test_get_build_arguments_for_images_of_repository_passes_every_declared_image_under_its_lowercase_name(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            repository = create_repository(temporary_folder, ["Debian;docker.io/library/debian;13.4-slim", "PlantUML;plantuml/plantuml;1.2026.8"])
            oci_image_manager = create_oci_image_manager(temporary_folder, os.path.join(temporary_folder, "NotMounted.csv"), False, True)[0]

            # act
            actual_result = get_build_arguments_for_images_of_repository(repository, oci_image_manager)

            # assert
            #every declared image is passed and not only the one a Dockerfile uses, because which of them it needs is only known
            #to the Dockerfile itself.
            self.assertEqual(["--build-arg", "image_debian=docker.io/library/debian:13.4-slim", "--build-arg", "image_plantuml=plantuml/plantuml:1.2026.8"], actual_result)

    def test_get_build_arguments_for_images_of_repository_uses_the_custom_registry_of_this_machine(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            repository = create_repository(temporary_folder, ["Debian;docker.io/library/debian;13.4-slim"])
            oci_image_manager = create_oci_image_manager(temporary_folder, os.path.join(temporary_folder, "NotMounted.csv"), False, True)[0]
            GeneralUtilities.write_lines_to_file(oci_image_manager.get_image_registries_file_in_configuration_folder(), ["ImageName;RegistryAddress", "Debian;myregistry.example.com/debian"])

            # act
            actual_result = get_build_arguments_for_images_of_repository(repository, oci_image_manager)

            # assert
            #this is the whole purpose of the build-argument: the address inside a Dockerfile would be resolved by buildkit, so
            #neither the custom registry nor the fallback-registry would apply to it.
            self.assertEqual(["--build-arg", "image_debian=myregistry.example.com/debian:13.4-slim"], actual_result)

    def test_get_build_arguments_for_images_of_repository_uses_the_fallback_registry_when_the_custom_registry_does_not_provide_the_image(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            repository = create_repository(temporary_folder, ["Debian;docker.io/library/debian;13.4-slim"])
            oci_image_manager = create_oci_image_manager(temporary_folder, os.path.join(temporary_folder, "NotMounted.csv"), False, False)[0]
            GeneralUtilities.write_lines_to_file(oci_image_manager.get_image_registries_file_in_configuration_folder(), ["ImageName;RegistryAddress", "Debian;myregistry.example.com/debian"])

            # act
            actual_result = get_build_arguments_for_images_of_repository(repository, oci_image_manager)

            # assert
            self.assertEqual(["--build-arg", "image_debian=docker.io/library/debian:13.4-slim"], actual_result)

    def test_build_image_archive_lets_docker_write_outside_of_the_target_folder_and_moves_the_archive_to_the_target_file(self) -> None:
        # The target-folder is mounted from the host when the build runs in a container, and docker must not write the
        # image-archive into such a folder directly (see __build_image_archive).
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            codeunit_folder = os.path.join(temporary_folder, "MyCodeUnit")
            target_folder = os.path.join(codeunit_folder, "Other", "Artifacts", "BuildResult_OCIImage")
            GeneralUtilities.ensure_directory_exists(target_folder)
            target_file = os.path.join(target_folder, "MyCodeUnit_v1.0.0_Linux-x64.tar")

            # act
            docker_arguments = build_image_archive(codeunit_folder, ["buildx", "build", "--tag", "mycodeunit:1.0.0"], target_file)

            # assert
            self.assertEqual(["docker", codeunit_folder, "buildx", "build", "--tag", "mycodeunit:1.0.0", "--output"], docker_arguments[:-2])
            self.assertEqual(".", docker_arguments[-1])
            docker_destination = docker_arguments[-2].removeprefix("type=docker,dest=")
            self.assertEqual("MyCodeUnit_v1.0.0_Linux-x64.tar", os.path.basename(docker_destination))
            self.assertFalse(Path(docker_destination).is_relative_to(temporary_folder))
            self.assertFalse(os.path.exists(docker_destination))
            self.assertEqual("image-archive", GeneralUtilities.read_text_from_file(target_file))

    def test_dockerfile_contains_healthcheck_returns_true_for_healthcheck_instruction(self) -> None:
        # arrange
        dockerfile_content = "FROM debian\nHEALTHCHECK --interval=30s CMD curl -f http://localhost/ || exit 1\nCMD [\"app\"]\n"

        # act
        actual_result = TFCPS_CodeUnitSpecific_Docker_Functions.dockerfile_contains_healthcheck(dockerfile_content)

        # assert
        self.assertTrue(actual_result)

    def test_dockerfile_contains_healthcheck_is_case_insensitive(self) -> None:
        # arrange
        dockerfile_content = "FROM debian\n  healthcheck CMD /healthcheck.sh\n"

        # act
        actual_result = TFCPS_CodeUnitSpecific_Docker_Functions.dockerfile_contains_healthcheck(dockerfile_content)

        # assert
        self.assertTrue(actual_result)

    def test_dockerfile_contains_healthcheck_returns_false_without_healthcheck_instruction(self) -> None:
        # arrange
        dockerfile_content = "FROM debian\n# HEALTHCHECK CMD /healthcheck.sh\nRUN echo HEALTHCHECK\nCMD [\"app\"]\n"

        # act
        actual_result = TFCPS_CodeUnitSpecific_Docker_Functions.dockerfile_contains_healthcheck(dockerfile_content)

        # assert
        self.assertFalse(actual_result)

    def test_dockerfile_contains_healthcheck_returns_false_for_healthcheck_none(self) -> None:
        # arrange
        dockerfile_content = "FROM debian\nHEALTHCHECK NONE\n"

        # act
        actual_result = TFCPS_CodeUnitSpecific_Docker_Functions.dockerfile_contains_healthcheck(dockerfile_content)

        # assert
        self.assertFalse(actual_result)

    def test_generate_certificate_for_development_purposes_generates_the_certificate_under_the_expected_name(self) -> None:
        # The name of the generated files is what every Dockerfile which embeds the certificate refers to, so it is part of
        # the contract of this function and not an implementation-detail.
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            resources_folder = os.path.join(temporary_folder, "Resources")
            ca_folder = os.path.join(temporary_folder, "CA")
            (tools, recorded_calls) = create_tools_with_recorded_certificate_commands()

            # act
            generate_certificate_for_development_purposes(tools, "TestProduct", resources_folder, ca_folder)

            # assert
            self.assertEqual([
                "generate_certificate:TestProductDevelopmentCertificate",
                "generate_certificate_sign_request:TestProductDevelopmentCertificate",
                "sign_certificate:TestProductDevelopmentCertificate",
            ], recorded_calls)

    def test_generate_certificate_for_development_purposes_keeps_a_certificate_which_is_not_expired(self) -> None:
        # This is the regression-scenario: the existence-check looked for a file named after the domain while the
        # generated file is named after the product, so it never found the existing certificate and every build generated
        # a new one.
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            resources_folder = os.path.join(temporary_folder, "Resources")
            ca_folder = os.path.join(temporary_folder, "CA")
            certificate_folder = os.path.join(resources_folder, "DevelopmentCertificate")
            GeneralUtilities.ensure_directory_exists(certificate_folder)
            certificate_file = os.path.join(certificate_folder, "TestProductDevelopmentCertificate.crt")
            GeneralUtilities.write_text_to_file(certificate_file, "certificate-of-the-previous-run")
            (tools, recorded_calls) = create_tools_with_recorded_certificate_commands()

            # act
            with patch.object(GeneralUtilities, "certificate_is_expired", return_value=False):
                generate_certificate_for_development_purposes(tools, "TestProduct", resources_folder, ca_folder)

            # assert
            self.assertEqual([], recorded_calls)
            self.assertEqual("certificate-of-the-previous-run", GeneralUtilities.read_text_from_file(certificate_file))

    def test_generate_certificate_for_development_purposes_replaces_an_expired_certificate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            resources_folder = os.path.join(temporary_folder, "Resources")
            ca_folder = os.path.join(temporary_folder, "CA")
            certificate_folder = os.path.join(resources_folder, "DevelopmentCertificate")
            GeneralUtilities.ensure_directory_exists(certificate_folder)
            GeneralUtilities.write_text_to_file(os.path.join(certificate_folder, "TestProductDevelopmentCertificate.crt"), "expired-certificate")
            (tools, recorded_calls) = create_tools_with_recorded_certificate_commands()

            # act
            with patch.object(GeneralUtilities, "certificate_is_expired", return_value=True):
                generate_certificate_for_development_purposes(tools, "TestProduct", resources_folder, ca_folder)

            # assert
            self.assertEqual([
                "generate_certificate:TestProductDevelopmentCertificate",
                "generate_certificate_sign_request:TestProductDevelopmentCertificate",
                "sign_certificate:TestProductDevelopmentCertificate",
            ], recorded_calls)

    def test_do_npm_install_installs_when_node_modules_does_not_exist(self) -> None:
        with tempfile.TemporaryDirectory() as package_json_folder:
            # arrange
            write_npm_dependency_files(package_json_folder, '{"version":"1.0.0"}', '{"lockfileVersion":3}')
            (tools, recorded_calls) = create_tools_with_recorded_npm_commands()

            # act
            tools.do_npm_install(package_json_folder, True, True)

            # assert
            self.assertEqual(["npm install --force", "npm install --package-lock-only --force", "npm clean-install --force"], recorded_calls)

    def test_do_npm_install_reuses_node_modules_when_the_dependency_files_are_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as package_json_folder:
            # arrange
            write_npm_dependency_files(package_json_folder, '{"version":"1.0.0"}', '{"lockfileVersion":3}')
            (tools, recorded_calls) = create_tools_with_recorded_npm_commands()
            tools.do_npm_install(package_json_folder, True, True)
            recorded_calls.clear()

            # act
            tools.do_npm_install(package_json_folder, True, True)

            # assert
            self.assertEqual([], recorded_calls)

    def test_do_npm_install_installs_again_when_package_lock_json_was_changed(self) -> None:
        with tempfile.TemporaryDirectory() as package_json_folder:
            # arrange
            write_npm_dependency_files(package_json_folder, '{"version":"1.0.0"}', '{"lockfileVersion":3,"packages":{"a":"19.2.0"}}')
            (tools, recorded_calls) = create_tools_with_recorded_npm_commands()
            tools.do_npm_install(package_json_folder, True, True)
            recorded_calls.clear()
            write_npm_dependency_files(package_json_folder, '{"version":"1.0.0"}', '{"lockfileVersion":3,"packages":{"a":"22.1.3"}}')

            # act
            tools.do_npm_install(package_json_folder, True, True)

            # assert
            #the cached node_modules contains the packages of the previous lock-file, so it must not be reused.
            self.assertEqual(["npm install --force", "npm install --package-lock-only --force", "npm clean-install --force"], recorded_calls)

    def test_do_npm_install_installs_again_when_package_json_was_changed(self) -> None:
        with tempfile.TemporaryDirectory() as package_json_folder:
            # arrange
            write_npm_dependency_files(package_json_folder, '{"dependencies":{"a":"19.2.0"}}', '{"lockfileVersion":3}')
            (tools, recorded_calls) = create_tools_with_recorded_npm_commands()
            tools.do_npm_install(package_json_folder, True, True)
            recorded_calls.clear()
            write_npm_dependency_files(package_json_folder, '{"dependencies":{"a":"22.1.3"}}', '{"lockfileVersion":3}')

            # act
            tools.do_npm_install(package_json_folder, True, True)

            # assert
            self.assertEqual(["npm install --force", "npm install --package-lock-only --force", "npm clean-install --force"], recorded_calls)

    def test_do_npm_install_installs_again_when_node_modules_was_installed_for_another_platform(self) -> None:
        with tempfile.TemporaryDirectory() as package_json_folder:
            # arrange
            write_npm_dependency_files(package_json_folder, '{"version":"1.0.0"}', '{"lockfileVersion":3}')
            (tools, recorded_calls) = create_tools_with_recorded_npm_commands()
            tools.do_npm_install(package_json_folder, True, True)
            recorded_calls.clear()
            fingerprint_marker_file = os.path.join(package_json_folder, "node_modules", ".sc_install_fingerprint")
            fingerprint_of_another_platform = GeneralUtilities.read_text_from_file(fingerprint_marker_file).replace(f"{sys.platform}-", "otherplatform-", 1)
            GeneralUtilities.write_text_to_file(fingerprint_marker_file, fingerprint_of_another_platform)

            # act
            tools.do_npm_install(package_json_folder, True, True)

            # assert
            self.assertEqual(["npm install --force", "npm install --package-lock-only --force", "npm clean-install --force"], recorded_calls)

    def test_do_npm_install_installs_when_the_cache_must_not_be_used(self) -> None:
        with tempfile.TemporaryDirectory() as package_json_folder:
            # arrange
            write_npm_dependency_files(package_json_folder, '{"version":"1.0.0"}', '{"lockfileVersion":3}')
            (tools, recorded_calls) = create_tools_with_recorded_npm_commands()
            tools.do_npm_install(package_json_folder, False, True)
            recorded_calls.clear()

            # act
            tools.do_npm_install(package_json_folder, False, False)

            # assert
            self.assertEqual(["npm install", "npm install --package-lock-only", "npm clean-install"], recorded_calls)

    @staticmethod
    def __get_logged_warnings(log) -> list[str]:
        return [call.args[0] for call in log.call_args_list if 1 < len(call.args) and call.args[1] == LogLevel.Warning]

    def test_do_project_linting_formats_the_not_git_ignored_markdown_files_of_the_repository(self) -> None:
        with tempfile.TemporaryDirectory() as repository:
            # arrange
            sc = ScriptCollectionCore()
            sc.run_program_argsasarray("git", ["init"], repository)
            GeneralUtilities.write_text_to_file(os.path.join(repository, ".gitignore"), "Ignored.md\n")
            for file in ["File.md", "Ignored.md"]:
                GeneralUtilities.write_text_to_file(os.path.join(repository, file), "-a\n")
            project_linting = TFCPS_ProjectLinting(sc)

            # act
            with patch.object(project_linting, "_TFCPS_ProjectLinting__run_codespell"):
                project_linting.do_project_linting(repository)

            # assert
            self.assertEqual("- a\n", GeneralUtilities.read_text_from_file(os.path.join(repository, "File.md")))
            self.assertEqual("-a\n", GeneralUtilities.read_text_from_file(os.path.join(repository, "Ignored.md")))

    def test_do_project_linting_does_not_format_the_markdown_files_generated_by_openspec(self) -> None:
        with tempfile.TemporaryDirectory() as repository:
            # arrange
            sc = ScriptCollectionCore()
            sc.run_program_argsasarray("git", ["init"], repository)
            openspec_skill_files = [os.path.join(repository, tool_folder, "skills", "openspec-explore", "SKILL.md") for tool_folder in [".agents", ".claude"]]
            other_skill_file = os.path.join(repository, ".agents", "skills", "product-knowledge", "SKILL.md")
            for file in openspec_skill_files + [other_skill_file]:
                GeneralUtilities.ensure_directory_exists(os.path.dirname(file))
                GeneralUtilities.write_text_to_file(file, "-a\n")
            project_linting = TFCPS_ProjectLinting(sc)

            # act
            with patch.object(project_linting, "_TFCPS_ProjectLinting__run_codespell"):
                project_linting.do_project_linting(repository)

            # assert
            #every build regenerates the files of openspec, so formatting them would change them again in every build.
            for file in openspec_skill_files:
                self.assertEqual("-a\n", GeneralUtilities.read_text_from_file(file))
            self.assertEqual("- a\n", GeneralUtilities.read_text_from_file(other_skill_file))

    def test_check_security_txt_file_warns_if_the_file_does_not_exist(self) -> None:
        with tempfile.TemporaryDirectory() as repository:
            # arrange
            project_linting = TFCPS_ProjectLinting(ScriptCollectionCore())
            with patch.object(project_linting.sc.log, "log") as log:

                # act
                project_linting._TFCPS_ProjectLinting__check_security_txt_file(repository)  # pylint:disable=protected-access

                # assert
                warnings = TasksForCommonProjectStructureTests.__get_logged_warnings(log)
                self.assertEqual(1, len(warnings))
                self.assertIn("security.txt' does not exist", warnings[0])

    def test_get_security_txt_fields_returns_the_values_grouped_by_lowercase_field_name(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            security_txt_file = os.path.join(folder, "security.txt")
            GeneralUtilities.write_text_to_file(security_txt_file, "# comment: ignored\nContact: mailto:a@example.com\ncontact: https://example.com/contact\nExpires: 2034-12-31T23:59:59Z\n")

            # act
            fields = TFCPS_ProjectLinting._TFCPS_ProjectLinting__get_security_txt_fields(security_txt_file)  # pylint:disable=protected-access

            # assert
            self.assertEqual({"contact": ["mailto:a@example.com", "https://example.com/contact"], "expires": ["2034-12-31T23:59:59Z"]}, fields)

    def __get_expiration_warnings(self, expires_values: list[str]) -> list[str]:
        project_linting = TFCPS_ProjectLinting(ScriptCollectionCore())
        now = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        with patch.object(project_linting.sc.log, "log") as log:
            project_linting._TFCPS_ProjectLinting__check_security_txt_expiration("security.txt", {"expires": expires_values}, now)  # pylint:disable=protected-access
            return TasksForCommonProjectStructureTests.__get_logged_warnings(log)

    def test_check_security_txt_expiration_does_not_warn_if_the_file_is_valid_for_more_than_3_months(self) -> None:
        self.assertEqual([], self.__get_expiration_warnings(["2034-12-31T23:59:59.999"]))

    def test_check_security_txt_expiration_warns_if_the_file_is_expired(self) -> None:
        warnings = self.__get_expiration_warnings(["2025-12-31T23:59:59Z"])
        self.assertEqual(1, len(warnings))
        self.assertIn("is expired", warnings[0])

    def test_check_security_txt_expiration_warns_if_the_file_expires_within_3_months(self) -> None:
        warnings = self.__get_expiration_warnings(["2026-03-01T00:00:00+00:00"])
        self.assertEqual(1, len(warnings))
        self.assertIn("expires within the next 3 months", warnings[0])

    def test_check_security_txt_expiration_warns_if_the_field_is_missing_or_invalid(self) -> None:
        self.assertIn("does not contain an 'Expires'-field", self.__get_expiration_warnings([])[0])
        self.assertIn("is not a valid timestamp", self.__get_expiration_warnings(["tomorrow"])[0])
        self.assertIn("more than one", self.__get_expiration_warnings(["2034-12-31T23:59:59Z", "2035-12-31T23:59:59Z"])[0])

    def test_check_security_txt_signature_warns_if_the_file_is_not_signed(self) -> None:
        with tempfile.TemporaryDirectory() as repository:
            # arrange
            project_linting = TFCPS_ProjectLinting(ScriptCollectionCore())
            security_txt_file = os.path.join(repository, "security.txt")
            GeneralUtilities.write_text_to_file(security_txt_file, "Contact: mailto:a@example.com\n")
            with patch.object(project_linting.sc.log, "log") as log:

                # act
                project_linting._TFCPS_ProjectLinting__check_security_txt_signature(security_txt_file, {}, True)  # pylint:disable=protected-access

                # assert
                warnings = TasksForCommonProjectStructureTests.__get_logged_warnings(log)
                self.assertEqual(1, len(warnings))
                self.assertIn("is not signed", warnings[0])

    def test_dearmor_pgp_public_key_returns_the_binary_content_without_armor_headers_and_checksum(self) -> None:
        # arrange
        armored = "text before\n-----BEGIN PGP PUBLIC KEY BLOCK-----\nComment: some comment\n\nAAEC\nAwQF\n=abcd\n-----END PGP PUBLIC KEY BLOCK-----\n"

        # act
        result = TFCPS_ProjectLinting._TFCPS_ProjectLinting__dearmor_pgp_public_key(armored)  # pylint:disable=protected-access

        # assert
        self.assertEqual(bytes([0, 1, 2, 3, 4, 5]), result)

    def test_dearmor_pgp_public_key_returns_none_if_there_is_no_public_key_block(self) -> None:
        self.assertIsNone(TFCPS_ProjectLinting._TFCPS_ProjectLinting__dearmor_pgp_public_key("<html>not found</html>"))  # pylint:disable=protected-access

    def test_check_security_txt_urls_are_reachable_warns_for_an_unreachable_url_and_ignores_a_non_http_value(self) -> None:
        # arrange
        project_linting = TFCPS_ProjectLinting(ScriptCollectionCore())
        response = SimpleNamespace(ok=False, status_code=404)
        response_context = MagicMock()
        response_context.__enter__.return_value = response
        fields = {"encryption": ["https://example.com/key.txt", "openpgp4fpr:BD519004BC880C732CA647B872A38C3476BE272F"]}
        with patch.object(project_linting.sc.log, "log") as log, patch("requests.get", return_value=response_context) as get:

            # act
            project_linting._TFCPS_ProjectLinting__check_security_txt_urls_are_reachable("security.txt", fields, "Encryption")  # pylint:disable=protected-access

            # assert
            warnings = TasksForCommonProjectStructureTests.__get_logged_warnings(log)
            self.assertEqual(1, len(warnings))
            self.assertIn("'https://example.com/key.txt'", warnings[0])
            self.assertIn("HTTP-status 404", warnings[0])
            get.assert_called_once()

    def test_run_linting_of_all_codeunits_raises_an_error_if_the_folder_is_no_repository_with_codeunits(self) -> None:
        with tempfile.TemporaryDirectory() as repository:
            # arrange
            tools = TFCPS_Tools_General(ScriptCollectionCore())

            # act & assert
            with self.assertRaises(ValueError):
                tools.run_linting_of_all_codeunits(repository)

    def test_run_linting_of_all_codeunits_runs_existing_linting_scripts_and_returns_codeunits_with_issues(self) -> None:
        with tempfile.TemporaryDirectory() as repository:
            # arrange
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".ScriptCollection"))
            GeneralUtilities.ensure_file_exists(os.path.join(repository, ".ScriptCollection", "ProductInformation.xml"))
            for codeunit_name in ["CodeunitA", "CodeunitB"]:
                GeneralUtilities.ensure_directory_exists(os.path.join(repository, codeunit_name, "Other", "QualityCheck"))
                GeneralUtilities.ensure_file_exists(os.path.join(repository, codeunit_name, "Other", "QualityCheck", "Linting.py"))
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, "CodeunitWithoutLinting"))
            sc = ScriptCollectionCore()
            tools = TFCPS_Tools_General(sc)
            exit_codes = {"CodeunitA": 0, "CodeunitB": 1}
            with patch.object(tools, "get_codeunits", return_value=["CodeunitA", "CodeunitB", "CodeunitWithoutLinting"]), patch.object(sc, "run_program", side_effect=lambda program, arguments, working_directory, **kwargs: (exit_codes[Path(working_directory).parent.parent.name], "", "", 0)) as run_program, patch.object(TFCPS_ProjectLinting, "do_project_linting") as do_project_linting:

                # act
                result = tools.run_linting_of_all_codeunits(repository)

                # assert
                self.assertEqual(["CodeunitB"], result)
                self.assertEqual(2, run_program.call_count)
                do_project_linting.assert_called_once_with(repository)
