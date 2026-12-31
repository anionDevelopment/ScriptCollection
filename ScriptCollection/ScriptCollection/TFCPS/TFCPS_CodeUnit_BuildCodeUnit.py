import os
import re
from ..GeneralUtilities import GeneralUtilities
from ..ScriptCollectionCore import ScriptCollectionCore
from ..SCLog import LogLevel
from .TFCPS_Tools_General import TFCPS_Tools_General, CommonProjectStructureVersion


class TFCPS_CodeUnit_BuildCodeUnit:

    codeunit_folder: str = None
    repository_folder: str = None
    sc: ScriptCollectionCore = None
    codeunit_name: str = None
    tFCPS_Tools: TFCPS_Tools_General = None
    target_environment_type: str = None
    additionalargumentsfile: str = None
    use_cache: bool = None
    is_pre_merge: bool = None
    fast_lane: bool = None

    def __init__(self, codeunit_folder: str, verbosity: LogLevel, target_environment_type: str, additionalargumentsfile: str, use_cache: bool,is_pre_merge:bool,fast_lane:bool=False):
        self.sc = ScriptCollectionCore()
        self.sc.log.loglevel = verbosity
        self.tFCPS_Tools = TFCPS_Tools_General(self.sc)
        self.tFCPS_Tools.assert_is_codeunit_folder(codeunit_folder)
        self.codeunit_folder = codeunit_folder
        self.codeunit_name = os.path.basename(self.codeunit_folder)
        self.repository_folder =os.path.dirname(codeunit_folder)
        self.sc.assert_is_git_repository(self.repository_folder)
        self.target_environment_type = target_environment_type
        self.additionalargumentsfile = additionalargumentsfile
        self.use_cache = use_cache
        self.is_pre_merge=is_pre_merge
        self.fast_lane=fast_lane
        
    def __check_codeunit_links(self) -> None:
        # Checks that the central documents of the repository and of the codeunit are reachable by links, starting at the readme of the repository.
        repository_readme_file: str = os.path.join(self.repository_folder, "ReadMe.md")
        codeunit_readme_file: str = os.path.join(self.codeunit_folder, "ReadMe.md")
        self.__warn_if_link_does_not_exist(repository_readme_file, f"./{self.codeunit_name}/ReadMe.md")
        self.__warn_if_link_does_not_exist(codeunit_readme_file, "./Other/Reference/ReferenceContent/index.md")
        self.__warn_if_link_does_not_exist(codeunit_readme_file, "./Other/Reference/ReferenceContent/Hints.md")
        api_toc_relative_path: str = "./Other/Reference/ReferenceContent/API/toc.md"
        if os.path.isfile(os.path.join(self.codeunit_folder, api_toc_relative_path)):
            self.__warn_if_link_does_not_exist(codeunit_readme_file, api_toc_relative_path)

    def __warn_if_link_does_not_exist(self, source_file: str, expected_relative_link: str) -> None:
        # Logs a warning if the markdown-file source_file does not contain a relative link to expected_relative_link (relative to the folder of source_file).
        # Notations which point to the same file (for example with or without "./" or with an anchor like "#section") are treated as equal.
        # The warnings state both files starting at the repository-folder, because expected_relative_link alone does not tell to which folder it is relative.
        target_file: str = os.path.abspath(os.path.join(os.path.dirname(source_file), expected_relative_link))
        source_file_for_message: str = self.__get_path_for_message(source_file)
        target_file_for_message: str = self.__get_path_for_message(target_file)
        if not os.path.isfile(source_file):
            self.sc.log.log(f"\"{source_file_for_message}\" does not exist, so it can not link the file \"{target_file_for_message}\".", LogLevel.Warning)
            return
        expected_target_file: str = os.path.normcase(target_file)
        linked_files: list[str] = [os.path.normcase(linked_file) for linked_file in self.__get_relatively_linked_files(source_file)]
        if expected_target_file not in linked_files:
            self.sc.log.log(f"\"{source_file_for_message}\" does not link the file \"{target_file_for_message}\" (expected link-target: \"{expected_relative_link}\").", LogLevel.Warning)

    def __get_path_for_message(self, file: str) -> str:
        # Returns the path of the given file in the notation "<repository>/Folder/File.md", which is independent of the location of the repository (for example inside a build-container).
        return "<repository>/" + os.path.relpath(file, self.repository_folder).replace(os.sep, "/")

    @staticmethod
    def __get_relatively_linked_files(markdown_file: str) -> list[str]:
        # Returns the absolute paths of all files which are linked by relative markdown-links (for example "[text](./Folder/File.md#section)") in the given file.
        # Links with a scheme (for example "https://...") or which only point to an anchor in the same file are ignored.
        content: str = GeneralUtilities.read_text_from_file(markdown_file)
        result: list[str] = []
        for match in re.finditer(r"\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)", content):
            link_target: str = match.group(1).split("#", 1)[0]
            if len(link_target) == 0 or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", link_target) or link_target.startswith("//"):
                continue
            result.append(os.path.abspath(os.path.join(os.path.dirname(markdown_file), link_target)))
        return result

    def __check_article_links(self) -> None:
        reference_content_folder: str = os.path.join(self.codeunit_folder, "Other", "Reference", "ReferenceContent")
        articles_folder: str = os.path.join(reference_content_folder, "Articles")
        if not os.path.isdir(articles_folder):
            return
        index_file: str = os.path.join(reference_content_folder, "index.md")
        GeneralUtilities.assert_file_exists(index_file)
        for article_file in sorted(os.listdir(articles_folder)):
            if article_file.lower().endswith(".md") and os.path.isfile(os.path.join(articles_folder, article_file)):
                self.__warn_if_link_does_not_exist(index_file, f"./Articles/{article_file}")
    
    @GeneralUtilities.check_arguments
    def build_codeunit(self) -> None:
        codeunit_file: str = str(os.path.join(self.codeunit_folder, f"{self.codeunit_name}.codeunit.xml"))

        if not self.tFCPS_Tools.codeunit_is_enabled(codeunit_file):
            self.sc.log.log(f"Codeunit {self.codeunit_name} is disabled.", LogLevel.Warning)
            return

        self.sc.log.log(f"Build codeunit {self.codeunit_name}...")

        GeneralUtilities.ensure_folder_exists_and_is_empty(self.codeunit_folder+"/Other/Artifacts")

        arguments: str = f"--targetenvironmenttype {self.target_environment_type} --verbosity {int(self.sc.log.loglevel)}"
        if self.additionalargumentsfile is not None:
            arguments=arguments+f" --additionalargumentsfile {self.additionalargumentsfile}"
        if not self.use_cache:
            arguments = f"{arguments} --nocache"

        if self.is_pre_merge:
            arguments = f"{arguments} --ispremerge"

        self.sc.log.log("Do common tasks...")
        self.sc.run_program(GeneralUtilities.get_python_executable(), f"CommonTasks.py {arguments}", os.path.join(self.codeunit_folder, "Other"), print_live_output=self.sc.log.loglevel==LogLevel.Debug)
        self.verify_artifact_exists(self.codeunit_folder, dict[str, bool]({"License": True}))

        self.sc.log.log("Build...")
        self.sc.run_program(GeneralUtilities.get_python_executable(), f"Build.py {arguments}", os.path.join(self.codeunit_folder, "Other", "Build"), print_live_output=self.sc.log.loglevel==LogLevel.Debug)
        artifacts = {"BuildResult_.+": True, "BOM": False, "SourceCode":  self.tFCPS_Tools.codeunit_has_testable_sourcecode(codeunit_file)}
        self.verify_artifact_exists(self.codeunit_folder, dict[str, bool](artifacts))

        if self.tFCPS_Tools.codeunit_has_testable_sourcecode(codeunit_file) and not self.fast_lane:
            self.sc.log.log("Run testcases...")
            self.sc.run_program(GeneralUtilities.get_python_executable(), f"RunTestcases.py {arguments}", os.path.join(self.codeunit_folder, "Other", "QualityCheck"), print_live_output=self.sc.log.loglevel==LogLevel.Debug)
            self.verify_artifact_exists(self.codeunit_folder, dict[str, bool]({"TestCoverage": True, "TestCoverageReport": False}))

        self.sc.log.log("Check for linting-issues...")
        linting_result = self.sc.run_program(GeneralUtilities.get_python_executable(), f"Linting.py {arguments}", os.path.join(self.codeunit_folder, "Other", "QualityCheck"), print_live_output=self.sc.log.loglevel==LogLevel.Quiet, throw_exception_if_exitcode_is_not_zero=False)
        if linting_result[0] != 0:
            self.sc.log.log("Linting-issues were found.", LogLevel.Warning)
            for line in GeneralUtilities.string_to_lines(linting_result[1]):
                self.sc.log.log(line, LogLevel.Warning)
            for line in GeneralUtilities.string_to_lines(linting_result[2]):
                self.sc.log.log(line, LogLevel.Warning)

        self.sc.log.log("Generate reference...")
        try:
            self.sc.run_program(GeneralUtilities.get_python_executable(), "GenerateReference.py", os.path.join(self.codeunit_folder, "Other", "Reference"), print_live_output=self.sc.log.loglevel==LogLevel.Debug)
        except Exception as e:
            self.sc.log.log_exception(f"Generating reference failed with the following error",e, LogLevel.Warning)
        self.verify_artifact_exists(self.codeunit_folder, dict[str, bool]({"Reference": True}))

        # The link-checks run after the reference-generation, because it generates files which are checked (for example "API/toc.md").
        self.__check_codeunit_links()
        self.__check_article_links()

        if os.path.isfile(os.path.join(self.codeunit_folder, "Other", "OnBuildingFinished.py")):
            self.sc.log.log('Finalize building codeunits...')
            self.sc.run_program(GeneralUtilities.get_python_executable(), f"OnBuildingFinished.py {arguments}", os.path.join(self.codeunit_folder, "Other"), print_live_output=self.sc.log.loglevel==LogLevel.Debug)

        codeunit_version = self.tFCPS_Tools.get_version_of_codeunit(codeunit_file)
        
        # Generate diff-report
        self.tFCPS_Tools.generate_diff_report(self.repository_folder, self.codeunit_name, codeunit_version)

        artifacts_folder = os.path.join(self.codeunit_folder, "Other", "Artifacts")
        artifactsinformation_file = os.path.join(artifacts_folder, f"{self.codeunit_name}.artifactsinformation.xml")
        GeneralUtilities.ensure_file_exists(artifactsinformation_file)
        artifacts_list = []
        for artifact_folder in GeneralUtilities.get_direct_folders_of_folder(artifacts_folder):
            artifact_name = os.path.basename(artifact_folder)
            artifacts_list.append(f"        <cps:artifact>{artifact_name}<cps:artifact>")
        artifacts = '\n'.join(artifacts_list)
        moment = GeneralUtilities.datetime_to_string(GeneralUtilities.get_now())
        commit_id = self.sc.git_get_commit_id(self.repository_folder)  # the actual commit-id (not the branch-name) which was checked-out while building this codeunit
        # TODO implement usage of reference_latest_version_of_xsd_when_generating_xml
        GeneralUtilities.write_text_to_file(artifactsinformation_file, f"""<?xml version="1.0" encoding="UTF-8" ?>
<cps:artifactsinformation xmlns:cps="{TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)}" artifactsinformationspecificationversion="1.0.0"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="{TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)} {TFCPS_Tools_General.get_common_project_structure_xsd_base_url(CommonProjectStructureVersion)}/artifactsinformation.xsd">
    <cps:name>{self.codeunit_name}</cps:name>
    <cps:version>{codeunit_version}</cps:version>
    <cps:timestamp>{moment}</cps:timestamp>
    <cps:targetenvironmenttype>{self.target_environment_type}</cps:targetenvironmenttype>
    <cps:commitid>{commit_id}</cps:commitid>
    <cps:artifacts>
{artifacts}
    </cps:artifacts>
</cps:artifactsinformation>""")
        # TODO validate artifactsinformation_file against xsd
        if self.sc.log.loglevel == LogLevel.Debug:
            artifacts_folder_size_bytes = sum(os.path.getsize(os.path.join(dirpath, f))
                                              for dirpath, _, filenames in os.walk(artifacts_folder)
                                              for f in filenames)
            size_value: float = float(artifacts_folder_size_bytes)
            size_unit: str = "B"
            for candidate_unit in ("KB", "MB", "GB", "TB"):
                if size_value < 1024:
                    break
                size_value /= 1024
                size_unit = candidate_unit
            self.sc.log.log(f"Size of artifacts-folder of codeunit {self.codeunit_name}: {size_value:.2f} {size_unit}", LogLevel.Debug)
        self.sc.log.log(f"Finished building codeunit {self.codeunit_name} without errors.")


    @GeneralUtilities.check_arguments
    def verify_artifact_exists(self, codeunit_folder: str, artifact_name_regexes: dict[str, bool]) -> None:
        codeunit_name: str = os.path.basename(codeunit_folder)
        artifacts_folder = os.path.join(codeunit_folder, "Other/Artifacts")
        existing_artifacts = [os.path.basename(x) for x in GeneralUtilities.get_direct_folders_of_folder(artifacts_folder)]
        for artifact_name_regex, required in artifact_name_regexes.items():
            artifact_exists = False
            for existing_artifact in existing_artifacts:
                pattern = re.compile(artifact_name_regex)
                if pattern.match(existing_artifact):
                    artifact_exists = True
            if not artifact_exists:
                message = f"Codeunit {codeunit_name} does not contain an artifact which matches the name '{artifact_name_regex}'."
                if required:
                    raise ValueError(message)
                else:
                    self.sc.log.log(message, LogLevel.Warning)

    @GeneralUtilities.check_arguments
    def update_dependencies(self) -> None:
        self.sc.log.log("Update dependencies for codeunit...")
        self.sc.run_program(GeneralUtilities.get_python_executable(), "UpdateDependencies.py", os.path.join(self.codeunit_folder, "Other"),print_live_output=True)
