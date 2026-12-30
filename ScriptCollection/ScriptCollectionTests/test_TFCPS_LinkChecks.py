import os
import tempfile
import unittest
from unittest.mock import patch
from ..ScriptCollection.GeneralUtilities import GeneralUtilities
from ..ScriptCollection.SCLog import LogLevel
from ..ScriptCollection.TFCPS.TFCPS_CodeUnit_BuildCodeUnit import TFCPS_CodeUnit_BuildCodeUnit

codeunit_name: str = "MyCodeUnit"
reference_content_relative_folder: str = os.path.join("Other", "Reference", "ReferenceContent")
codeunit_readme_with_all_links: str = "[Reference](./Other/Reference/ReferenceContent/index.md)\n[Hints](./Other/Reference/ReferenceContent/Hints.md)\n"


def create_file(file: str, content: str = "") -> None:
    """Creates the given file including its folder."""
    GeneralUtilities.ensure_directory_exists(os.path.dirname(file))
    GeneralUtilities.write_text_to_file(file, content)


def create_codeunit(repository: str, repository_readme_content: str, codeunit_readme_content: str) -> str:
    """Creates a minimal codeunit with the given readme-files in the given folder and returns the codeunit-folder.
    The '.git'-folder is sufficient for the constructor, because the link-checks never run a git-command."""
    GeneralUtilities.ensure_directory_exists(os.path.join(repository, ".git"))
    codeunit_folder = os.path.join(repository, codeunit_name)
    create_file(os.path.join(codeunit_folder, f"{codeunit_name}.codeunit.xml"))
    create_file(os.path.join(codeunit_folder, reference_content_relative_folder, "index.md"))
    create_file(os.path.join(codeunit_folder, reference_content_relative_folder, "Hints.md"))
    if repository_readme_content is not None:
        create_file(os.path.join(repository, "ReadMe.md"), repository_readme_content)
    create_file(os.path.join(codeunit_folder, "ReadMe.md"), codeunit_readme_content)
    return codeunit_folder


def get_warnings_of_link_check(codeunit_folder: str, link_check_name: str) -> list[str]:
    """Runs the private link-check with the given name and returns the messages of all logged warnings."""
    build_codeunit = TFCPS_CodeUnit_BuildCodeUnit(codeunit_folder, LogLevel.Information, "Development", None, True, False)
    with patch.object(build_codeunit.sc.log, "log") as log:
        getattr(build_codeunit, f"_TFCPS_CodeUnit_BuildCodeUnit__{link_check_name}")()
    return [call.args[0] for call in log.call_args_list if len(call.args) > 1 and call.args[1] == LogLevel.Warning]


class TFCPSLinkChecksTests(unittest.TestCase):

    def test_check_codeunit_links_logs_no_warning_when_all_documents_are_linked(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            codeunit_folder = create_codeunit(repository, f"[Details](./{codeunit_name}/ReadMe.md)\n", codeunit_readme_with_all_links)

            # act
            warnings = get_warnings_of_link_check(codeunit_folder, "check_codeunit_links")

            # assert
            assert warnings == []

    def test_check_codeunit_links_accepts_links_without_leading_dot_and_with_anchor(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            codeunit_readme = "[Reference](Other/Reference/ReferenceContent/index.md#top)\n[Hints](Other/Reference/ReferenceContent/Hints.md \"Hints\")\n"
            codeunit_folder = create_codeunit(repository, f"[Details]({codeunit_name}/ReadMe.md#usage)\n", codeunit_readme)

            # act
            warnings = get_warnings_of_link_check(codeunit_folder, "check_codeunit_links")

            # assert
            assert warnings == []

    def test_check_codeunit_links_warns_when_repository_readme_does_not_link_codeunit_readme(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            codeunit_folder = create_codeunit(repository, "No links here.\n", codeunit_readme_with_all_links)

            # act
            warnings = get_warnings_of_link_check(codeunit_folder, "check_codeunit_links")

            # assert
            assert len(warnings) == 1
            assert f"./{codeunit_name}/ReadMe.md" in warnings[0]

    def test_check_codeunit_links_does_not_accept_an_absolute_url_as_link(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            repository_readme = f"[Details](https://example.com/Repository/tree/main/{codeunit_name}/ReadMe.md)\n"
            codeunit_folder = create_codeunit(repository, repository_readme, codeunit_readme_with_all_links)

            # act
            warnings = get_warnings_of_link_check(codeunit_folder, "check_codeunit_links")

            # assert
            assert len(warnings) == 1
            assert f"./{codeunit_name}/ReadMe.md" in warnings[0]

    def test_check_codeunit_links_warns_for_each_reference_document_which_codeunit_readme_does_not_link(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            codeunit_folder = create_codeunit(repository, f"[Details](./{codeunit_name}/ReadMe.md)\n", "No links here.\n")

            # act
            warnings = get_warnings_of_link_check(codeunit_folder, "check_codeunit_links")

            # assert
            assert len(warnings) == 2
            assert "./Other/Reference/ReferenceContent/index.md" in warnings[0]
            assert "./Other/Reference/ReferenceContent/Hints.md" in warnings[1]

    def test_check_codeunit_links_warns_when_repository_readme_does_not_exist(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            codeunit_folder = create_codeunit(repository, None, codeunit_readme_with_all_links)

            # act
            warnings = get_warnings_of_link_check(codeunit_folder, "check_codeunit_links")

            # assert
            assert warnings == [f"\"<repository>/ReadMe.md\" does not exist, so it can not link the file \"<repository>/{codeunit_name}/ReadMe.md\"."]

    def test_check_codeunit_links_warns_when_existing_api_toc_is_not_linked(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            codeunit_folder = create_codeunit(repository, f"[Details](./{codeunit_name}/ReadMe.md)\n", codeunit_readme_with_all_links)
            create_file(os.path.join(codeunit_folder, reference_content_relative_folder, "API", "toc.md"))

            # act
            warnings = get_warnings_of_link_check(codeunit_folder, "check_codeunit_links")

            # assert
            assert warnings == [f"\"<repository>/{codeunit_name}/ReadMe.md\" does not link the file \"<repository>/{codeunit_name}/Other/Reference/ReferenceContent/API/toc.md\" (expected link-target: \"./Other/Reference/ReferenceContent/API/toc.md\")."]

    def test_check_codeunit_links_logs_no_warning_when_existing_api_toc_is_linked(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            codeunit_readme = codeunit_readme_with_all_links + "[API](./Other/Reference/ReferenceContent/API/toc.md)\n"
            codeunit_folder = create_codeunit(repository, f"[Details](./{codeunit_name}/ReadMe.md)\n", codeunit_readme)
            create_file(os.path.join(codeunit_folder, reference_content_relative_folder, "API", "toc.md"))

            # act
            warnings = get_warnings_of_link_check(codeunit_folder, "check_codeunit_links")

            # assert
            assert warnings == []

    def test_check_article_links_warns_when_article_is_not_linked_in_index(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            codeunit_folder = create_codeunit(repository, f"[Details](./{codeunit_name}/ReadMe.md)\n", codeunit_readme_with_all_links)
            create_file(os.path.join(codeunit_folder, reference_content_relative_folder, "Articles", "MyArticle.md"))

            # act
            warnings = get_warnings_of_link_check(codeunit_folder, "check_article_links")

            # assert
            assert len(warnings) == 1
            assert "./Articles/MyArticle.md" in warnings[0]

    def test_check_article_links_logs_no_warning_when_article_is_linked_in_index(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as repository:
            codeunit_folder = create_codeunit(repository, f"[Details](./{codeunit_name}/ReadMe.md)\n", codeunit_readme_with_all_links)
            create_file(os.path.join(codeunit_folder, reference_content_relative_folder, "Articles", "MyArticle.md"))
            create_file(os.path.join(codeunit_folder, reference_content_relative_folder, "index.md"), "- [My article](./Articles/MyArticle.md)\n")

            # act
            warnings = get_warnings_of_link_check(codeunit_folder, "check_article_links")

            # assert
            assert warnings == []
