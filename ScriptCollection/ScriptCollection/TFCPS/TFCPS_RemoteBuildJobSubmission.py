import json
from ..GeneralUtilities import GeneralUtilities

#Content-type of the request which submits a job to a task-runner (see JobSubmissionFormat). It names the format of
#the body, so that a runner can tell a submission in this format from one in another format (for example the one of a
#client of an older version, which transferred the description of the job in headers) and refuse the latter with a
#statement instead of interpreting its body wrongly.
content_type_of_a_job_submission: str = "application/vnd.scriptcollection.taskrunner.job-v2"

#Amount of bytes at the begin of the body of a job-submission which state the length of the description of the job.
_size_of_the_length_of_the_job_description_in_bytes: int = 8

#Maximal size of the description of a job. The description is held in memory as a whole (in contrast to the
#repository-archive which follows it), so a runner does not accept an arbitrarily large one. The largest expected part
#of a description are environment-variables which contain files (for example the keystores which sign an app), which
#are a few kilobytes each.
maximal_size_of_a_job_description_in_bytes: int = 16*1024*1024


class InvalidJobSubmissionError(ValueError):
    """The body of a request which submits a job is not in the format of JobSubmissionFormat. That is a defect of the
    client which sent it and not of the runner which received it."""


class JobDescription:
    """States what a task-runner has to run for a job: everything of a job-submission except the repository."""
    codeunit_name: str = None
    program: str = None
    arguments: list[str] = None
    #Folder the program is run in, relative to the repository.
    working_directory: str = None
    #Folder whose content is the result of the job, relative to the repository.
    result_folder: str = None
    #Environment-variables which are set for the program of the job only.
    environment_variables: dict[str, str] = None

    def __init__(self, codeunit_name: str, program: str, arguments: list[str], working_directory: str, result_folder: str, environment_variables: dict[str, str]):
        self.codeunit_name = codeunit_name
        self.program = program
        self.arguments = arguments
        self.working_directory = working_directory
        self.result_folder = result_folder
        self.environment_variables = environment_variables


class JobSubmissionFormat:
    """Defines the body of the request which submits a job to a task-runner, for the client which writes it
    (TFCPS_RemoteBuild) and for the runner which reads it (SCTaskRunnerServer):

    - 8 bytes: the length of the description of the job in bytes (unsigned, big-endian)
    - the description of the job: a json-object (utf-8), see JobDescription
    - the rest of the body: the repository-archive (tar.gz)

    The description is part of the body and not transferred as headers, because the size of a header is limited by
    every server which handles the request (for example a reverse-proxy in front of the runner accepts only a few
    kilobytes per header by default), while the description has no such small natural limit: an environment-variable
    of a job can contain a whole file (for example the keystore which signs an app). The description precedes the
    archive, so the runner knows what to run before it receives the archive and can still take the archive as a stream."""

    @staticmethod
    def is_valid_set_of_environment_variables(environment_variables) -> bool:
        """Whether the given (deserialized) value is a set of environment-variables a job can be started with."""
        return isinstance(environment_variables, dict) and all(isinstance(name, str) and isinstance(value, str) and len(name) > 0 and "=" not in name for name, value in environment_variables.items())

    @staticmethod
    @GeneralUtilities.check_arguments
    def serialize_job_description(job_description: JobDescription) -> bytes:
        """Returns the begin of the body of a job-submission: the length of the description followed by the description.
        The repository-archive has to follow it."""
        serialized_description = json.dumps({
            "codeunit_name": job_description.codeunit_name,
            "program": job_description.program,
            "arguments": job_description.arguments,
            "working_directory": job_description.working_directory,
            "result_folder": job_description.result_folder,
            "environment_variables": job_description.environment_variables,
        }).encode("utf-8")
        GeneralUtilities.assert_condition(len(serialized_description) <= maximal_size_of_a_job_description_in_bytes, f"The description of the job is {len(serialized_description)} bytes large, but a task-runner accepts at most {maximal_size_of_a_job_description_in_bytes} bytes.")
        return len(serialized_description).to_bytes(_size_of_the_length_of_the_job_description_in_bytes, "big")+serialized_description

    @staticmethod
    def read_job_description(stream, size_of_the_body_in_bytes: int) -> tuple[JobDescription, int]:
        """Reads the description of a job from the begin of the body of a job-submission. Returns the description and
        the amount of bytes which were read for it; the rest of the body (the repository-archive) is not read.
        Raises an InvalidJobSubmissionError if the body does not begin with a valid description."""
        length_bytes = JobSubmissionFormat.__read(stream, _size_of_the_length_of_the_job_description_in_bytes, size_of_the_body_in_bytes)
        size_of_the_description = int.from_bytes(length_bytes, "big")
        if size_of_the_description > maximal_size_of_a_job_description_in_bytes:
            raise InvalidJobSubmissionError(f"The body states a description of the job of {size_of_the_description} bytes, but at most {maximal_size_of_a_job_description_in_bytes} bytes are accepted.")
        serialized_description = JobSubmissionFormat.__read(stream, size_of_the_description, size_of_the_body_in_bytes-_size_of_the_length_of_the_job_description_in_bytes)
        try:
            description = json.loads(serialized_description.decode("utf-8"))
        except ValueError as exception:
            raise InvalidJobSubmissionError("The description of the job is not a json-document.") from exception
        if not isinstance(description, dict):
            raise InvalidJobSubmissionError("The description of the job is not a json-object.")
        texts = ("codeunit_name", "program", "working_directory", "result_folder")
        invalid_properties = [name for name in texts if not isinstance(description.get(name), str)]
        arguments = description.get("arguments")
        if not (isinstance(arguments, list) and all(isinstance(argument, str) for argument in arguments)):
            invalid_properties.append("arguments")
        if not JobSubmissionFormat.is_valid_set_of_environment_variables(description.get("environment_variables")):
            invalid_properties.append("environment_variables")
        if len(invalid_properties) > 0:
            raise InvalidJobSubmissionError(f"The description of the job does not contain a valid value for {', '.join(invalid_properties)}. Required are the texts {', '.join(texts)}, the list of texts arguments and the json-object environment_variables whose names and values are texts.")
        job_description = JobDescription(description["codeunit_name"], description["program"], arguments, description["working_directory"], description["result_folder"], description["environment_variables"])
        return (job_description, _size_of_the_length_of_the_job_description_in_bytes+size_of_the_description)

    @staticmethod
    def __read(stream, amount_of_bytes: int, amount_of_available_bytes: int) -> bytes:
        if amount_of_bytes > amount_of_available_bytes:
            raise InvalidJobSubmissionError("The body ends before the end of the description of the job.")
        content = stream.read(amount_of_bytes)
        if len(content) != amount_of_bytes:
            raise InvalidJobSubmissionError("The body ends before the end of the description of the job.")
        return content
