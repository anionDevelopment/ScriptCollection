import json
import os
from ..GeneralUtilities import GeneralUtilities
from ..ScriptCollectionCore import ScriptCollectionCore


class ReadyToMergeFlag:
    """Manages the file "<repository>/.ScriptCollection/.IsReadyToMerge", which marks a branch as ready to merge, and the file
    "<repository>/.ScriptCollection/.IsReadyToMerge.Information.json" beside it, which states when and for what the flag was set.
    The information-file is supposed to be git-ignored (see information_file_gitignore_entry), because its content is different after every build."""

    __relative_flag_file: str = ".ScriptCollection/.IsReadyToMerge"
    information_file_gitignore_entry: str = f"/{__relative_flag_file}.Information.json"

    __sc: ScriptCollectionCore = None
    __repository: str = None
    __flag_file: str = None
    __information_file: str = None

    def __init__(self, sc: ScriptCollectionCore, repository: str):
        self.__sc = sc
        self.__repository = repository
        self.__flag_file = os.path.join(repository, self.__relative_flag_file)
        self.__information_file = f"{self.__flag_file}.Information.json"

    @GeneralUtilities.check_arguments
    def set(self, target_environment_type: str) -> None:
        """Creates the flag and writes its information-file. If the flag is already set, the information is replaced by the current one.
        The stated commit is the checked out one, so changes which are not committed yet are not represented by it."""
        information: dict[str, str] = {
            "MadeReadyToMergeAt": GeneralUtilities.datetime_to_string_for_logfile_entry(GeneralUtilities.get_now(), False),
            "CurrentCommitHash": self.__sc.git_get_commit_id(self.__repository),
            "BuildTargetEnvironmentType": target_environment_type,
        }
        GeneralUtilities.write_text_to_file(self.__information_file, json.dumps(information, indent=2) + "\n")
        GeneralUtilities.ensure_file_exists(self.__flag_file)

    @GeneralUtilities.check_arguments
    def remove(self) -> None:
        """Removes the flag and its information-file if they exist."""
        GeneralUtilities.ensure_file_does_not_exist(self.__flag_file)
        GeneralUtilities.ensure_file_does_not_exist(self.__information_file)
