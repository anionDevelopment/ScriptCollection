import unittest
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore
from ..ScriptCollection.SCLog import LogLevel


def create_script_collection_core(executed_programs: list[tuple[str, list[str]]]) -> ScriptCollectionCore:
    """Returns a ScriptCollectionCore which records the programs instead of running them, because a testcase must not communicate with a registry."""
    result = ScriptCollectionCore()
    result.log.loglevel = LogLevel.Quiet
    setattr(result, "get_docker_registry_credentials_from_environment_variables", lambda: [])

    def run_program_argsasarray(program: str, arguments: list[str], **kwargs) -> tuple[int, str, str, int]:  # pylint: disable=unused-argument
        executed_programs.append((program, arguments))
        return (0, "", "", 0)
    setattr(result, "run_program_argsasarray", run_program_argsasarray)
    return result


class AddImageToCustomRegistryTests(unittest.TestCase):

    def test_only_the_given_platforms_are_copied(self) -> None:
        # arrange
        executed_programs: list[tuple[str, list[str]]] = []
        sc = create_script_collection_core(executed_programs)

        # act
        sc.add_image_to_custom_docker_image_registry("docker.io/library", "alpine", "myregistry.example.com", "alpine", "3.23.2", None, None, ["linux/amd64", "linux/arm64"])

        # assert
        self.assertEqual([("docker", ["buildx", "imagetools", "create", "--tag", "myregistry.example.com/alpine:3.23.2", "--platform", "linux/amd64", "--platform", "linux/arm64", "docker.io/library/alpine:3.23.2"])], executed_programs)

    def test_all_platforms_are_copied_if_no_platforms_are_given(self) -> None:
        # arrange
        executed_programs: list[tuple[str, list[str]]] = []
        sc = create_script_collection_core(executed_programs)

        # act
        sc.add_image_to_custom_docker_image_registry("docker.io/library", "alpine", "myregistry.example.com", "alpine", "3.23.2", None, None, None)

        # assert
        self.assertEqual([("docker", ["buildx", "imagetools", "create", "--tag", "myregistry.example.com/alpine:3.23.2", "docker.io/library/alpine:3.23.2"])], executed_programs)

    def test_empty_platform_list_is_refused(self) -> None:
        # arrange
        sc = create_script_collection_core([])

        # act & assert
        with self.assertRaises(ValueError):
            sc.add_image_to_custom_docker_image_registry("docker.io/library", "alpine", "myregistry.example.com", "alpine", "3.23.2", None, None, [])
