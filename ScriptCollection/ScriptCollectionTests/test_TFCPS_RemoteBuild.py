import os
import io
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from ..ScriptCollection.GeneralUtilities import GeneralUtilities
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore
from ..ScriptCollection.SCLog import LogLevel
from ..ScriptCollection.TFCPS import TFCPS_RemoteBuild as remote_build_module
from ..ScriptCollection.TFCPS.TFCPS_RemoteBuildJobSubmission import JobDescription, JobSubmissionFormat, content_type_of_a_job_submission
from ..ScriptCollection.TFCPS.TFCPS_RemoteBuild import TFCPS_RemoteBuild, RunnerEndpoint, RunnerOperatingSystem, RunnerNotReachableError, RunnerRequestFailedError
from ..ScriptCollection.TFCPS.TFCPS_Tools_General import TFCPS_Tools_General
from .test_NodeModulesVolumes import write_codeunit


class FakeClock:
    """Replaces the time-module of TFCPS_RemoteBuild in a test, so that a test which exercises how long the client waits
    does not have to wait itself: sleeping moves this clock forward instead of the test."""

    def __init__(self):
        self.current_time = 0.0

    def time(self) -> float:
        return self.current_time

    def sleep(self, seconds: float) -> None:
        self.current_time = self.current_time+seconds


def create_remote_build_with_answers(answers: list) -> tuple:
    """Returns a TFCPS_RemoteBuild whose requests are answered by the given answers instead of by a real runner, together
    with the list which collects the requests which were done. Each answer is used for one request: an answer which is an
    exception is raised, every other answer is returned as the answer of the runner."""
    sc = ScriptCollectionCore()
    #Quiet, because the client logs that a runner is not reachable - which is the expected behavior here and therefore
    #must not appear in the output of the testrun.
    sc.log.loglevel = LogLevel.Quiet
    remote_build = TFCPS_RemoteBuild(sc)
    done_requests: list = []

    def answer_request(endpoint: RunnerEndpoint, method: str, path: str, timeout_in_seconds: int):
        done_requests.append((method, path))
        answer = answers[len(done_requests)-1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    # pylint:disable=protected-access
    setattr(remote_build, "_TFCPS_RemoteBuild__http", answer_request)
    return remote_build, done_requests


def http_of_running_job(remote_build: TFCPS_RemoteBuild, method: str, path: str, retry_interval_in_seconds: int) -> tuple:
    """Calls the private TFCPS_RemoteBuild.__http_of_running_job for a test, the same way the other tests of this
    repository access a private method."""
    # pylint:disable=protected-access
    return remote_build._TFCPS_RemoteBuild__http_of_running_job(create_endpoint(), method, path, 300, retry_interval_in_seconds)


def get_job_status(remote_build: TFCPS_RemoteBuild, job_id: str) -> dict:
    """Calls the private TFCPS_RemoteBuild.__get_job_status for a test, the same way http_of_running_job above accesses
    another private method."""
    # pylint:disable=protected-access
    return remote_build._TFCPS_RemoteBuild__get_job_status(create_endpoint(), job_id, RunnerOperatingSystem.Android, 0)


def http(remote_build: TFCPS_RemoteBuild, method: str, path: str) -> tuple:
    """Calls the private TFCPS_RemoteBuild.__http for a test, the same way http_of_running_job above accesses another
    private method."""
    # pylint:disable=protected-access
    return remote_build._TFCPS_RemoteBuild__http(create_endpoint(), method, path, 300)


def create_endpoint() -> RunnerEndpoint:
    """Returns a runner-endpoint which is never really contacted by these tests."""
    return RunnerEndpoint("https://runner.example.com", "TestUser", "TestPassword")


#The folder of a flutter-package which is generated for the machine it was generated on (see
#TFCPS_RemoteBuild.run_program_on_runner), stated relative to the repository like the caller states it.
_generated_folder_of_the_machine: str = "Codeunit/package/.dart_tool"


def create_file(repository: str, file_relative: str, content: str) -> None:
    """Creates the file with the given content inside the given repository, including the folder it lies in."""
    file = os.path.join(repository, file_relative.replace("/", os.sep))
    GeneralUtilities.ensure_directory_exists(os.path.dirname(file))
    GeneralUtilities.write_text_to_file(file, content)


def create_repository(folder: str) -> str:
    """Creates a working-tree which contains the files a codeunit consists of as well as a file inside the folder which
    is generated for the machine the build is started on, and returns the folder of that repository."""
    repository = os.path.join(folder, "Repository")
    create_file(repository, "Codeunit/package/pubspec.yaml", "name: package")
    create_file(repository, "Codeunit/package/lib/main.dart", "void main() {}")
    create_file(repository, f"{_generated_folder_of_the_machine}/package_config.json", '{"configVersion": 2}')
    return repository


def create_archive(repository: str, folders_which_are_not_transferred_relative: list[str]) -> set[str]:
    """Returns the names of the files of the archive which is created of the given repository, relative to that
    repository. Calls the private TFCPS_RemoteBuild.__create_repository_archive, the same way the helpers above access
    a private method: creating the archive is one step of running a program on a runner, and everything else of that
    step needs a runner, which a testcase must not need."""
    remote_build = TFCPS_RemoteBuild(ScriptCollectionCore())
    # pylint:disable=protected-access
    archive_file = remote_build._TFCPS_RemoteBuild__create_repository_archive(repository, folders_which_are_not_transferred_relative)
    try:
        with tarfile.open(archive_file, "r:gz") as archive:
            return {member.name.removeprefix("./") for member in archive.getmembers() if member.isfile()}
    finally:
        GeneralUtilities.ensure_file_does_not_exist(archive_file)


class TFCPS_RemoteBuildTests(unittest.TestCase):

    def test_http_of_running_job_returns_the_answer_of_the_runner(self) -> None:
        # arrange
        remote_build, done_requests = create_remote_build_with_answers([(200, b"content-of-the-log")])

        # act
        actual_result = http_of_running_job(remote_build, "GET", "/jobs/job1/logs", 0)

        # assert
        self.assertEqual((200, b"content-of-the-log"), actual_result)
        self.assertEqual([("GET", "/jobs/job1/logs")], done_requests)

    def test_http_of_running_job_repeats_the_request_while_the_runner_is_not_reachable(self) -> None:
        # arrange
        remote_build, done_requests = create_remote_build_with_answers([RunnerNotReachableError("Not reachable."), RunnerNotReachableError("Not reachable."), (200, b"content-of-the-log")])

        # act
        with patch.object(remote_build_module, "time", FakeClock()):
            actual_result = http_of_running_job(remote_build, "GET", "/jobs/job1/logs", 60)

        # assert
        self.assertEqual((200, b"content-of-the-log"), actual_result)
        self.assertEqual(3, len(done_requests))

    def test_http_of_running_job_gives_up_when_the_runner_is_not_reachable_for_too_long(self) -> None:
        # arrange
        amount_of_answers = 7  # the amount of requests which fit into the tolerated interruption when 60 seconds are waited between them
        remote_build, done_requests = create_remote_build_with_answers([RunnerNotReachableError("Not reachable.") for _ in range(amount_of_answers)])

        # act
        with patch.object(remote_build_module, "time", FakeClock()):
            with self.assertRaises(RunnerNotReachableError) as raised:
                http_of_running_job(remote_build, "GET", "/jobs/job1/logs", 60)

        # assert
        self.assertIn("may still be running on the runner", str(raised.exception))
        self.assertEqual(amount_of_answers, len(done_requests))

    def test_http_of_running_job_does_not_repeat_a_request_which_the_runner_answered(self) -> None:
        # arrange
        remote_build, done_requests = create_remote_build_with_answers([RunnerRequestFailedError("The runner-request failed with status 500.", 500)])

        # act
        with self.assertRaises(RunnerRequestFailedError):
            http_of_running_job(remote_build, "GET", "/jobs/job1/logs", 0)

        # assert
        self.assertEqual(1, len(done_requests))

    def test_get_job_status_returns_the_state_of_the_job(self) -> None:
        # arrange
        remote_build, _ = create_remote_build_with_answers([(200, b'{"state": "running", "exitcode": null}')])

        # act
        actual_result = get_job_status(remote_build, "job1")

        # assert
        self.assertEqual("running", actual_result["state"])

    def test_get_job_status_states_that_the_build_has_no_result_when_the_runner_does_not_know_the_job(self) -> None:
        # arrange
        remote_build, _ = create_remote_build_with_answers([RunnerRequestFailedError("The runner-request failed with status 404: Unknown job", 404)])

        # act
        with self.assertRaises(ValueError) as raised:
            get_job_status(remote_build, "job1")

        # assert
        self.assertIn("does not know the job 'job1'", str(raised.exception))

    def test_run_program_on_runner_states_required_operating_system_if_no_runner_is_configured(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        sc.log.loglevel = LogLevel.Quiet
        remote_build = TFCPS_RemoteBuild(sc)
        repository = os.path.join(tempfile.gettempdir(), "repository")

        # act
        with patch.object(remote_build, "_TFCPS_RemoteBuild__load_runner_endpoints", return_value=[]):
            with self.assertRaises(ValueError) as raised:
                remote_build.run_program_on_runner(RunnerOperatingSystem.Windows, repository, "MyCodeUnit", "flutter", ["build", "windows"], repository, os.path.join(repository, "build"), [], {})

        # assert
        self.assertIn("No remote-build-runner is configured", str(raised.exception))
        self.assertIn("operating-system 'Windows'", str(raised.exception))
        self.assertIn("'flutter build windows'", str(raised.exception))
        self.assertIn("codeunit 'MyCodeUnit'", str(raised.exception))

    def test_has_runner_configured_for_is_false_if_no_runner_is_configured(self) -> None:
        # arrange
        remote_build, done_requests = create_remote_build_with_answers([])

        # act
        with patch.object(remote_build, "_TFCPS_RemoteBuild__load_runner_endpoints", return_value=[]):
            result = remote_build.has_runner_configured_for(RunnerOperatingSystem.Windows)

        # assert
        self.assertFalse(result)
        self.assertEqual([], done_requests)

    def test_has_runner_configured_for_is_false_if_only_a_runner_for_another_operating_system_is_configured(self) -> None:
        # arrange
        remote_build, done_requests = create_remote_build_with_answers([(200, b"Android")])

        # act
        with patch.object(remote_build, "_TFCPS_RemoteBuild__load_runner_endpoints", return_value=[create_endpoint()]):
            result = remote_build.has_runner_configured_for(RunnerOperatingSystem.Windows)

        # assert
        self.assertFalse(result)
        self.assertEqual([("GET", "/os")], done_requests)

    def test_has_runner_configured_for_is_true_if_a_configured_runner_provides_the_operating_system(self) -> None:
        # arrange
        remote_build, _ = create_remote_build_with_answers([(200, b"Android"), (200, b"Windows")])

        # act
        with patch.object(remote_build, "_TFCPS_RemoteBuild__load_runner_endpoints", return_value=[create_endpoint(), create_endpoint()]):
            result = remote_build.has_runner_configured_for(RunnerOperatingSystem.Windows)

        # assert
        self.assertTrue(result)

    def test_has_runner_configured_for_fails_if_no_configured_runner_can_be_reached(self) -> None:
        # arrange
        remote_build, _ = create_remote_build_with_answers([RunnerNotReachableError("The runner could not be reached.")])

        # act
        with patch.object(remote_build, "_TFCPS_RemoteBuild__load_runner_endpoints", return_value=[create_endpoint()]):
            with self.assertRaises(ValueError) as raised:
                remote_build.has_runner_configured_for(RunnerOperatingSystem.Windows)

        # assert
        self.assertIn("None of the configured remote-build-runners could be reached", str(raised.exception))

    def test_http_states_which_request_could_not_reach_which_runner(self) -> None:
        # arrange
        sc = ScriptCollectionCore()
        sc.log.loglevel = LogLevel.Quiet
        remote_build = TFCPS_RemoteBuild(sc)
        connection_error = ConnectionResetError(10054, "An existing connection was forcibly closed by the remote host")

        # act
        with patch.object(remote_build_module.urllib.request, "urlopen", side_effect=connection_error):
            with self.assertRaises(RunnerNotReachableError) as raised:
                http(remote_build, "GET", "/jobs/job1/logs")

        # assert
        self.assertIn("https://runner.example.com", str(raised.exception))
        self.assertIn("GET /jobs/job1/logs", str(raised.exception))

    def test_the_archive_of_the_repository_contains_the_working_tree(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            repository = create_repository(folder)

            # act
            actual_files = create_archive(repository, [])

            # assert
            self.assertIn("Codeunit/package/pubspec.yaml", actual_files)
            self.assertIn("Codeunit/package/lib/main.dart", actual_files)
            self.assertIn(f"{_generated_folder_of_the_machine}/package_config.json", actual_files)

    def test_a_folder_which_is_not_transferred_is_not_part_of_the_archive(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            repository = create_repository(folder)

            # act
            actual_files = create_archive(repository, [_generated_folder_of_the_machine])

            # assert
            self.assertNotIn(f"{_generated_folder_of_the_machine}/package_config.json", actual_files)
            self.assertIn("Codeunit/package/pubspec.yaml", actual_files)
            self.assertIn("Codeunit/package/lib/main.dart", actual_files)

    def test_a_folder_which_is_not_transferred_does_not_exclude_a_folder_whose_name_starts_with_the_same_characters(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            repository = create_repository(folder)
            file_of_a_similarly_named_folder = "Codeunit/package/.dart_tool_of_something_else/file.txt"
            create_file(repository, file_of_a_similarly_named_folder, "content")

            # act
            actual_files = create_archive(repository, [_generated_folder_of_the_machine])

            # assert
            self.assertIn(file_of_a_similarly_named_folder, actual_files)

    def test_artifact_folders_which_a_codeunit_does_not_use_are_the_ones_of_the_product_and_of_the_other_codeunits(self) -> None:
        with tempfile.TemporaryDirectory() as repository:
            # arrange
            write_codeunit(repository, "App")
            write_codeunit(repository, "Backend")
            write_codeunit(repository, "DisabledImage", False)
            GeneralUtilities.ensure_directory_exists(os.path.join(repository, "Other"))

            # act
            actual_folders = TFCPS_Tools_General(ScriptCollectionCore()).get_artifact_folders_which_a_codeunit_does_not_use(repository, "App")

            # assert
            expected_folders = [
                os.path.join(repository, "Other", "Resources", "Artifacts"),
                os.path.join(repository, "Backend", "Other", "Artifacts"),
                os.path.join(repository, "DisabledImage", "Other", "Artifacts"),
            ]
            self.assertEqual(sorted(expected_folders), sorted(actual_folders))

    def test_artifacts_which_a_codeunit_does_not_use_are_not_part_of_the_archive(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            # arrange
            repository = create_repository(folder)
            write_codeunit(repository, "Codeunit")
            write_codeunit(repository, "Image")
            create_file(repository, "Other/Resources/Artifacts/Product_Artifacts_v1.0.0.zip", "artifacts of the product")
            create_file(repository, "Image/Other/Artifacts/BuildResult_OCIImage/Image.tar", "artifact of another codeunit")
            create_file(repository, "Image/Dockerfile", "FROM scratch")
            create_file(repository, "Codeunit/Other/Artifacts/BuildResult/app.txt", "artifact of the codeunit itself")
            create_file(repository, "Codeunit/Other/Resources/DependentCodeUnits/Image/Image.tar", "artifact the codeunit depends on")
            folders_which_are_not_transferred = TFCPS_Tools_General(ScriptCollectionCore()).get_artifact_folders_which_a_codeunit_does_not_use(repository, "Codeunit")

            # act
            actual_files = create_archive(repository, [os.path.relpath(folder_which_is_not_transferred, repository) for folder_which_is_not_transferred in folders_which_are_not_transferred])

            # assert
            self.assertNotIn("Other/Resources/Artifacts/Product_Artifacts_v1.0.0.zip", actual_files)
            self.assertNotIn("Image/Other/Artifacts/BuildResult_OCIImage/Image.tar", actual_files)
            self.assertIn("Image/Dockerfile", actual_files)
            self.assertIn("Codeunit/Other/Artifacts/BuildResult/app.txt", actual_files)
            self.assertIn("Codeunit/Other/Resources/DependentCodeUnits/Image/Image.tar", actual_files)
            self.assertIn("Codeunit/package/pubspec.yaml", actual_files)

    def test_the_description_of_a_job_is_part_of_the_body_of_its_submission_and_not_of_its_headers(self) -> None:
        # A header is limited in its size by every server which handles the request, so nothing which describes the job is
        # allowed to be transferred as one.
        # arrange
        job_description = JobDescription("MyCodeunit", "bash", ["gradlew"], "MyCodeunit/MyCodeunit", "MyCodeunit/MyCodeunit/build/outputs", {"NAME": "value"})
        repository_archive = b"the repository-archive"

        # act
        headers = TFCPS_RemoteBuild.get_headers_of_job_submission()
        body = TFCPS_RemoteBuild.get_body_of_job_submission(job_description, repository_archive)

        # assert
        self.assertEqual({"Content-Type": content_type_of_a_job_submission}, headers)
        stream = io.BytesIO(body)
        read_job_description, size_of_the_job_description = JobSubmissionFormat.read_job_description(stream, len(body))
        self.assertEqual({"NAME": "value"}, read_job_description.environment_variables)
        self.assertEqual(["gradlew"], read_job_description.arguments)
        self.assertEqual(repository_archive, body[size_of_the_job_description:])
        self.assertEqual(repository_archive, stream.read())

    def test_a_runner_which_applied_the_environment_variables_is_accepted(self) -> None:
        TFCPS_RemoteBuild.assert_runner_applied_environment_variables({"job_id": "job1", "applied_environment_variables": ["A", "B"]}, {"B": "2", "A": "1"}, "https://runner.example.com")

    def test_a_runner_which_does_not_support_environment_variables_is_refused_if_there_are_some(self) -> None:
        with self.assertRaises(ValueError) as raised:
            TFCPS_RemoteBuild.assert_runner_applied_environment_variables({"job_id": "job1"}, {"A": "1"}, "https://runner.example.com")
        self.assertIn("does not support environment-variables", str(raised.exception))

    def test_a_runner_which_does_not_support_environment_variables_is_accepted_if_there_are_none(self) -> None:
        TFCPS_RemoteBuild.assert_runner_applied_environment_variables({"job_id": "job1"}, {}, "https://runner.example.com")

    def test_a_runner_which_applied_other_environment_variables_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            TFCPS_RemoteBuild.assert_runner_applied_environment_variables({"job_id": "job1", "applied_environment_variables": ["A"]}, {"A": "1", "B": "2"}, "https://runner.example.com")
