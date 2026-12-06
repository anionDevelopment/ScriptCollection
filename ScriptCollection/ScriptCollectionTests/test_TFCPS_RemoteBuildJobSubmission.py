import io
import json
import unittest
from ..ScriptCollection.TFCPS.TFCPS_RemoteBuildJobSubmission import InvalidJobSubmissionError, JobDescription, JobSubmissionFormat, maximal_size_of_a_job_description_in_bytes


def create_job_description(environment_variables: dict[str, str]) -> JobDescription:
    return JobDescription("MyCodeunit", "bash", ["-c", "./gradlew assembleRelease"], "MyCodeunit/MyCodeunit", "MyCodeunit/MyCodeunit/build/outputs", environment_variables)


def create_body_with_description(description) -> bytes:
    """Returns a body whose description is the given value, to build bodies a correct client would not send."""
    serialized_description = json.dumps(description).encode("utf-8")
    return len(serialized_description).to_bytes(8, "big")+serialized_description


class JobSubmissionFormatTests(unittest.TestCase):

    def test_a_serialized_job_description_is_read_unchanged(self) -> None:
        # arrange
        job_description = create_job_description({"NAME": "value", "OTHER_NAME": "äöü €"})
        body = JobSubmissionFormat.serialize_job_description(job_description)+b"the repository-archive"

        # act
        read_job_description, size_of_the_job_description = JobSubmissionFormat.read_job_description(io.BytesIO(body), len(body))

        # assert
        self.assertEqual("MyCodeunit", read_job_description.codeunit_name)
        self.assertEqual("bash", read_job_description.program)
        self.assertEqual(["-c", "./gradlew assembleRelease"], read_job_description.arguments)
        self.assertEqual("MyCodeunit/MyCodeunit", read_job_description.working_directory)
        self.assertEqual("MyCodeunit/MyCodeunit/build/outputs", read_job_description.result_folder)
        self.assertEqual({"NAME": "value", "OTHER_NAME": "äöü €"}, read_job_description.environment_variables)
        self.assertEqual(b"the repository-archive", body[size_of_the_job_description:])

    def test_reading_a_job_description_leaves_the_repository_archive_in_the_stream(self) -> None:
        # The archive is taken as a stream by the runner afterwards, so reading the description must not consume any of it.
        # arrange
        body = JobSubmissionFormat.serialize_job_description(create_job_description({}))+b"the repository-archive"
        stream = io.BytesIO(body)

        # act
        JobSubmissionFormat.read_job_description(stream, len(body))

        # assert
        self.assertEqual(b"the repository-archive", stream.read())

    def test_an_environment_variable_which_is_larger_than_a_header_may_be_is_transferred(self) -> None:
        # This is the reason why the description is part of the body: a keystore which signs an app is larger than the
        # 8 kilobytes a reverse-proxy accepts per header by default.
        # arrange
        large_value = "A"*100000
        body = JobSubmissionFormat.serialize_job_description(create_job_description({"KEYSTORE": large_value}))

        # act
        read_job_description, _ = JobSubmissionFormat.read_job_description(io.BytesIO(body), len(body))

        # assert
        self.assertEqual(large_value, read_job_description.environment_variables["KEYSTORE"])

    def test_a_body_which_ends_inside_of_the_job_description_is_refused(self) -> None:
        # arrange
        body = JobSubmissionFormat.serialize_job_description(create_job_description({}))[:-1]

        # act
        with self.assertRaises(InvalidJobSubmissionError):
            JobSubmissionFormat.read_job_description(io.BytesIO(body), len(body))

    def test_a_body_which_is_only_a_repository_archive_is_refused(self) -> None:
        # A client of an older version sends the repository-archive as the whole body. Its first bytes (the magic number
        # of gzip) state a length which no description has, so it is refused instead of being read as a description.
        # arrange
        body = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff"+b"x"*100

        # act
        with self.assertRaises(InvalidJobSubmissionError) as raised:
            JobSubmissionFormat.read_job_description(io.BytesIO(body), len(body))

        # assert
        self.assertIn(str(maximal_size_of_a_job_description_in_bytes), str(raised.exception))

    def test_a_job_description_which_is_not_a_json_object_is_refused(self) -> None:
        for description in (["bash"], "bash", 1):
            with self.subTest(description=description):
                # arrange
                body = create_body_with_description(description)

                # act
                with self.assertRaises(InvalidJobSubmissionError):
                    JobSubmissionFormat.read_job_description(io.BytesIO(body), len(body))

    def test_a_job_description_which_is_not_json_is_refused(self) -> None:
        # arrange
        content = b"not json"
        body = len(content).to_bytes(8, "big")+content

        # act
        with self.assertRaises(InvalidJobSubmissionError):
            JobSubmissionFormat.read_job_description(io.BytesIO(body), len(body))

    def test_a_job_description_with_a_missing_or_invalid_property_is_refused_with_its_name(self) -> None:
        valid_description = {"codeunit_name": "MyCodeunit", "program": "bash", "arguments": [], "working_directory": ".", "result_folder": "build", "environment_variables": {}}
        invalid_values = {"codeunit_name": 1, "program": None, "arguments": ["a", 1], "working_directory": [], "result_folder": 1, "environment_variables": {"NAME": 1}}
        for property_name, invalid_value in invalid_values.items():
            for description in ({**valid_description, property_name: invalid_value}, {name: value for name, value in valid_description.items() if name != property_name}):
                with self.subTest(property_name=property_name, description=description):
                    # arrange
                    body = create_body_with_description(description)

                    # act
                    with self.assertRaises(InvalidJobSubmissionError) as raised:
                        JobSubmissionFormat.read_job_description(io.BytesIO(body), len(body))

                    # assert
                    self.assertIn(f"valid value for {property_name}.", str(raised.exception))

    def test_valid_set_of_environment_variables(self) -> None:
        self.assertTrue(JobSubmissionFormat.is_valid_set_of_environment_variables({}))
        self.assertTrue(JobSubmissionFormat.is_valid_set_of_environment_variables({"NAME": "value"}))

    def test_invalid_set_of_environment_variables(self) -> None:
        self.assertFalse(JobSubmissionFormat.is_valid_set_of_environment_variables(["NAME"]))
        self.assertFalse(JobSubmissionFormat.is_valid_set_of_environment_variables({"NAME": 1}))
        self.assertFalse(JobSubmissionFormat.is_valid_set_of_environment_variables({"": "value"}))
        self.assertFalse(JobSubmissionFormat.is_valid_set_of_environment_variables({"NA=ME": "value"}))
