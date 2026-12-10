import os
import re
import tempfile
import unittest
from unittest.mock import patch
from ..ScriptCollection.GeneralUtilities import GeneralUtilities
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore
from ..ScriptCollection.TFCPS.NodeModulesVolumes import NodeModulesVolumes
from ..ScriptCollection.TFCPS.TFCPS_CodeUnit_BuildCodeUnits import TFCPS_CodeUnit_BuildCodeUnits
from ..ScriptCollection.TFCPS.TFCPS_Tools_General import TFCPS_Tools_General, CommonProjectStructureVersion
from .test_TFCPS_Other import create_build_codeunits_for_folder


def create_node_modules_volumes(repository: str) -> NodeModulesVolumes:
    return NodeModulesVolumes(TFCPS_Tools_General(ScriptCollectionCore()), repository)


def write_codeunit(repository: str, codeunit_name: str, enabled: bool = True) -> str:
    """Writes a codeunit which consists only of its codeunit-file and returns its folder."""
    codeunit_folder = os.path.join(repository, codeunit_name)
    GeneralUtilities.ensure_directory_exists(codeunit_folder)
    namespace = TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)
    codeunit_file = os.path.join(codeunit_folder, f"{codeunit_name}.codeunit.xml")
    GeneralUtilities.write_text_to_file(codeunit_file, f'<codeunit xmlns="{namespace}" codeunitspecificationversion="{CommonProjectStructureVersion}" enabled="{str(enabled).lower()}"><name>{codeunit_name}</name></codeunit>')
    return codeunit_folder


def write_package_file(folder: str) -> None:
    GeneralUtilities.ensure_directory_exists(folder)
    GeneralUtilities.write_text_to_file(os.path.join(folder, "package.json"), "{}")


def get_base_mount_arguments(build_codeunits: TFCPS_CodeUnit_BuildCodeUnits, repository: str) -> list[str]:
    """Returns the docker-arguments with which scbuildcodeunits -c makes the given repository available in the build-container."""
    # pylint:disable=protected-access
    folders: tuple[str, str] = build_codeunits._TFCPS_CodeUnit_BuildCodeUnits__get_folders_inside_container(repository)
    return build_codeunits._TFCPS_CodeUnit_BuildCodeUnits__get_base_mount_arguments(repository, folders[0], folders[1])


class NodeModulesVolumesTests(unittest.TestCase):

    def test_package_folders_are_the_folders_with_a_package_file(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            write_package_file(repository)
            write_package_file(write_codeunit(repository, "MyNodeJSCodeUnit"))
            write_package_file(os.path.join(write_codeunit(repository, "MyTypeScriptCodeUnit"), "MyTypeScriptCodeUnit"))
            write_codeunit(repository, "MyDotNetCodeUnit")
            node_modules_volumes = create_node_modules_volumes(repository)

            # act
            actual_result = node_modules_volumes.get_package_folders()

            # assert
            #a NodeJS-codeunit has its package-file in the codeunit-folder, a TypeScript-codeunit in its source-folder.
            self.assertEqual(["", "MyNodeJSCodeUnit", "MyTypeScriptCodeUnit/MyTypeScriptCodeUnit"], actual_result)

    def test_package_folders_are_empty_for_a_repository_without_a_package_file(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            write_codeunit(repository, "MyDotNetCodeUnit")
            node_modules_volumes = create_node_modules_volumes(repository)

            # act
            actual_result = node_modules_volumes.get_package_folders()

            # assert
            self.assertEqual([], actual_result)

    def test_package_folders_do_not_contain_a_disabled_codeunit(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            write_package_file(write_codeunit(repository, "MyDisabledCodeUnit", False))
            node_modules_volumes = create_node_modules_volumes(repository)

            # act
            actual_result = node_modules_volumes.get_package_folders()

            # assert
            #a disabled codeunit is not built, so nothing is installed for it.
            self.assertEqual([], actual_result)

    def test_package_folders_do_not_contain_a_folder_which_is_no_codeunit(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            write_package_file(os.path.join(repository, "NoCodeUnit"))
            node_modules_volumes = create_node_modules_volumes(repository)

            # act
            actual_result = node_modules_volumes.get_package_folders()

            # assert
            self.assertEqual([], actual_result)

    def test_volume_name_states_the_folder_and_is_a_valid_name_of_a_docker_volume(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            node_modules_volumes = create_node_modules_volumes(repository)

            # act
            name_for_repository = node_modules_volumes.get_volume_name("")
            name_for_codeunit = node_modules_volumes.get_volume_name("MyCodeUnit")
            name_for_source_folder = node_modules_volumes.get_volume_name("MyCodeUnit/MyCodeUnit")

            # assert
            self.assertRegex(name_for_repository, "^scbuild-[0-9a-f]{12}-node-modules$")
            self.assertRegex(name_for_codeunit, "^scbuild-[0-9a-f]{12}-mycodeunit-node-modules$")
            self.assertRegex(name_for_source_folder, "^scbuild-[0-9a-f]{12}-mycodeunit-mycodeunit-node-modules$")
            for name in [name_for_repository, name_for_codeunit, name_for_source_folder]:
                self.assertIsNotNone(re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]+", name))

    def test_volume_name_is_stable_for_a_repository(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:

            # act
            first_name = create_node_modules_volumes(repository).get_volume_name("MyCodeUnit")
            second_name = create_node_modules_volumes(os.path.join(repository, ".")).get_volume_name("MyCodeUnit")

            # assert
            #the volume is only reused by the next build if the name does not depend on how the path of the repository was written.
            self.assertEqual(first_name, second_name)

    def test_volume_name_differs_between_two_working_copies(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as first_repository, tempfile.TemporaryDirectory() as second_repository:

            # act
            first_name = create_node_modules_volumes(first_repository).get_volume_name("MyCodeUnit")
            second_name = create_node_modules_volumes(second_repository).get_volume_name("MyCodeUnit")

            # assert
            #two working-copies of the same product can have different dependencies, so they must not share the installed packages.
            self.assertNotEqual(first_name, second_name)

    def test_volume_arguments_mount_a_volume_over_each_node_modules_folder(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            write_package_file(repository)
            write_package_file(write_codeunit(repository, "MyCodeUnit"))
            node_modules_volumes = create_node_modules_volumes(repository)

            # act
            actual_result = node_modules_volumes.get_volume_arguments("/Workspace/Project/MyProduct")

            # assert
            self.assertEqual([
                "-v", f"{node_modules_volumes.get_volume_name('')}:/Workspace/Project/MyProduct/node_modules",
                "-v", f"{node_modules_volumes.get_volume_name('MyCodeUnit')}:/Workspace/Project/MyProduct/MyCodeUnit/node_modules",
            ], actual_result)

    def test_build_container_on_a_host_gets_the_volumes_in_addition_to_the_bind_mount(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            write_package_file(write_codeunit(repository, "MyCodeUnit"))
            build_codeunits = create_build_codeunits_for_folder(repository)
            with patch.object(build_codeunits, "_TFCPS_CodeUnit_BuildCodeUnits__is_running_in_container", return_value=False):

                # act
                actual_result = get_base_mount_arguments(build_codeunits, repository)

                # assert
                #the repository itself stays bind-mounted, so everything except the installed packages is still written to the host.
                repository_in_container = f"/Workspace/Project/{os.path.basename(repository)}"
                volume_name = create_node_modules_volumes(repository).get_volume_name("MyCodeUnit")
                self.assertEqual(["-v", f"{repository}:{repository_in_container}", "-v", f"{volume_name}:{repository_in_container}/MyCodeUnit/node_modules"], actual_result)

    def test_build_container_in_a_container_gets_no_volumes(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            write_package_file(write_codeunit(repository, "MyCodeUnit"))
            build_codeunits = create_build_codeunits_for_folder(repository)
            with patch.object(build_codeunits, "_TFCPS_CodeUnit_BuildCodeUnits__is_running_in_container", return_value=True), patch.object(build_codeunits.sc, "get_own_container_id", return_value="abc123"):

                # act
                actual_result = get_base_mount_arguments(build_codeunits, repository)

                # assert
                #the shared volumes of the own container already define where the "node_modules"-folders are located.
                self.assertEqual(["--volumes-from", "abc123"], actual_result)
