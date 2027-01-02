import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from ..ScriptCollection.GeneralUtilities import GeneralUtilities
from ..ScriptCollection.SCLog import LogLevel
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore
from ..ScriptCollection.TFCPS.ReadyToMergeFlag import ReadyToMergeFlag
from ..ScriptCollection.TFCPS.TFCPS_CodeUnit_BuildCodeUnits import TFCPS_CodeUnit_BuildCodeUnits

flag_file_name: str = ".IsReadyToMerge"
information_file_name: str = ".IsReadyToMerge.Information.json"


def set_flag(repository: str, commit_hash: str, target_environment_type: str) -> None:
    """Sets the flag for the given folder at a fixed point in time without running git."""
    GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".ScriptCollection"))
    sc = ScriptCollectionCore()
    now = datetime(2026, 5, 4, 13, 2, 1, tzinfo=timezone(timedelta(hours=2)))
    with patch.object(sc, "git_get_commit_id", return_value=commit_hash), patch.object(GeneralUtilities, "get_now", return_value=now):
        ReadyToMergeFlag(sc, repository).set(target_environment_type)


def ensure_global_gitignore_is_setup(repository: str) -> None:
    """Runs the private build-step which maintains '<repository>/.gitignore'."""
    GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
    build_codeunits = TFCPS_CodeUnit_BuildCodeUnits(repository, LogLevel.Information, "Development", None, True, False, False)
    build_codeunits._TFCPS_CodeUnit_BuildCodeUnits__ensure_global_gitignore_is_setup(repository)  # pylint: disable=protected-access


class ReadyToMergeFlagTests(unittest.TestCase):

    def test_set_creates_the_flag_and_the_information_file(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:

            # act
            set_flag(repository, "0123456789abcdef0123456789abcdef01234567", "QualityCheck")

            # assert
            folder = os.path.join(repository, ".ScriptCollection")
            assert os.path.isfile(os.path.join(folder, flag_file_name))
            assert json.loads(GeneralUtilities.read_text_from_file(os.path.join(folder, information_file_name))) == {
                "MadeReadyToMergeAt": "2026-05-04T13:02:01+02:00",
                "CurrentCommitHash": "0123456789abcdef0123456789abcdef01234567",
                "BuildTargetEnvironmentType": "QualityCheck",
            }

    def test_set_replaces_the_information_of_a_flag_which_is_already_set(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            set_flag(repository, "old", "Development")

            # act
            set_flag(repository, "new", "Productive")

            # assert
            information = json.loads(GeneralUtilities.read_text_from_file(os.path.join(repository, ".ScriptCollection", information_file_name)))
            assert (information["CurrentCommitHash"], information["BuildTargetEnvironmentType"]) == ("new", "Productive")

    def test_remove_removes_the_flag_and_the_information_file(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            set_flag(repository, "0123", "QualityCheck")

            # act
            ReadyToMergeFlag(ScriptCollectionCore(), repository).remove()

            # assert
            assert os.listdir(os.path.join(repository, ".ScriptCollection")) == []

    def test_global_gitignore_contains_the_information_file_but_not_the_flag(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            gitignore_file = os.path.join(repository, ".gitignore")
            GeneralUtilities.write_text_to_file(gitignore_file, "MyEntry")

            # act
            ensure_global_gitignore_is_setup(repository)

            # assert
            assert GeneralUtilities.read_lines_from_file(gitignore_file) == ["MyEntry", "/.notes/", f"/.ScriptCollection/{information_file_name}"]

    def test_global_gitignore_is_not_changed_when_it_is_already_set_up(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            gitignore_file = os.path.join(repository, ".gitignore")
            ensure_global_gitignore_is_setup(repository)
            content = GeneralUtilities.read_binary_from_file(gitignore_file)

            # act
            ensure_global_gitignore_is_setup(repository)

            # assert
            assert GeneralUtilities.read_binary_from_file(gitignore_file) == content
