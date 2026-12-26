from datetime import datetime,timezone
from graphlib import TopologicalSorter
import math
import os
from pathlib import Path
import shutil
import zipfile
import tarfile
import time
import re
import sys
import platform
import json
import uuid
import urllib.request
import xml.etree.ElementTree as ET
from packaging import version
import requests
import yaml
from lxml import etree
from ..GeneralUtilities import GeneralUtilities,Platform,VersionEchelon
from ..ScriptCollectionCore import ScriptCollectionCore,VSCodeWorkspaceShellTask
from ..SCLog import  LogLevel
from ..OCIImages.AbstractImageHandler import AbstractImageHandler
from ..OCIImages.OCIImageManager import OCIImageManager
from .PackageSource import PackageSource
from .NpmDependencies import NpmDependencies
from .PlantUMLRenderer import PlantUMLRenderer
from .TFCPS_ProjectLinting import TFCPS_ProjectLinting

# Central definition of the common-project-structure-version. This is the single place which has to be updated to bump the
# whole repository (and all common-project-structure-files which are generated or validated by ScriptCollection) to a new
# common-project-structure-version. Both the namespace and the xsd-base-url are derived from this version (see
# TFCPS_Tools_General.get_common_project_structure_namespace and TFCPS_Tools_General.get_common_project_structure_xsd_base_url).
CommonProjectStructureVersion: str = "3.0.4"
SupportedCommonProjectStructureVersions: list[str] = ["3.0.4"]

class TFCPS_Tools_General:

    __sc:ScriptCollectionCore=None
    oci_image_manager:OCIImageManager=None
    # Relative path (inside the source-repository and inside the ScriptCollection.Resources-package) of the
    # file that pins the OpenAPIGenerator-version used as default when no repository-specific version is given.
    __openapigenerator_version_resource_relative_path:str="Dependencies/OpenAPIGenerator/Version.txt"
    # Relative path (in the source-repository and in the ScriptCollection.Resources-package) of the file that pins the
    # default Eclipse-Temurin-JRE-version used by ensure_jre_is_available/download_jre when a repository does not pin its
    # own version in '<repo>/Other/Resources/Dependencies/JRE/Version.txt'. The file contains a build like "21.0.6+7".
    __jre_version_resource_relative_path:str="Dependencies/JRE/Version.txt"

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_common_project_structure_namespace(common_project_structure_version: str) -> str:
        return f"https://projects.aniondev.de/PublicProjects/Common/ProjectTemplates/-/tree/v{common_project_structure_version}/Conventions/RepositoryStructure/CommonProjectStructure"

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_common_project_structure_xsd_base_url(common_project_structure_version: str) -> str:
        return f"https://projects.aniondev.de/PublicProjects/Common/ProjectTemplates/-/raw/v{common_project_structure_version}/Conventions/RepositoryStructure/CommonProjectStructure"

    def __init__(self,sc:ScriptCollectionCore):
        self.__sc=sc
        self.oci_image_manager=OCIImageManager(self.__sc)


    @GeneralUtilities.check_arguments
    def codeunit_is_enabled(self, codeunit_file: str) -> bool:
        root: etree._ElementTree = self.__parse_codeunit_file(codeunit_file)
        enabled_values = root.xpath('//cps:codeunit/@enabled', namespaces={'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)})
        if len(enabled_values) == 0:
            raise ValueError(f"The codeunit-file '{codeunit_file}' does not define the attribute 'enabled'.")
        return GeneralUtilities.string_to_boolean(str(enabled_values[0]))

    def __parse_codeunit_file(self, codeunit_file: str) -> etree._ElementTree:
        """Parses the given codeunit-file and ensures that it uses a supported codeunit-specification-version.
        The namespace of a codeunit-file contains the codeunit-specification-version, so the content of a codeunit-file which uses
        another version can not be found by the queries which read it. Without this check such a file would not be reported as
        unsupported but would cause misleading consequential errors or would silently be read as if its elements did not exist."""
        root: etree._ElementTree = etree.parse(codeunit_file)
        root_element = root.getroot()
        actual_namespace = etree.QName(root_element).namespace
        supported_namespaces = [TFCPS_Tools_General.get_common_project_structure_namespace(version) for version in SupportedCommonProjectStructureVersions]
        if actual_namespace not in supported_namespaces:
            actual_version = root_element.get("codeunitspecificationversion")
            raise ValueError(f"The codeunit-file '{codeunit_file}' uses the codeunit-specification-version '{actual_version}' (namespace '{actual_namespace}'), but this version of ScriptCollection only supports the codeunit-specification-versions {SupportedCommonProjectStructureVersions} (namespaces {supported_namespaces}).")
        return root

    @GeneralUtilities.check_arguments
    def ensure_cyclonedxcli_is_available(self,enforce_update:bool) -> str:
        local_resource_name="CycloneDXCLI"
        self.ensure_file_from_github_assets_is_available_with_retry("CycloneDX",  "cyclonedx-cli", local_resource_name,"cyclonedx-linux-arm64",lambda latest_version: "cyclonedx-linux-arm64",enforce_update=enforce_update)
        self.ensure_file_from_github_assets_is_available_with_retry("CycloneDX",  "cyclonedx-cli", local_resource_name,"cyclonedx-linux-x64",lambda latest_version: "cyclonedx-linux-x64",enforce_update=enforce_update)
        self.ensure_file_from_github_assets_is_available_with_retry("CycloneDX",  "cyclonedx-cli", local_resource_name,"cyclonedx-osx-arm64",lambda latest_version: "cyclonedx-osx-arm64",enforce_update=enforce_update)
        self.ensure_file_from_github_assets_is_available_with_retry("CycloneDX",  "cyclonedx-cli", local_resource_name,"cyclonedx-osx-x64",lambda latest_version: "cyclonedx-osx-x64",enforce_update=enforce_update)
        self.ensure_file_from_github_assets_is_available_with_retry("CycloneDX",  "cyclonedx-cli", local_resource_name,"cyclonedx-win-arm64.exe",lambda latest_version: "cyclonedx-win-arm64.exe",enforce_update=enforce_update)
        self.ensure_file_from_github_assets_is_available_with_retry("CycloneDX",  "cyclonedx-cli", local_resource_name, "cyclonedx-win-x64.exe",lambda latest_version: "cyclonedx-win-x64.exe",enforce_update=enforce_update)
        
        resource_folder =os.path.join( self.__sc.get_global_cache_folder(),"Tools",local_resource_name)

        is_x64:bool=GeneralUtilities.current_system_is_x64()
        is_arm:bool=GeneralUtilities.current_system_is_arm64()
        if GeneralUtilities.current_system_is_windows():
            if is_x64:
                return os.path.join(resource_folder, "cyclonedx-win-x64.exe")            
            elif is_arm:
                return os.path.join(resource_folder, "cyclonedx-win-arm64.exe")
            else:
                raise ValueError("Unsupported architecture for cyclonedx-cli on windows.")
        elif GeneralUtilities.current_system_is_linux():
            if is_x64:
                return os.path.join(resource_folder, "cyclonedx-linux-x64")
            elif is_arm:
                return os.path.join(resource_folder, "cyclonedx-linux-arm64")
            else:
                raise ValueError("Unsupported architecture for cyclonedx-cli on linux.")
        elif GeneralUtilities.current_system_is_macos():
            if is_x64:
                return os.path.join(resource_folder, "cyclonedx-osx-x64")
            elif is_arm:
                return os.path.join(resource_folder, "cyclonedx-osx-arm64")
            else:
                raise ValueError("Unsupported architecture for cyclonedx-cli on macos.")
        else:
            raise ValueError("Unsupported operating system for cyclonedx-cli.")

    @GeneralUtilities.check_arguments
    def download_all_cacheable_tools(self, enforce_update: bool = False, verbose: bool = False) -> None:
        """Downloads all tools that are stored in the global ScriptCollection-cache.
        Running this (for example in a build-image) lets repeated pipeline-runs avoid
        rate-limits and run faster, because the tools are already present when a later
        ensure_*_is_available-call needs them. The tools are downloaded for all platforms for which they are provided,
        so the warmed cache can be reused independent of the executing platform. The exception is the JRE, which is only
        downloaded for the executing platform (see ensure_jre_is_available).
        When verbose is set, the loglevel is set to debug so the per-tool log-output becomes visible."""
        if verbose:
            self.__sc.log.loglevel = LogLevel.Debug
        self.download_cyclonedx(enforce_update)
        self.download_jre(enforce_update)
        self.download_mediamtx(enforce_update)
        self.download_trufflehog(enforce_update)
        self.download_openapigenerator(enforce_update)
        self.download_androidappbundletool(enforce_update)
        self.download_grylibrary(enforce_update)

    @GeneralUtilities.check_arguments
    def download_cyclonedx(self, enforce_update: bool = False) -> None:
        self.__sc.log.log("Download cacheable tool \"CycloneDX-CLI\" into global cache...", LogLevel.Debug)
        self.ensure_cyclonedxcli_is_available(enforce_update)

    @GeneralUtilities.check_arguments
    def download_jre(self, enforce_update: bool = False) -> None:
        self.__sc.log.log("Download cacheable tool \"JRE\" into global cache...", LogLevel.Debug)
        # No repository-context is available when warming the global cache (e.g. scdownloadcacheabletools in a
        # build-image), so download the default version pinned by the ScriptCollection-package. Actual builds
        # pass the version pinned in their own '<repo>/Other/Resources/Dependencies/JRE/Version.txt'. This is
        # independent of the PlantUML-diagram-rendering (see PlantUMLRenderer), which brings its own java in the
        # image it runs in.
        self.ensure_jre_is_available(enforce_update)

    @GeneralUtilities.check_arguments
    def download_mediamtx(self, enforce_update: bool = False) -> None:
        self.__sc.log.log("Download cacheable tool \"MediaMTX\" into global cache...", LogLevel.Debug)
        for architecture in [Platform.Windows_AMD64, Platform.Linux_AMD64, Platform.Linux_ARM64, Platform.MacOS_ARM64]:
            self.__ensure_mediamtx_archive_in_global_cache(architecture, enforce_update)

    @GeneralUtilities.check_arguments
    def download_trufflehog(self, enforce_update: bool = False) -> None:
        self.__sc.log.log("Download cacheable tool \"TruffleHog\" into global cache...", LogLevel.Debug)
        self.ensure_trufflehog_is_available(enforce_update)

    @GeneralUtilities.check_arguments
    def download_openapigenerator(self, enforce_update: bool = False) -> None:
        self.__sc.log.log("Download cacheable tool \"OpenAPIGenerator\" into global cache...", LogLevel.Debug)
        self.ensure_openapigenerator_is_available(not enforce_update)

    @GeneralUtilities.check_arguments
    def download_androidappbundletool(self, enforce_update: bool = False) -> None:
        self.__sc.log.log("Download cacheable tool \"AndroidAppBundleTool\" into global cache...", LogLevel.Debug)
        # target_folder is not used by ensure_androidappbundletool_is_available (the jar is
        # always stored in the global cache); pass the cache folder as a harmless value.
        self.ensure_androidappbundletool_is_available(self.__sc.get_global_cache_folder(), enforce_update)

    @GeneralUtilities.check_arguments
    def download_grylibrary(self, enforce_update: bool = False) -> None:
        self.__sc.log.log("Download cacheable tool \"GRYLibrary\" into global cache...", LogLevel.Debug)
        self.ensure_grylibrary_is_available(enforce_update)

    @GeneralUtilities.check_arguments
    def ensure_file_from_github_assets_is_available_with_retry(self, githubuser: str, githubprojectname: str, local_resource_name: str, local_filename: str, get_filename_on_github, amount_of_attempts: int = 5,enforce_update:bool=False,pinned_version:str=None) -> str:
        return GeneralUtilities.retry_action(lambda: self.ensure_file_from_github_assets_is_available(githubuser, githubprojectname, local_resource_name, local_filename, get_filename_on_github,enforce_update,pinned_version), amount_of_attempts)

    @GeneralUtilities.check_arguments
    def ensure_file_from_github_assets_is_available(self,githubuser: str, githubprojectname: str, local_resource_name: str, local_filename: str, get_filename_on_github,enforce_update:bool,pinned_version:str=None) -> str:
        #TODO use or remove target_folder-parameter
        resource_folder = os.path.join(self.__sc.get_global_cache_folder(), "Tools", local_resource_name)
        file = f"{resource_folder}/{local_filename}"
        version_file = os.path.join(resource_folder, "Version.txt")
        cached_version: str = None
        if os.path.isfile(version_file):
            cached_version = GeneralUtilities.read_text_from_file(version_file).strip()
        file_exists = os.path.isfile(file)
        # If a specific version is requested but the cache holds a different one, drop the cache entirely.
        if pinned_version is not None and cached_version is not None and cached_version != pinned_version:
            self.__sc.log.log(f"Cached version of '{local_resource_name}' is '{cached_version}' but pinned version is '{pinned_version}'. Removing cache and re-downloading.", LogLevel.Information)
            GeneralUtilities.ensure_directory_does_not_exist(resource_folder)
            file_exists = False
            cached_version = None
        if enforce_update:
            GeneralUtilities.ensure_directory_does_not_exist(resource_folder)
            file_exists = False
            cached_version = None
        if not file_exists:
            self.__sc.log.log(f"Download Asset \"{githubuser}/{githubprojectname}: {local_resource_name}\" from GitHub to global cache...", LogLevel.Information)
            # Only ensure the folder exists; do NOT empty it. Several assets (e.g. the
            # linux/windows x64/arm64 variants of cyclonedx-cli) share one resource folder
            # and are downloaded one after another, so emptying here would delete the
            # siblings downloaded by previous calls and leave only the last one.
            GeneralUtilities.ensure_directory_exists(resource_folder)
            headers = { 'User-Agent': 'Mozilla/5.0'}
            self.__add_github_api_key_if_available(headers)
            if pinned_version is not None:
                version_to_download = pinned_version
                self.__sc.log.log(f"Using pinned version '{version_to_download}' for {local_resource_name}.", LogLevel.Debug)
            else:
                version_to_download = self.get_tag_of_latest_github_release(githubuser, githubprojectname)
            filename_on_github = get_filename_on_github(version_to_download)
            link = f"https://github.com/{githubuser}/{githubprojectname}/releases/download/{version_to_download}/{filename_on_github}"
            time.sleep(2)
            with requests.get(link, headers=headers, stream=True, allow_redirects=True,  timeout=(5, 600)) as r:
                r.raise_for_status()
                total_size = int(r.headers.get("Content-Length", 0))
                downloaded = 0
                with open(file, "wb") as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        f.write(chunk)
                        show_progress: bool = False
                        if show_progress:
                            downloaded += len(chunk)
                            if total_size:
                                percent = downloaded / total_size * 100
                                sys.stdout.write(f"\rDownload: {percent:.2f}%")
                                sys.stdout.flush()
            self.__sc.log.log(f"Downloaded \"{link}\".", LogLevel.Debug)
            if not GeneralUtilities.current_system_is_windows():
                # Downloaded binaries (e.g. cyclonedx-linux-x64) are written without the
                # executable bit; make them runnable so they can be executed directly.
                os.chmod(file, 0o755)
            # Record the requested version state: the pinned tag if one was given, otherwise the literal "latest".
            recorded_version = pinned_version if pinned_version is not None else "latest"
            GeneralUtilities.write_text_to_file(version_file, recorded_version)
        GeneralUtilities.assert_file_exists(file)
        return file

    @GeneralUtilities.check_arguments
    def get_tag_of_latest_github_release(self, githubuser: str, githubprojectname: str) -> str:
        """Returns the tag-name (for example "v1.2.3") of the latest release of the given GitHub-repository."""
        headers = { 'User-Agent': 'Mozilla/5.0'}
        self.__add_github_api_key_if_available(headers)
        url = f"https://api.github.com/repos/{githubuser}/{githubprojectname}/releases/latest"
        self.__sc.log.log(f"Download \"{url}\"...", LogLevel.Debug)
        time.sleep(2)
        response = requests.get(url, headers=headers, allow_redirects=True, timeout=(10, 10))
        response.raise_for_status()
        response_json=response.json()
        return response_json["tag_name"]

    def __add_github_api_key_if_available(self, headers: dict):
        # Trailing newlines/whitespace in either the env var or the token-file
        # would silently corrupt the Authorization header and make GitHub treat
        # the request as anonymous (60/h rate limit), so strip in both paths.
        token = os.getenv("GITHUB_TOKEN")
        if token is not None:
            token = token.strip()
        if not token:
            user_folder = str(Path.home())
            github_token_file: str = str(os.path.join(user_folder, ".github", "token.txt"))
            if os.path.isfile(github_token_file):
                token = GeneralUtilities.read_text_from_file(github_token_file).strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    
    @GeneralUtilities.check_arguments
    def is_codeunit_folder(self, codeunit_folder: str) -> bool:
        repo_folder = GeneralUtilities.resolve_relative_path("..", codeunit_folder)
        if not self.__sc.is_git_repository(repo_folder):
            return False
        codeunit_name = os.path.basename(codeunit_folder)
        codeunit_file: str = os.path.join(codeunit_folder, f"{codeunit_name}.codeunit.xml")
        if not os.path.isfile(codeunit_file):
            return False
        return True

    @GeneralUtilities.check_arguments
    def assert_is_codeunit_folder(self, codeunit_folder: str) -> str:
        repo_folder = GeneralUtilities.resolve_relative_path("..", codeunit_folder)
        if not self.__sc.is_git_repository(repo_folder):
            raise ValueError(f"'{codeunit_folder}' can not be a valid codeunit-folder because '{repo_folder}' is not a git-repository.")
        codeunit_name = os.path.basename(codeunit_folder)
        codeunit_file: str = os.path.join(codeunit_folder, f"{codeunit_name}.codeunit.xml")
        if not os.path.isfile(codeunit_file):
            raise ValueError(f"'{codeunit_folder}' is no codeunit-folder because '{codeunit_file}' does not exist.")

    @GeneralUtilities.check_arguments
    def get_codeunits(self, repository_folder: str, ignore_disabled_codeunits: bool = True) -> list[str]:
        codeunits_with_dependent_codeunits: dict[str, set[str]] = dict[str, set[str]]()
        subfolders = GeneralUtilities.get_direct_folders_of_folder(repository_folder)
        for subfolder in subfolders:
            codeunit_name: str = os.path.basename(subfolder)
            codeunit_file = os.path.join(subfolder, f"{codeunit_name}.codeunit.xml")
            if os.path.exists(codeunit_file):
                if ignore_disabled_codeunits and not self.codeunit_is_enabled(codeunit_file):
                    continue
                codeunits_with_dependent_codeunits[codeunit_name] = self.get_dependent_code_units(codeunit_file)
        sorted_codeunits = self._internal_get_sorted_codeunits_by_dict(codeunits_with_dependent_codeunits)
        #TODO show warning somehow for enabled codeunits which depend on ignored codeunits
        return sorted_codeunits

    @GeneralUtilities.check_arguments
    def get_artifact_folders_which_a_codeunit_does_not_use(self, repository_folder: str, codeunit_name: str) -> list[str]:
        """Returns the folders of the repository which contain build-artifacts the given codeunit never reads while it
        is built:

        - "<repository>/Other/Resources/Artifacts", which contains the artifacts of the whole product. It is written
          after all codeunits were built, so no build-step of a codeunit reads it.
        - "<other codeunit>/Other/Artifacts" of every other codeunit of the repository (the disabled ones included). A
          codeunit is only allowed to use another codeunit through its own "Other/Resources/DependentCodeUnits"-folder
          and never through the artifacts-folder of that other codeunit.

        The artifacts-folder of the given codeunit itself is not part of the result, because the build-steps of a
        codeunit write into it and read from it.
        A folder is part of the result independently of whether it exists (yet)."""
        result: list[str] = [os.path.join(repository_folder, "Other", "Resources", "Artifacts")]
        for other_codeunit_name in self.get_codeunits(repository_folder, False):
            if other_codeunit_name != codeunit_name:
                result.append(os.path.join(repository_folder, other_codeunit_name, "Other", "Artifacts"))
        return result

    @GeneralUtilities.check_arguments
    def update_visual_regression_baselines_of_all_codeunits(self, repository_folder: str) -> None:
        """Updates the visual-regression-baseline-images of every codeunit of the repository which has them.

        For each codeunit the script "Other/QualityCheck/UpdateVisualRegressionBaselines.py" is run (in that folder)
        if it exists; a codeunit which does not have that script (because it has no visual-regression-tests) is
        skipped. This lets a repository update the baselines of all of its codeunits with a single call, without
        having to list the codeunits anywhere."""
        codeunits: list[str] = self.get_codeunits(repository_folder)
        for codeunit_name in codeunits:
            script_folder: str = os.path.join(repository_folder, codeunit_name, "Other", "QualityCheck")
            script_file: str = os.path.join(script_folder, "UpdateVisualRegressionBaselines.py")
            if os.path.isfile(script_file):
                self.__sc.log.log(f"Update visual-regression-baselines of codeunit {codeunit_name}...")
                self.__sc.run_program(GeneralUtilities.get_python_executable(), "UpdateVisualRegressionBaselines.py", script_folder, print_live_output=True)
            else:
                self.__sc.log.log(f"Codeunit {codeunit_name} has no visual-regression-baselines to update.", LogLevel.Debug)

    @GeneralUtilities.check_arguments
    def assert_is_repository_with_codeunits(self, repository_folder: str) -> None:
        """Raises an error if the given folder is not a repository which implements the common project structure.
        Such a repository is recognized by the file "<repository>/.ScriptCollection/ProductInformation.xml"."""
        product_information_file: str = os.path.join(repository_folder, ".ScriptCollection", "ProductInformation.xml")
        if not os.path.isfile(product_information_file):
            raise ValueError(f"'{repository_folder}' is no repository with codeunits because '{product_information_file}' does not exist.")

    @GeneralUtilities.check_arguments
    def run_linting_of_all_codeunits(self, repository_folder: str) -> list[str]:
        """Runs the linting of every codeunit of the repository.

        For each codeunit the script "Other/QualityCheck/Linting.py" is run (in that folder) if it exists; a codeunit
        which does not have that script is skipped. The linting of all codeunits is run even if the linting of a
        codeunit fails. Afterwards the project-linting (see TFCPS_ProjectLinting) is done.
        Returns the names of the codeunits whose linting reported issues."""
        self.assert_is_repository_with_codeunits(repository_folder)
        codeunits_with_linting_issues: list[str] = []
        for codeunit_name in self.get_codeunits(repository_folder):
            script_folder: str = os.path.join(repository_folder, codeunit_name, "Other", "QualityCheck")
            script_file: str = os.path.join(script_folder, "Linting.py")
            if os.path.isfile(script_file):
                self.__sc.log.log(f"Run linting of codeunit {codeunit_name}...")
                exit_code: int = self.__sc.run_program(GeneralUtilities.get_python_executable(), f"Linting.py --verbosity {int(self.__sc.log.loglevel)}", script_folder, print_live_output=True, throw_exception_if_exitcode_is_not_zero=False)[0]
                if exit_code != 0:
                    self.__sc.log.log(f"Linting of codeunit {codeunit_name} reported issues (exit-code {exit_code}).", LogLevel.Warning)
                    codeunits_with_linting_issues.append(codeunit_name)
            else:
                self.__sc.log.log(f"Codeunit {codeunit_name} has no linting-script.", LogLevel.Debug)
        TFCPS_ProjectLinting(self.__sc).do_project_linting(repository_folder)
        return codeunits_with_linting_issues

    @GeneralUtilities.check_arguments
    def repository_has_codeunits(self, repository: str, ignore_disabled_codeunits: bool = True) -> bool:
        return 0<len(self.get_codeunits(repository, ignore_disabled_codeunits))

    @GeneralUtilities.check_arguments
    def get_dependent_code_units(self, codeunit_file: str) -> list[str]:
        root: etree._ElementTree = self.__parse_codeunit_file(codeunit_file)
        result = set(root.xpath('//cps:dependentcodeunit/text()', namespaces={'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)}))
        result = sorted(result)
        return result

    @GeneralUtilities.check_arguments
    def _internal_get_sorted_codeunits_by_dict(self, codeunits: dict[str, set[str]]) -> list[str]:
        sorted_codeunits = {
            node: sorted(codeunits[node])
            for node in sorted(codeunits)
        }

        ts = TopologicalSorter()
        for node, deps in sorted_codeunits.items():
            ts.add(node, *deps)

        result_typed = list(ts.static_order())
        result = [str(item) for item in result_typed]
        return result

    @GeneralUtilities.check_arguments
    def get_unsupported_versions(self, repository_folder: str, moment: datetime) -> list[tuple[str, datetime, datetime]]:
        self.__sc.assert_is_git_repository(repository_folder)
        result: list[tuple[str, datetime, datetime]] = list[tuple[str, datetime, datetime]]()
        for entry in self.get_versions(repository_folder):
            if not (entry[1] <= moment and moment <= entry[2]):
                result.append(entry)
        return result


    @GeneralUtilities.check_arguments
    def get_versions(self, repository_folder: str) -> list[tuple[str, datetime, datetime]]:
        self.__sc.assert_is_git_repository(repository_folder)
        folder = os.path.join(repository_folder, "Other", "Resources", "Support")
        file = os.path.join(folder, "InformationAboutSupportedVersions.csv")
        result: list[(str, datetime, datetime)] = list[(str, datetime, datetime)]()
        if not os.path.isfile(file):
            return result
        entries = GeneralUtilities.read_csv_file(file, True)
        for entry in entries:
            d1 = GeneralUtilities.string_to_datetime(entry[1])
            if d1.tzinfo is None: 
                d1 = d1.replace(tzinfo=timezone.utc)
            d2 = GeneralUtilities.string_to_datetime(entry[2])
            if d2.tzinfo is None:
                d2 = d2.replace(tzinfo=timezone.utc)
            result.append((entry[0], d1, d2))
        return result
    
    @GeneralUtilities.check_arguments
    def dependent_codeunit_exists(self, repository: str, codeunit: str) -> None:
        codeunit_file = f"{repository}/{codeunit}/{codeunit}.codeunit.xml"
        return os.path.isfile(codeunit_file)

    @GeneralUtilities.check_arguments
    def get_all_authors_and_committers_of_repository(self, repository_folder: str, subfolder: str = None) -> list[tuple[str, str]]:
        self.__sc.is_git_or_bare_git_repository(repository_folder)
        space_character = "_"
        if subfolder is None:
            subfolder_argument = GeneralUtilities.empty_string
        else:
            subfolder_argument = f" -- {subfolder}"
        log_result = self.__sc.run_program("git", f'log --pretty=%aN{space_character}%aE%n%cN{space_character}%cE HEAD{subfolder_argument}', repository_folder)
        plain_content: list[str] = list(
            set([line for line in log_result[1].split("\n") if len(line) > 0]))
        result: list[tuple[str, str]] = []
        for item in plain_content:
            if len(re.findall(space_character, item)) == 1:
                parts = item.split(space_character)
                result.append((parts[0], parts[1]))
            else:
                raise ValueError(f'Unexpected author: "{item}"')
        return result

    @GeneralUtilities.check_arguments
    def copy_artifacts_from_dependent_code_units(self, repo_folder: str, codeunit_name: str) -> None:
        codeunit_file = os.path.join(repo_folder, codeunit_name, codeunit_name + ".codeunit.xml")
        dependent_codeunits = self.get_dependent_code_units(codeunit_file)
        if len(dependent_codeunits) > 0:
            self.__sc.log.log(f"Get dependent artifacts for codeunit {codeunit_name}.")
        dependent_codeunits_folder = os.path.join(repo_folder, codeunit_name, "Other", "Resources", "DependentCodeUnits")
        GeneralUtilities.ensure_directory_does_not_exist(dependent_codeunits_folder)
        for dependent_codeunit in dependent_codeunits:
            target_folder = os.path.join(dependent_codeunits_folder, dependent_codeunit)
            GeneralUtilities.ensure_directory_does_not_exist(target_folder)
            other_folder = os.path.join(repo_folder, dependent_codeunit, "Other")
            artifacts_folder = os.path.join(other_folder, "Artifacts")
            GeneralUtilities.ensure_directory_exists(artifacts_folder)
            GeneralUtilities.copy_content_of_folder(artifacts_folder,target_folder)


    @GeneralUtilities.check_arguments
    def write_version_to_codeunit_file(self, codeunit_file: str, current_version: str) -> None:
        """Sets the version of the given codeunit-file to the given version.

        The element is looked up and set in the parsed document instead of being replaced textually. A textual
        replacement has to know how the tag is written, and the previous implementation only matched the prefixed form
        ("<cps:version>"): after the codeunit-files were converted to declare the namespace as default-namespace
        ("<version>") it silently replaced nothing, so the version in the codeunit-files stayed at the value it had at
        that time while every other place (the csproj- and the nuspec-files) was updated on every build. The lookup
        below addresses the element by its namespace-uri and is therefore independent of the prefix it is written with.

        The element is addressed as a direct child of the codeunit-element (which is where the schema declares it), so a
        version-element which belongs to something else in the file can not be hit by accident."""
        versionregex = "\\d+\\.\\d+\\.\\d+"
        versiononlyregex = f"^{versionregex}$"
        if re.match(versiononlyregex, current_version) is None:
            raise ValueError(f"Version '{current_version}' does not match version-regex '{versiononlyregex}'.")
        namespace = TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)
        #the namespace is registered as default-namespace, otherwise every tag of the file would be written with an invented prefix ("ns0:version") instead of the form the file uses.
        ET.register_namespace("", namespace)
        tree: ET.ElementTree = ET.parse(codeunit_file)
        version_elements = tree.getroot().findall(f"{{{namespace}}}version")
        GeneralUtilities.assert_condition(len(version_elements) == 1, f'The codeunit-file "{codeunit_file}" must contain exactly one version-element as direct child of its codeunit-element but contains {len(version_elements)}.')
        version_element = version_elements[0]
        if version_element.text == current_version:
            #the file is not written when the version did not change, so a build does not touch the file (and its modification-date) without a reason.
            return
        version_element.text = current_version
        file_ended_with_newline: bool = GeneralUtilities.read_binary_from_file(codeunit_file).endswith(b"\n")
        #the file is written through a binary file-object instead of by its name because the serializer opens a file which is given by its name in text-mode, which
        #translates every line-separator it writes to the one of the current operating-system: on windows that converted the codeunit-files to crlf on every build,
        #while the trailing newline below (which was always written in binary-mode) stayed lf, so the files ended up with mixed line-separators. The parser normalizes
        #the line-separators of the file it reads to lf anyway (this is defined by the xml-specification), so a codeunit-file is written with lf on every operating-system.
        with open(codeunit_file, "wb") as file_object:
            tree.write(file_object, xml_declaration=True, encoding="utf-8")
            if file_ended_with_newline:
                #the serializer does not terminate the last line, so without this the trailing newline of the file would get lost on every write.
                file_object.write(b"\n")

    @GeneralUtilities.check_arguments
    def set_default_constants(self, codeunit_folder: str) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        self.set_constant_for_currenttimestamp(codeunit_folder)
        self.set_constant_for_commitid(codeunit_folder)
        self.set_constant_for_commitdate(codeunit_folder)
        self.set_constant_for_codeunitname(codeunit_folder)
        self.set_constant_for_codeunitversion(codeunit_folder)
        self.set_constant_for_codeunitmajorversion(codeunit_folder)
        self.set_constant_for_description(codeunit_folder)

    @GeneralUtilities.check_arguments
    def set_constant_for_currenttimestamp(self, codeunit_folder: str) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        timestamp = GeneralUtilities.datetime_to_string_for_logfile_entry(GeneralUtilities.get_now().astimezone(timezone.utc),False)
        self.set_constant(codeunit_folder, "CurrentTimestamp", timestamp)

    @GeneralUtilities.check_arguments
    def set_constant_for_commitid(self, codeunit_folder: str) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        repository = GeneralUtilities.resolve_relative_path("..", codeunit_folder)
        commit_id = self.__sc.git_get_commit_id(repository)
        self.set_constant(codeunit_folder, "CommitId", commit_id)

    @GeneralUtilities.check_arguments
    def set_constant_for_commitdate(self, codeunit_folder: str) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        repository = GeneralUtilities.resolve_relative_path("..", codeunit_folder)
        commit_date: datetime = self.__sc.git_get_commit_date(repository)
        self.set_constant(codeunit_folder, "CommitDate", GeneralUtilities.datetime_to_string(commit_date))

    @GeneralUtilities.check_arguments
    def set_constant_for_codeunitname(self, codeunit_folder: str) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        codeunit_name: str = os.path.basename(codeunit_folder)
        self.set_constant(codeunit_folder, "CodeUnitName", codeunit_name) 

    @GeneralUtilities.check_arguments
    def set_constant_for_codeunitversion(self, codeunit_folder: str) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        codeunit_version: str = self.get_version_of_codeunit(os.path.join(codeunit_folder,f"{os.path.basename(codeunit_folder)}.codeunit.xml"))
        self.set_constant(codeunit_folder, "CodeUnitVersion", codeunit_version)

    @GeneralUtilities.check_arguments
    def set_constant_for_codeunitmajorversion(self, codeunit_folder: str) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        major_version = int(self.get_version_of_codeunit(os.path.join(codeunit_folder,f"{os.path.basename(codeunit_folder)}.codeunit.xml")).split(".")[0])
        self.set_constant(codeunit_folder, "CodeUnitMajorVersion", str(major_version))


    @GeneralUtilities.check_arguments
    def get_version_of_codeunit(self,codeunit_file:str) -> None:
        codeunit_file_content:str=GeneralUtilities.read_text_from_file(codeunit_file)
        return self.get_version_of_codeunit_filecontent(codeunit_file_content)

    @GeneralUtilities.check_arguments
    def get_version_of_codeunit_filecontent(self,file_content:str) -> None:
        root: etree._ElementTree = etree.fromstring(file_content.encode("utf-8"))
        result = str(root.xpath('//cps:version/text()',  namespaces={'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)})[0])
        return result
    
    @GeneralUtilities.check_arguments
    def set_constant_for_description(self, codeunit_folder: str) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        codeunit_file:str=os.path.join(codeunit_folder,f"{os.path.basename(codeunit_folder)}.codeunit.xml")
        codeunit_description: str = self.get_codeunit_description(codeunit_file)
        self.set_constant(codeunit_folder, "CodeUnitDescription", codeunit_description)

    @GeneralUtilities.check_arguments
    def get_codeunit_description(self,codeunit_file:str) -> bool:
        root: etree._ElementTree = etree.parse(codeunit_file)
        return str(root.xpath('//cps:properties/@description', namespaces={'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)})[0])

    @GeneralUtilities.check_arguments
    def get_product_name(self, repository_folder: str) -> str:
        product_information_file = os.path.join(repository_folder, ".ScriptCollection", "ProductInformation.xml")
        GeneralUtilities.assert_file_exists(product_information_file)
        root: etree._ElementTree = etree.parse(product_information_file)
        return str(root.xpath('/cps:productinformation/cps:producttitle/text()', namespaces={'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)})[0])

    @GeneralUtilities.check_arguments
    def get_required_environment_variable_names(self, repository: str) -> list[str]:
        """Returns the names of the environment-variables the product needs for its build. They are declared (name-only, without
        any value) in '<repository>/.ScriptCollection/ProductInformation.xml' below 'requiredenvironmentvariables'. The values are
        deliberately not part of the repository: they are resolved per machine from the user-configuration-file returned by
        get_environment_variables_configuration_file().
        The 'requiredenvironmentvariables'-element itself is required and must be declared even when the product does not need any
        environment-variable (it stays empty then), so that it is always visible which environment-variables a product depends on
        instead of that information being absent by accident.
        The names declared for this machine (see get_additional_required_environment_variable_names_for_this_machine) are always
        appended, because they are required by machine-local tooling instead of by the repository itself and must therefore not be
        declared by (and are not specific to) any particular repository."""
        product_information_file = os.path.join(repository, ".ScriptCollection", "ProductInformation.xml")
        GeneralUtilities.assert_file_exists(product_information_file)
        root: etree._ElementTree = etree.parse(product_information_file)
        namespaces = {'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)}
        declaration_elements = root.xpath('/cps:productinformation/cps:requiredenvironmentvariables', namespaces=namespaces)
        GeneralUtilities.assert_condition(1 == len(declaration_elements), f"'{product_information_file}' must contain exactly one 'requiredenvironmentvariables'-element but it contains {len(declaration_elements)}. Add '<cps:requiredenvironmentvariables></cps:requiredenvironmentvariables>' (empty if the build of this product does not need any environment-variable) to that file.")
        result: list[str] = []
        #the elements are iterated (instead of their text-nodes) because an element without any content does not have a text-node at all
        #and would therefore be skipped silently instead of being reported as the mistake it is.
        for declared_variable in declaration_elements[0].xpath('cps:requiredenvironmentvariable', namespaces=namespaces):
            name: str = GeneralUtilities.empty_string if declared_variable.text is None else str(declared_variable.text).strip()
            GeneralUtilities.assert_condition(GeneralUtilities.string_has_content(name), f"'{product_information_file}' contains a 'requiredenvironmentvariable'-element without a name. Every declared environment-variable must have a name.")
            GeneralUtilities.assert_condition(name not in result, f"'{product_information_file}' declares the environment-variable '{name}' more than once.")
            result.append(name)
        for name in self.get_additional_required_environment_variable_names_for_this_machine():
            if name not in result:
                result.append(name)
        return result

    @GeneralUtilities.check_arguments
    def get_additional_required_environment_variable_names_for_this_machine(self) -> list[str]:
        """Returns the names of environment-variables which are additionally required for every codeunit-build which runs on this
        machine, regardless of what a repository declares in its ProductInformation.xml. They are declared (name-only, one per line,
        lines starting with '#' are treated as comments) in '<configuration-folder>/TFCPS/AdditionalRequiredEnvironmentVariables.txt'.
        This file is deliberately kept outside of any repository: it exists so that tooling which is specific to one developer's machine
        (for example a custom pre-codeunit-build-script, see run_custom_script_if_available) can declare the environment-variables it
        needs without forcing every repository which happens to be built on that machine to declare them too - a repository must not
        have to know about a specific developer's machine-local tooling.
        The file is optional; if it does not exist nothing is additionally required."""
        file = os.path.join(GeneralUtilities.get_scriptcollection_configuration_folder(), "TFCPS", "AdditionalRequiredEnvironmentVariables.txt")
        result: list[str] = []
        if not os.path.isfile(file):
            return result
        for line in GeneralUtilities.read_lines_from_file(file):
            name = line.strip()
            if not GeneralUtilities.string_has_content(name) or name.startswith("#"):
                continue
            if name not in result:
                result.append(name)
        return result

    @GeneralUtilities.check_arguments
    def get_environment_variables_configuration_file(self) -> str:
        """Returns the path of the user-specific file which defines where the values of the required environment-variables come from.
        The file is looked up in the configuration-folder, so a build-container which gets that folder mounted (which is the recommended
        setup for a self-hosted build-runner) resolves the values exactly like a build on a host does.
        This only returns the path of the file in the configuration-folder of the current user (used to know what to mount into a
        locally-started build-container); resolving a value (resolve_environment_variables) also considers the file mounted into this
        container, if there is one (see ScriptCollectionCore.get_environment_variables_file_in_container)."""
        return self.__sc.get_environment_variables_configuration_file()

    @GeneralUtilities.check_arguments
    def get_required_environment_variables(self, repository: str) -> dict[str, str]:
        """Resolves the value of every environment-variable which is declared as required by the repository (see
        get_required_environment_variable_names). A value comes from one of two sources:
        - the configuration-file returned by get_environment_variables_configuration_file(), if the variable is defined there.
        - the environment of the current process otherwise. This is how a build-pipeline provides a value from its own secret-store.
        The configuration-file has precedence, so a resolved value does not depend on what happens to be set in the environment of the
        caller. If a value can not be determined in either way the resolution fails with a message which names both possibilities.
        This function centralizes the resolution so every caller (for example the code which passes the variables into the
        build-container) obtains identical values instead of re-implementing the resolution-logic."""
        required_names: list[str] = self.get_required_environment_variable_names(repository)
        if len(required_names) == 0:
            return {}
        return self.resolve_environment_variables(required_names, f"the product '{self.get_product_name(repository)}' (declared in '{os.path.join(repository, '.ScriptCollection', 'ProductInformation.xml')}')")

    @GeneralUtilities.check_arguments
    def resolve_environment_variables(self, environment_variable_names: list[str], required_by: str) -> dict[str, str]:
        """Resolves the values of the given environment-variables (see get_required_environment_variables for the sources and their
        precedence). This is the same mechanism a codeunit-build uses for the variables a repository declares as required; it is available
        separately so a tool which needs a value without having such a declaration (for example something which runs inside the
        build-container) does not have to read the configuration or the environment on its own. Delegates to
        ScriptCollectionCore.resolve_environment_variables, which is also used for the OCI-registry-credentials
        (see ScriptCollectionCore.get_docker_registry_credentials_from_environment_variables), so both use identical resolution-logic.
        'required_by' names the thing which needs the values and is used in the error-message when a value can not be determined."""
        return self.__sc.resolve_environment_variables(environment_variable_names, required_by)

    @GeneralUtilities.check_arguments
    def resolve_environment_variable(self, environment_variable_name: str, required_by: str) -> str:
        """Resolves the value of a single environment-variable, see resolve_environment_variables."""
        return self.__sc.resolve_environment_variable(environment_variable_name, required_by)

    @GeneralUtilities.check_arguments
    def ensure_required_environment_variables_are_set(self, repository: str) -> None:
        """Ensures that the environment-variables which the repository declares as required (see get_required_environment_variable_names)
        are set in the environment of the current process, so every part of the build - including the sub-processes started for the
        single codeunits - can rely on them without the caller having to specify them on every call.
        This works the same way on a host, inside a build-container which gets the configuration-folder mounted and in a build-pipeline
        which provides the values as environment-variables (see get_required_environment_variables)."""
        required_environment_variable_names: list[str] = self.get_required_environment_variable_names(repository)
        if len(required_environment_variable_names) == 0:
            return
        for environment_variable_name, environment_variable_value in self.get_required_environment_variables(repository).items():
            os.environ[environment_variable_name] = environment_variable_value
        self.__sc.log.log(f"Set the required environment-variables: {', '.join(required_environment_variable_names)}", LogLevel.Debug)

    @GeneralUtilities.check_arguments
    def get_declared_package_sources(self, technology: str) -> list[PackageSource]:
        """Returns the package-sources which are declared for the given technology (for example 'CSharp') in the environment of the
        current process. A source named '<sourcename>' is declared by the environment-variables 'Dependency_<technology>_<sourcename>_URL'
        and - if the source requires authentication - 'Dependency_<technology>_<sourcename>_Username' and
        'Dependency_<technology>_<sourcename>_Password'.
        Environment-variables are used because a package-source (and especially its credentials) must not be part of a repository. Which
        values a machine uses is typically declared as required environment-variables of the product (see
        get_required_environment_variable_names), so that the values are resolved from the user-specific configuration-file and are
        available on the host as well as inside the build-container.
        The names of environment-variables are treated case-insensitively because they are not case-sensitive on all operating-systems.
        For the same reason the name of the source is normalized to lowercase: the case of the name of an environment-variable can not be
        preserved on all operating-systems (on Windows they are always read in uppercase), and a source-name which differs depending on
        the operating-system the build runs on would be registered twice in a configuration which is used by both."""
        url_variable_pattern = re.compile(f"^Dependency_{re.escape(technology)}_(.+)_URL$", re.IGNORECASE)
        environment_variables: dict[str, str] = {name.lower(): value for name, value in os.environ.items()}
        result: list[PackageSource] = []
        for environment_variable_name, environment_variable_value in os.environ.items():
            match = url_variable_pattern.match(environment_variable_name)
            if match is None:
                continue
            source_name: str = match.group(1).lower()
            if not GeneralUtilities.string_has_content(environment_variable_value):
                continue
            username: str = environment_variables.get(f"dependency_{technology}_{source_name}_username".lower())
            password: str = environment_variables.get(f"dependency_{technology}_{source_name}_password".lower())
            result.append(PackageSource(source_name, environment_variable_value.strip(), username, password))
        result.sort(key=lambda package_source: package_source.name)#sorted so the order (and therefore the log-output) is deterministic
        return result

    @GeneralUtilities.check_arguments
    def get_custom_script_file(self, filename: str) -> str:
        """Returns the path of an optional user-specific script in '~/.ScriptCollection/TFCPS'. These scripts are located outside of any
        repository on purpose: they contain machine-specific preparation-steps which must not be part of a product's sourcecode."""
        return os.path.join(GeneralUtilities.get_scriptcollection_configuration_folder(), "TFCPS", filename)

    @GeneralUtilities.check_arguments
    def get_custom_scripts_folder_for_container(self) -> str:
        """Returns the folder (on the host) whose content is mounted as a whole into a locally started build-container by
        build_codeunits_in_container, so it is the counterpart of get_folder_of_custom_scripts_in_container on the host-side. The mount is
        writable (not read-only) because the scripts in that folder may also use it as their own download-cache-folder. It is a dedicated
        subfolder of the configuration-folder - not the configuration-folder itself and not the same folder as get_custom_script_file uses
        - so that mounting it into a container never exposes anything else from the configuration-folder (in particular not
        EnvironmentVariables.csv or Secrets, which contain credentials).
        Mounting the whole folder (instead of only the pre-codeunit-build-hook itself, "CustomPreCodeUnitBuildScriptInContainer.py") means
        that hook can start a sibling script placed next to it in this same folder (see run_custom_script_if_available), which is what
        lets the hook itself stay independent of a package it only installs, while the actual preparation-logic (which needs that package)
        lives in the sibling script."""
        return os.path.join(GeneralUtilities.get_scriptcollection_configuration_folder(), "TFCPS", "CustomScriptsForContainer")

    @GeneralUtilities.check_arguments
    def get_folder_of_custom_scripts_in_container(self) -> str:
        """Returns the folder inside the build-container into which the custom scripts of the host are mounted. It is an own folder
        (and not the configuration-folder of the container-user) because the home-folder inside the container depends on the user the
        image runs as, while this path is defined by the mount and is therefore identical for both sides."""
        return "/Workspace/CustomScripts"

    @GeneralUtilities.check_arguments
    def run_custom_script_if_available(self, script_file: str, arguments: list[str]) -> None:
        """Runs the given optional script if it exists. The script is run in its own folder so it can use files located next to it."""
        if not os.path.isfile(script_file):
            return
        self.__sc.log.log(f"Run custom script \"{script_file}\"...")
        self.__sc.run_program_argsasarray(GeneralUtilities.get_python_executable(), [os.path.basename(script_file)]+arguments, os.path.dirname(script_file), print_live_output=True)

    @GeneralUtilities.check_arguments
    def set_constant(self, codeunit_folder: str, constantname: str, constant_value: str, documentationsummary: str = None, constants_valuefile: str = None) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        if documentationsummary is None:
            documentationsummary = GeneralUtilities.empty_string
        constants_folder = os.path.join(codeunit_folder, "Other", "Resources", "Constants")
        GeneralUtilities.ensure_directory_exists(constants_folder)
        constants_metafile = os.path.join(constants_folder, f"{constantname}.constant.xml")
        if constants_valuefile is None:
            constants_valuefile_folder = constants_folder
            constants_valuefile_name = f"{constantname}.value.txt"
            constants_valuefile_reference = f"./{constants_valuefile_name}"
        else:
            constants_valuefile_folder = os.path.dirname(constants_valuefile)
            constants_valuefile_name = os.path.basename(constants_valuefile)
            constants_valuefile_reference = os.path.join(constants_valuefile_folder, constants_valuefile_name)

        # TODO implement usage of self.reference_latest_version_of_xsd_when_generating_xml
        GeneralUtilities.write_text_to_file(constants_metafile, f"""<?xml version="1.0" encoding="UTF-8" ?>
<cps:constant xmlns:cps="{TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)}" constantspecificationversion="1.1.0"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="{TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)} {TFCPS_Tools_General.get_common_project_structure_xsd_base_url(CommonProjectStructureVersion)}/constant.xsd">
    <cps:name>{constantname}</cps:name>
    <cps:documentationsummary>{documentationsummary}</cps:documentationsummary>
    <cps:path>{constants_valuefile_reference}</cps:path>
</cps:constant>""")
        # TODO validate generated xml against xsd
        GeneralUtilities.write_text_to_file(os.path.join(constants_valuefile_folder, constants_valuefile_name), constant_value)

    @GeneralUtilities.check_arguments
    def get_constant_value(self, source_codeunit_folder: str, constant_name: str) -> str:
        self.assert_is_codeunit_folder(source_codeunit_folder)
        value_file_relative = self.__get_constant_helper(source_codeunit_folder, constant_name, "path")
        value_file = GeneralUtilities.resolve_relative_path(value_file_relative, os.path.join(source_codeunit_folder, "Other", "Resources", "Constants"))
        return GeneralUtilities.read_text_from_file(value_file)

    @GeneralUtilities.check_arguments
    def get_constant_documentation(self, source_codeunit_folder: str, constant_name: str) -> str:
        self.assert_is_codeunit_folder(source_codeunit_folder)
        return self.__get_constant_helper(source_codeunit_folder, constant_name, "documentationsummary")

    @GeneralUtilities.check_arguments
    def __get_constant_helper(self, source_codeunit_folder: str, constant_name: str, propertyname: str) -> str:
        self.assert_is_codeunit_folder(source_codeunit_folder)
        root: etree._ElementTree = etree.parse(os.path.join(source_codeunit_folder, "Other", "Resources", "Constants", f"{constant_name}.constant.xml"))
        results = root.xpath(f'//cps:{propertyname}/text()', namespaces={
            'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)
        })
        length = len(results)
        if (length == 0):
            return ""
        elif length == 1:
            return results[0]
        else:
            raise ValueError("Too many results found.")

    @GeneralUtilities.check_arguments
    def copy_license_file(self, codeunit_folder: str) -> None:
        folder_of_current_file = os.path.join(codeunit_folder,"Other")
        license_file = GeneralUtilities.resolve_relative_path("../../License.txt", folder_of_current_file)
        target_folder = GeneralUtilities.resolve_relative_path("Artifacts/License", folder_of_current_file)
        GeneralUtilities.ensure_directory_exists(target_folder)
        shutil.copy(license_file, target_folder)

    @GeneralUtilities.check_arguments
    def generate_diff_report(self, repository_folder: str, codeunit_name: str, current_version: str) -> None:
        #TODO refactor this. if new changes (committed or uncommitted) since last git-tag: diff-report from last tag to "now". if no new changes (current-commit==commit on a vx.y-tag): take diff from last tag to this tag
        self.__sc.assert_is_git_repository(repository_folder)
        codeunit_folder = os.path.join(repository_folder, codeunit_name)
        target_folder = GeneralUtilities.resolve_relative_path("Other/Artifacts/DiffReport", codeunit_folder)
        GeneralUtilities.ensure_directory_does_not_exist(target_folder)
        GeneralUtilities.ensure_directory_exists(target_folder)
        target_file_light = os.path.join(target_folder, "DiffReport.html").replace("\\", "/")
        target_file_dark = os.path.join(target_folder, "DiffReportDark.html").replace("\\", "/")
        src = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # hash/id of empty git-tree
        src_prefix = "Begin"
        if self.__sc.git_repository_has_tags(repository_folder):
            latest_tag = self.__sc.get_latest_git_tag(repository_folder)
            src = self.__sc.git_get_commit_id(repository_folder, latest_tag)
            src_prefix = latest_tag
        dst = "HEAD"
        dst_prefix = f"v{current_version}"

        temp_file = os.path.join(GeneralUtilities.get_temp_folder(), str(uuid.uuid4()))
        try:
            GeneralUtilities.ensure_file_does_not_exist(temp_file)
            GeneralUtilities.write_text_to_file(temp_file, self.__sc.run_program("git", f'--no-pager diff --src-prefix={src_prefix}/ --dst-prefix={dst_prefix}/ {src} {dst} -- {codeunit_name}', repository_folder)[1])
            styles:dict[str,str]={
                "default":target_file_light,
                "github-dark":target_file_dark
            }
            for style,target_file in styles.items():
                self.__sc.run_program_argsasarray("pygmentize", ['-l', 'diff', '-f', 'html', '-O', 'full', '-o', target_file, '-P', f'style={style}', temp_file], repository_folder)
        finally:
            GeneralUtilities.ensure_file_does_not_exist(temp_file)

    @GeneralUtilities.check_arguments
    def get_version_of_project(self,repositoryfolder:str) -> str:
        self.__sc.assert_is_git_repository(repositoryfolder)
        return self.__sc.get_semver_version(repositoryfolder)



    @GeneralUtilities.check_arguments
    def create_changelog_entry(self, repositoryfolder: str, message: str, commit: bool, force: bool):
        self.__sc.assert_is_git_repository(repositoryfolder)
        if message is None:
            message="Update."
        random_file = os.path.join(repositoryfolder, str(uuid.uuid4()))
        try:
            if force and not self.__sc.git_repository_has_uncommitted_changes(repositoryfolder):
                GeneralUtilities.ensure_file_exists(random_file)
            current_version = self.get_version_of_project(repositoryfolder)
            changelog_file = os.path.join(repositoryfolder, "Other", "Resources", "Changelog", f"v{current_version}.md")
            if os.path.isfile(changelog_file):
                self.__sc.log.log(f"Changelog-file '{changelog_file}' already exists.")
            else:
                GeneralUtilities.ensure_file_exists(changelog_file)
                GeneralUtilities.write_text_to_file(changelog_file, f"""# Release notes

## Changes

- {message}
""")
        finally:
            GeneralUtilities.ensure_file_does_not_exist(random_file)
        if commit:
            self.__sc.git_commit(repositoryfolder, f"Added changelog-file for v{current_version}.")
 
    @GeneralUtilities.check_arguments
    def merge_sbom_file_from_dependent_codeunit_into_this(self,codeunit_folder: str, codeunitname:str,dependent_codeunit_name: str,use_cache:bool) -> None:
        repository_folder = GeneralUtilities.resolve_relative_path("..", codeunit_folder)
        dependent_codeunit_folder = os.path.join(repository_folder, dependent_codeunit_name).replace("\\", "/")
        codeunit_file:str=os.path.join(codeunit_folder,f"{codeunitname}.codeunit.xml")
        dependent_codeunit_file:str=os.path.join(dependent_codeunit_folder,f"{dependent_codeunit_name}.codeunit.xml")
        sbom_file = f"{repository_folder}/{codeunitname}/Other/Artifacts/BOM/{codeunitname}.{self.get_version_of_codeunit(codeunit_file)}.sbom.xml"
        dependent_sbom_file = f"{repository_folder}/{dependent_codeunit_name}/Other/Artifacts/BOM/{dependent_codeunit_name}.{self.get_version_of_codeunit(dependent_codeunit_file)}.sbom.xml"
        self.merge_sbom_file(repository_folder, dependent_sbom_file, sbom_file,use_cache)

    @GeneralUtilities.check_arguments
    def merge_sbom_file(self, repository_folder: str, source_sbom_file_relative: str, target_sbom_file_relative: str,use_cache:bool) -> None:
        GeneralUtilities.assert_file_exists(os.path.join(repository_folder, source_sbom_file_relative))
        GeneralUtilities.assert_file_exists(os.path.join(repository_folder, target_sbom_file_relative))
        target_original_sbom_file_relative = os.path.dirname(target_sbom_file_relative)+"/"+os.path.basename(target_sbom_file_relative)+".original.xml"
        os.rename(os.path.join(repository_folder, target_sbom_file_relative), os.path.join(repository_folder, target_original_sbom_file_relative))

        cyclonedx_exe:str=self.ensure_cyclonedxcli_is_available(not use_cache)
        self.__sc.run_program(cyclonedx_exe, f"merge --input-files {source_sbom_file_relative} {target_original_sbom_file_relative} --output-file {target_sbom_file_relative}", repository_folder)
        GeneralUtilities.ensure_file_does_not_exist(os.path.join(repository_folder, target_original_sbom_file_relative))
        self.__sc.format_xml_file(os.path.join(repository_folder, target_sbom_file_relative))

    @GeneralUtilities.check_arguments
    def codeunit_has_testable_sourcecode(self,codeunit_file:str) -> bool:
        self.assert_is_codeunit_folder(os.path.dirname(codeunit_file))
        root: etree._ElementTree = etree.parse(codeunit_file)
        return GeneralUtilities.string_to_boolean(str(root.xpath('//cps:properties/@codeunithastestablesourcecode', namespaces={'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)})[0]))

    @GeneralUtilities.check_arguments
    def codeunit_has_updatable_dependencies(self,codeunit_file:str) -> bool:
        self.assert_is_codeunit_folder(os.path.dirname(codeunit_file))
        root: etree._ElementTree = etree.parse(codeunit_file)
        return GeneralUtilities.string_to_boolean(str(root.xpath('//cps:properties/@codeunithasupdatabledependencies', namespaces={'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)})[0]))

    @GeneralUtilities.check_arguments
    def get_codeunit_owner_emailaddress(self,codeunit_file:str) -> None:
        self.assert_is_codeunit_folder(os.path.dirname(codeunit_file))
        namespaces = {'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion), 'xsi': 'http://www.w3.org/2001/XMLSchema-instance'}
        root: etree._ElementTree = etree.parse(codeunit_file)
        result = root.xpath('//cps:codeunit/cps:codeunitowneremailaddress/text()', namespaces=namespaces)[0]
        return result

    @GeneralUtilities.check_arguments
    def get_codeunit_owner_name(self,codeunit_file:str) -> None:
        self.assert_is_codeunit_folder(os.path.dirname(codeunit_file))
        namespaces = {'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion),  'xsi': 'http://www.w3.org/2001/XMLSchema-instance'}
        root: etree._ElementTree = etree.parse(codeunit_file)
        result = root.xpath('//cps:codeunit/cps:codeunitownername/text()', namespaces=namespaces)[0]
        return result

    @GeneralUtilities.check_arguments
    def generate_svg_files_from_plantuml_files_for_repository(self, repository_folder: str,use_cache:bool) -> None:
        self.__sc.log.log("Generate svg-files from plantuml-files...")
        self.__sc.assert_is_git_repository(repository_folder)
        # If the currently checked-out commit is itself tagged with a release-version ('v<semver>') and the working-tree
        # is clean, the committed diagram-SVGs were generated for exactly this release-state and must not change; a
        # difference would then indicate a rendering-regression (for example because another image-tag was used, see
        # PlantUMLRenderer) instead of an expected content-change and must fail loudly.
        current_commit_tags = [tag for tag in GeneralUtilities.string_to_lines(self.__sc.run_program_argsasarray("git", ["tag", "--points-at", "HEAD"], repository_folder, throw_exception_if_exitcode_is_not_zero=False)[1]) if GeneralUtilities.string_has_content(tag)]
        current_commit_has_release_tag = any(re.match(r"^v\d+\.\d+\.\d+$", tag) for tag in current_commit_tags)
        assert_remains_unchanged: bool = current_commit_has_release_tag and not self.__sc.git_repository_has_uncommitted_changes(repository_folder)
        target_folder = os.path.join(repository_folder, "Other",  "Reference")
        self.__render_plantuml_files(target_folder, repository_folder)
        if assert_remains_unchanged:
            GeneralUtilities.assert_condition(not self.__sc.git_repository_has_uncommitted_changes(repository_folder), f"Generating svg-files from plantuml-files in '{repository_folder}' changed the repository unexpectedly.")

    @GeneralUtilities.check_arguments
    def generate_svg_files_from_plantuml_files_for_codeunit(self, codeunit_folder: str,use_cache:bool) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        repository_folder = os.path.dirname(codeunit_folder)
        target_folder = os.path.join(codeunit_folder, "Other", "Reference")
        self.__render_plantuml_files(target_folder, repository_folder)

    @GeneralUtilities.check_arguments
    def generate_svg_files_from_vega_files_for_repository(self, repository_folder: str,use_cache:bool) -> None:
        # "use_cache" is accepted for interface-parity with generate_svg_files_from_plantuml_files_for_repository.
        # "vg2svg" is assumed to already be available on the PATH (like "vl2svg", see
        # ScriptCollectionCore.generate_chart_diagram), so there is nothing here which could be cached/downloaded.
        self.__sc.log.log("Generate svg-files from vega-files...")
        self.__sc.assert_is_git_repository(repository_folder)
        target_folder = os.path.join(repository_folder, "Other", "Reference")
        self.__generate_svg_files_from_vega_or_vegalite(target_folder, ".vega.json", self.__sc.generate_full_vega_chart_diagram)

    @GeneralUtilities.check_arguments
    def generate_svg_files_from_vegalite_files_for_repository(self, repository_folder: str,use_cache:bool) -> None:
        # see generate_svg_files_from_vega_files_for_repository regarding "use_cache"
        self.__sc.log.log("Generate svg-files from vegalite-files...")
        self.__sc.assert_is_git_repository(repository_folder)
        target_folder = os.path.join(repository_folder, "Other", "Reference")
        self.__generate_svg_files_from_vega_or_vegalite(target_folder, ".vegalite.json", self.__sc.generate_chart_diagram)

    @GeneralUtilities.check_arguments
    def __generate_svg_files_from_vega_or_vegalite(self, diagrams_files_folder: str, file_extension: str, render_diagram) -> None:
        for file in GeneralUtilities.get_all_files_of_folder(diagrams_files_folder):
            if file.endswith(file_extension):
                output_filename = Path(file).name[:-len(file_extension)]+".svg"
                render_diagram(file, output_filename)
                result_file = os.path.join(os.path.dirname(file), output_filename)
                GeneralUtilities.assert_file_exists(result_file)
                self.__sc.format_xml_file(result_file)

    @GeneralUtilities.check_arguments
    def get_jre_version(self, repository_folder: str = None) -> str:
        """Resolves the JRE-version to use: the repository-specific pin in '<repo>/Other/Resources/Dependencies/JRE/Version.txt'
        if present, otherwise the default bundled with ScriptCollection (see get_default_jre_version)."""
        if repository_folder is not None:
            version_file = os.path.join(repository_folder, "Other", "Resources", "Dependencies", "JRE", "Version.txt")
            if os.path.isfile(version_file):
                return GeneralUtilities.read_text_from_file(version_file).strip()
        return self.get_default_jre_version()

    @GeneralUtilities.check_arguments
    def get_default_jre_version(self) -> str:
        """Returns the JRE-version used when no repository-specific version is pinned (for example when warming
        the global cache via scdownloadcacheabletools). The value is read from the version-file bundled with the
        ScriptCollection-package."""
        content = GeneralUtilities._internal_load_resource(TFCPS_Tools_General.__jre_version_resource_relative_path)
        return content.decode("utf-8").strip()

    @GeneralUtilities.check_arguments
    def ensure_jre_is_available(self, enforce_update: bool, repository_folder: str = None) -> str:
        """Ensures the pinned JDK is available in the global cache for the executing platform and returns the absolute path
        to its 'java'-executable. The version is the repository-specific pin if present, otherwise the bundled default (see
        get_jre_version). Used by tools which need a locally-runnable, deterministically-versioned JRE (the PlantUML-diagram
        rendering does not use it: it runs in an image which brings its own java, see PlantUMLRenderer)."""
        local_resource_name = "JRE"
        jre_version = self.get_jre_version(repository_folder)
        feature_version = jre_version.split(".")[0]  # e.g. "21" from "21.0.6+7"
        pinned_tag = "jdk-" + jre_version
        if GeneralUtilities.current_system_is_x64():
            architecture_token = "x64"
        elif GeneralUtilities.current_system_is_arm64():
            architecture_token = "aarch64"
        else:
            raise ValueError("Unsupported architecture for the pinned JRE.")
        if GeneralUtilities.current_system_is_windows():
            operatingsystem_token = "windows"
            archive_extension = "zip"
            java_executable_name = "java.exe"
        elif GeneralUtilities.current_system_is_linux():
            operatingsystem_token = "linux"
            archive_extension = "tar.gz"
            java_executable_name = "java"
        else:  # treat everything else as macOS (Darwin); Temurin uses the "mac"-token there.
            operatingsystem_token = "mac"
            archive_extension = "tar.gz"
            java_executable_name = "java"

        def get_asset_filename(release_tag: str) -> str:
            # release_tag looks like "jdk-21.0.6+7"; the Adoptium-asset-name uses the version with the build-separator '+' replaced by '_'.
            version_in_asset = release_tag[len("jdk-"):].replace("+", "_")
            return f"OpenJDK{feature_version}U-jdk_{architecture_token}_{operatingsystem_token}_hotspot_{version_in_asset}.{archive_extension}"

        extracted_folder = os.path.join(self.__sc.get_global_cache_folder(), "Tools", local_resource_name)
        unextracted_resource_name = local_resource_name + "_Unextracted"
        marker_file = os.path.join(extracted_folder, "PinnedVersion.txt")
        cached_pinned_tag: str = None
        if os.path.isfile(marker_file):
            cached_pinned_tag = GeneralUtilities.read_text_from_file(marker_file).strip()
        update: bool = enforce_update or not os.path.isdir(extracted_folder) or GeneralUtilities.folder_is_empty(extracted_folder) or cached_pinned_tag != pinned_tag
        if update:
            downloaded_archive = self.ensure_file_from_github_assets_is_available_with_retry("adoptium", f"temurin{feature_version}-binaries", unextracted_resource_name, get_asset_filename(pinned_tag), get_asset_filename, enforce_update=enforce_update, pinned_version=pinned_tag)
            GeneralUtilities.ensure_folder_exists_and_is_empty(extracted_folder)
            if archive_extension == "zip":
                with zipfile.ZipFile(downloaded_archive, "r") as zip_ref:
                    zip_ref.extractall(extracted_folder)
            else:
                with tarfile.open(downloaded_archive, "r:gz") as tar:
                    tar.extractall(path=extracted_folder)
            GeneralUtilities.ensure_directory_does_not_exist(os.path.join(self.__sc.get_global_cache_folder(), "Tools", unextracted_resource_name))
            GeneralUtilities.write_text_to_file(marker_file, pinned_tag)
        GeneralUtilities.assert_folder_exists(extracted_folder)
        # The archive extracts into a top-level folder (e.g. "jdk-21.0.6+7"); locate the 'java'-executable inside its 'bin'-folder.
        java_executable_candidates = [f for f in GeneralUtilities.get_all_files_of_folder(extracted_folder) if os.path.basename(f) == java_executable_name and os.path.basename(os.path.dirname(f)) == "bin"]
        if len(java_executable_candidates) == 0:
            raise ValueError(f"Could not locate the '{java_executable_name}'-executable inside the extracted JRE at '{extracted_folder}'.")
        java_executable = java_executable_candidates[0]
        if not GeneralUtilities.current_system_is_windows():
            os.chmod(java_executable, 0o755)
        return java_executable

    @GeneralUtilities.check_arguments
    def __render_plantuml_files(self, diagrams_files_folder: str, repository_folder: str) -> None:
        # Everything which is required to render a diagram is implemented by PlantUMLRenderer. Plantuml itself is not
        # a tool which is downloaded onto this machine: it is part of the image which the repository declares for the
        # rendering, so there is nothing to resolve here.
        renderer: PlantUMLRenderer = PlantUMLRenderer(self.__sc, self.oci_image_manager, repository_folder)
        renderer.render_folder(diagrams_files_folder)

    @GeneralUtilities.check_arguments
    def get_output_filename_for_plantuml_filename(self, plantuml_file: str) -> str:
        """Returns the name of the svg-file which is generated for the given plantuml-file (see
        PlantUMLRenderer.get_output_filename_for_plantuml_filename)."""
        return PlantUMLRenderer.get_output_filename_for_plantuml_filename(plantuml_file)

    @staticmethod
    @GeneralUtilities.check_arguments
    def __get_plantuml_alias_for_codeunit(codeunitname: str) -> str:
        """Returns the identifier by which the codeunit is referenced inside the generated plantuml-diagram.

        A codeunit-name is allowed to contain characters which plantuml does not accept in an identifier (for
        example the hyphens of a name written in kebab-case, which is usual for an npm-package). Such a name is
        therefore only used as the displayed label while the references use the returned alias. Names which are
        valid identifiers are returned unchanged, so the generated diagram of a codeunit which does not need an
        alias stays exactly as it was."""
        if re.fullmatch("[A-Za-z0-9_]+", codeunitname) is not None:
            return codeunitname
        return "codeunit_"+re.sub("[^A-Za-z0-9_]", "_", codeunitname)

    @GeneralUtilities.check_arguments
    def generate_codeunits_overview_diagram(self, repository_folder: str) -> None:
        self.__sc.log.log("Generate Codeunits-overview-diagram...")
        self.__sc.assert_is_git_repository(repository_folder)
        project_name: str = self.get_product_name(repository_folder)
        target_folder = os.path.join(repository_folder, "Other", "Reference", "Technical", "Diagrams")
        GeneralUtilities.ensure_directory_exists(target_folder)
        target_file = os.path.join(target_folder, "CodeUnits-Overview.plantuml")
        lines = ["@startuml CodeUnits-Overview"]
        # Pin font so the rendered SVG is byte-identical across machines (Java/PlantUML's
        # default 'sans-serif' otherwise resolves to different host fonts on Windows vs Linux).
        lines.append(f'skinparam defaultFontName "{PlantUMLRenderer.get_diagram_font_name()}"')
        lines.append(f"title CodeUnits of {project_name}")

        codeunits = self.get_codeunits(repository_folder)
        for codeunitname in codeunits:
            codeunit_file: str = os.path.join(repository_folder, codeunitname, f"{codeunitname}.codeunit.xml")

            description = self.get_codeunit_description(codeunit_file)

            alias = TFCPS_Tools_General.__get_plantuml_alias_for_codeunit(codeunitname)
            lines.append(GeneralUtilities.empty_string)
            if alias == codeunitname:
                lines.append(f"[{codeunitname}]")
            else:
                lines.append(f"[{codeunitname}] as {alias}")
            lines.append(f"note as {alias}Note")
            lines.append(f"  {description}")
            lines.append(f"end note")
            lines.append(f"{alias} .. {alias}Note")

        lines.append(GeneralUtilities.empty_string)
        for codeunitname in codeunits:
            codeunit_file: str = os.path.join(repository_folder, codeunitname, f"{codeunitname}.codeunit.xml")
            dependent_codeunits = self.get_dependent_code_units(codeunit_file)
            for dependent_codeunit in dependent_codeunits:
                lines.append(f"{TFCPS_Tools_General.__get_plantuml_alias_for_codeunit(codeunitname)} --> {TFCPS_Tools_General.__get_plantuml_alias_for_codeunit(dependent_codeunit)}")

        lines.append(GeneralUtilities.empty_string)
        lines.append("@enduml")

        GeneralUtilities.write_lines_to_file(target_file, lines)
        
    @GeneralUtilities.check_arguments
    def ensure_trufflehog_is_available(self,enforce_update:bool=False) -> dict[str,str]:
        def download_and_extract(osname: str, osname_in_github_asset: str, extension: str):
            resource_name: str = f"TruffleHog_{osname}"
            zip_filename: str = f"{resource_name}.{extension}"
            target_folder_unextracted = os.path.join(self.__sc.get_global_cache_folder(),"Tools",resource_name+"_Unextracted")
            target_folder_extracted = os.path.join(self.__sc.get_global_cache_folder(),"Tools",resource_name)
            update:bool=not os.path.isdir(target_folder_extracted) or GeneralUtilities.folder_is_empty(target_folder_extracted) or enforce_update
            if update:
                downloaded_file=self.ensure_file_from_github_assets_is_available_with_retry( "trufflesecurity", "trufflehog", resource_name+"_Unextracted", zip_filename, lambda latest_version: f"trufflehog_{latest_version[1:]}_{osname_in_github_asset}_amd64.tar.gz",enforce_update=enforce_update)
                #TODO add option to also download arm-version
                local_zip_file: str = downloaded_file
                GeneralUtilities.ensure_folder_exists_and_is_empty(target_folder_extracted)
                if extension == "zip":
                    with zipfile.ZipFile(local_zip_file, 'r') as zip_ref:
                        zip_ref.extractall(target_folder_extracted)
                elif extension == "tar.gz": 
                    with tarfile.open(local_zip_file, "r:gz") as tar:
                        tar.extractall(path=target_folder_extracted)
                else:
                    raise ValueError(f"Unknown extension: \"{extension}\"")
                GeneralUtilities.ensure_directory_does_not_exist(target_folder_unextracted)
            GeneralUtilities.assert_folder_exists(target_folder_extracted)
            executable=[f for f in GeneralUtilities.get_all_files_of_folder(target_folder_extracted) if os.path.basename(f).startswith("trufflehog")][0]
            return executable

        result=dict[str,str]()
        result["Windows"]=download_and_extract("Windows", "windows", "tar.gz")
        result["Linux"]=download_and_extract("Linux", "linux", "tar.gz")
        result["MacOS"]=download_and_extract("MacOS", "darwin", "tar.gz")
        return result

    @GeneralUtilities.check_arguments
    def __check_for_tasks_which_will_be_overwritten(self, repository_folder: str) -> None:
        """Asserts that there is no task in the existing taskfile which would be lost when the taskfile is re-generated from the code-workspace-file."""
        task_file: str = os.path.join(repository_folder, "Taskfile.yml")
        if not os.path.isfile(task_file):
            return
        task_file_content = yaml.safe_load(GeneralUtilities.read_text_from_file(task_file))
        if not isinstance(task_file_content, dict):
            return
        existing_tasks = task_file_content.get("tasks")
        if not isinstance(existing_tasks, dict):
            return
        workspace_file: str = self.__sc.find_file_by_extension(repository_folder, "code-workspace")
        task_labels_in_workspace_file: set[str] = set(task.label for task in self.__sc.parse_tasks_from_codeworkspace_file(workspace_file))
        for task_name in existing_tasks.keys():
            GeneralUtilities.assert_condition(str(task_name) in task_labels_in_workspace_file, f"The task \"{task_name}\" in the taskfile \"{task_file}\" is not defined in the code-workspace-file \"{workspace_file}\" and would be deleted when re-generating the taskfile based on the code-workspace file. Add the task to the code-workspace file to prevent this error.")

    @GeneralUtilities.check_arguments
    def generate_tasksfile_from_workspace_file(self, repository_folder: str, append_cli_args_at_end: bool = False) -> None:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        if self.__sc.program_runner.will_be_executed_locally():  # works only locally, but much more performant than always running an external program
            self.__sc.log.log("Generate taskfile from code-workspace-file...")
            self.__check_for_tasks_which_will_be_overwritten(repository_folder)
            self.__sc.assert_is_git_repository(repository_folder)
            workspace_file: str = self.__sc.find_file_by_extension(repository_folder, "code-workspace")
            task_file: str = repository_folder + "/Taskfile.yml"
            lines: list[str] = [
                "version: '3'", GeneralUtilities.empty_string,
                "tasks:", GeneralUtilities.empty_string,
            ]
            tasks = self.__sc.parse_tasks_from_codeworkspace_file(workspace_file)
            tasks.sort(key=lambda task: task.label, reverse=False) 
            for t in tasks:
                task:VSCodeWorkspaceShellTask = t
                lines.append(f"  {GeneralUtilities.escape_yaml_property_value(task.label)}:")
                if task.description is not None:
                    lines.append(f'    desc: "{GeneralUtilities.escape_yaml_string_value(task.description)}"')
                lines.append('    silent: true')
                if task.work_dir is not None:
                    lines.append(f'    dir: "{GeneralUtilities.escape_yaml_string_value(task.work_dir)}"')
                lines.append("    cmds:")
                command=GeneralUtilities.escape_yaml_string_value(task.command)
                if task.allow_custom_arguments:
                    command=command+" {{.CLI_ARGS}}"
                lines.append(f'      - "{command}"')
                if task.aliases!=None and len(task.aliases) > 0:
                    lines.append("    aliases:")
                    for alias in task.aliases:
                        lines.append(f'      - {GeneralUtilities.escape_yaml_property_value(alias)}')
                lines.append(GeneralUtilities.empty_string)
            self.__sc.set_file_content(task_file, "\n".join(lines))
        else:
            self.__sc.run_program("scgeneratetaskfilefromworkspacefile", f"--repositoryfolder {repository_folder}")

    @GeneralUtilities.check_arguments
    def ensure_androidappbundletool_is_available(self, target_folder: str,enforce_update:bool) -> str:
        return self.ensure_file_from_github_assets_is_available_with_retry( "google", "bundletool", "AndroidAppBundleTool", "bundletool.jar", lambda latest_version: f"bundletool-all-{latest_version}.jar",enforce_update=enforce_update)

    @GeneralUtilities.check_arguments
    def ensure_mediamtx_is_available(self, target_folder: str,enforce_update:bool) -> None:
        for architecture in [Platform.Windows_AMD64, Platform.Linux_AMD64, Platform.Linux_ARM64, Platform.MacOS_ARM64]:
            resource_name: str = f"MediaMTX_{GeneralUtilities.platform_to_dash_str(architecture)}"
            resource_folder: str = os.path.join(target_folder, "Other", "Resources", resource_name)
            target_folder_extracted = os.path.join(resource_folder, "MediaMTX")
            update:bool=not os.path.isdir(target_folder_extracted) or GeneralUtilities.folder_is_empty(target_folder_extracted) or enforce_update
            if update:
                global_cache_file = self.__ensure_mediamtx_archive_in_global_cache(architecture, enforce_update)
                extension: str = self.__get_mediamtx_archive_extension(architecture)
                GeneralUtilities.ensure_folder_exists_and_is_empty(target_folder_extracted)
                if extension == "zip":
                    with zipfile.ZipFile(global_cache_file, 'r') as zip_ref:
                        zip_ref.extractall(target_folder_extracted)
                elif extension == "tar.gz":
                    with tarfile.open(global_cache_file, "r:gz") as tar:
                        tar.extractall(path=target_folder_extracted)
                else:
                    raise ValueError(f"Unknown extension: \"{extension}\"")

    @GeneralUtilities.check_arguments
    def __get_mediamtx_platform_str(self, architecture: Platform) -> str:
        match architecture:
            case Platform.Windows_AMD64:
                return "windows_amd64"
            case Platform.Linux_ARM64:
                return "linux_arm64"
            case Platform.Linux_AMD64:
                return "linux_amd64"
            case Platform.MacOS_ARM64:
                return "darwin_arm64"
            case _:
                raise ValueError(f"Unknown platform: {str(architecture)}")

    @GeneralUtilities.check_arguments
    def __get_mediamtx_archive_extension(self, architecture: Platform) -> str:
        if architecture == Platform.Windows_AMD64:
            return "zip"
        return "tar.gz"

    @GeneralUtilities.check_arguments
    def __ensure_mediamtx_archive_in_global_cache(self, architecture: Platform, enforce_update: bool) -> str:
        platform_str: str = self.__get_mediamtx_platform_str(architecture)
        extension: str = self.__get_mediamtx_archive_extension(architecture)
        resource_filename_name_remote: str = f"mediamtx_{platform_str}.{extension}"
        resource_name_local: str = f"MediaMTCX_{platform_str}"
        global_cache_file = os.path.join(self.__sc.get_global_cache_folder(), "Tools", resource_name_local, resource_filename_name_remote)
        if (not os.path.isfile(global_cache_file)) or enforce_update:
            self.ensure_file_from_github_assets_is_available_with_retry("bluenviron", "mediamtx", resource_name_local, resource_filename_name_remote, lambda latest_version: f"mediamtx_{latest_version}_{platform_str}.{extension}", enforce_update=enforce_update)
            GeneralUtilities.assert_file_exists(global_cache_file)
        return global_cache_file
 
    @GeneralUtilities.check_arguments
    def clone_repository_as_resource(self, local_repository_folder: str, remote_repository_link: str, resource_name: str, repository_subname: str = None,use_cache:bool=True) -> None:
        self.__sc.log.log(f'Clone resource {resource_name}...')
        resrepo_commit_id_folder: str = os.path.join(local_repository_folder, "Other", "Resources", f"{resource_name}Version")
        resrepo_commit_id_file: str = os.path.join(resrepo_commit_id_folder, f"{resource_name}Version.txt")
        latest_version: str = GeneralUtilities.read_text_from_file(resrepo_commit_id_file)
        resrepo_data_folder: str = os.path.join(local_repository_folder, "Other", "Resources", resource_name).replace("\\", "/")
        current_version: str = None
        resrepo_data_version: str = os.path.join(resrepo_data_folder, f"{resource_name}Version.txt")
        if os.path.isdir(resrepo_data_folder):
            if os.path.isfile(resrepo_data_version):
                current_version = GeneralUtilities.read_text_from_file(resrepo_data_version)
        if (current_version is None) or (current_version != latest_version):
            target_folder: str = resrepo_data_folder
            if repository_subname is not None:
                target_folder = f"{resrepo_data_folder}/{repository_subname}"
            
            update:bool=not os.path.isdir(target_folder) or GeneralUtilities.folder_is_empty(target_folder) or not use_cache
            if update:
                self.__sc.log.log(f"Clone {remote_repository_link} as resource...", LogLevel.Information)
                GeneralUtilities.ensure_folder_exists_and_is_empty(target_folder)
                self.__sc.run_program("git", f"clone --recurse-submodules {remote_repository_link} {target_folder}")
                self.__sc.run_program("git", f"checkout {latest_version}", target_folder)
                GeneralUtilities.write_text_to_file(resrepo_data_version, latest_version)

                git_folders: list[str] = []
                git_files: list[str] = []
                for dirpath, dirnames, filenames in os.walk(target_folder):
                    for dirname in dirnames:
                        if dirname == ".git":
                            full_path = os.path.join(dirpath, dirname)
                            git_folders.append(full_path)
                    for filename in filenames:
                        if filename == ".git":
                            full_path = os.path.join(dirpath, filename)
                            git_files.append(full_path)
                for git_folder in git_folders:
                    if os.path.isdir(git_folder):
                        GeneralUtilities.ensure_directory_does_not_exist(git_folder)
                for git_file in git_files:
                    if os.path.isdir(git_file):
                        GeneralUtilities.ensure_file_does_not_exist(git_file)

    @GeneralUtilities.check_arguments
    def ensure_certificate_authority_for_development_purposes_is_generated(self, product_folder: str):
        product_name: str = self.get_product_name(product_folder)
        now = GeneralUtilities.get_now()
        ca_name = f"{product_name}CA_{now.year:04}{now.month:02}{now.day:02}{now.hour:02}{now.min:02}{now.second:02}"
        ca_folder = os.path.join(product_folder, "Other", "Resources", "CA")
        generate_certificate = True
        if os.path.isdir(ca_folder):
            ca_files = [file for file in GeneralUtilities.get_direct_files_of_folder(ca_folder) if file.endswith(".crt")]
            if len(ca_files) > 0:
                ca_file = ca_files[-1]  # pylint:disable=unused-variable
                certificate_is_valid = True  # TODO check if certificate is really valid
                generate_certificate = not certificate_is_valid
        if generate_certificate:
            self.__sc.generate_certificate_authority(ca_folder, ca_name, "DE", "SubjST", "SubjL", "SubjO", "SubjOU")
        # TODO add switch to auto-install the script if desired
        # for windows: powershell Import-Certificate -FilePath MyProjectCA_20241121000236.crt -CertStoreLocation 'Cert:\CurrentUser\Root'
        # for linux: (TODO)

    @GeneralUtilities.check_arguments
    def generate_certificate_for_development_purposes_for_product(self, repository_folder: str):
        self.__sc.assert_is_git_repository(repository_folder)
        product_name = self.get_product_name(repository_folder)
        ca_folder: str = os.path.join(repository_folder, "Other", "Resources", "CA")
        self.__generate_certificate_for_development_purposes(product_name, os.path.join(repository_folder, "Other", "Resources"), ca_folder, None)

    @GeneralUtilities.check_arguments
    def __generate_certificate_for_development_purposes(self, service_name: str, resources_folder: str, ca_folder: str, domain: str = None):
        if domain is None:
            domain = f"{service_name}.test.local"
        domain = domain.lower()
        resource_name: str = "DevelopmentCertificate"
        certificate_folder: str = os.path.join(resources_folder, resource_name)

        resource_content_filename: str = service_name+resource_name
        #the certificate-files are named after resource_content_filename and not after the domain (see the calls of
        #generate_certificate and sign_certificate below), so the existence-check has to use that name as well. With the
        #domain as the name it never found an existing certificate and therefore generated a new one on every run.
        certificate_file = os.path.join(certificate_folder, f"{resource_content_filename}.crt")
        unsignedcertificate_file = os.path.join(certificate_folder, f"{domain}.unsigned.crt")
        certificate_exists = os.path.exists(certificate_file)
        if certificate_exists:
            certificate_expired = GeneralUtilities.certificate_is_expired(certificate_file)
            generate_new_certificate = certificate_expired
        else:
            generate_new_certificate = True
        if generate_new_certificate:
            GeneralUtilities.ensure_directory_does_not_exist(certificate_folder)
            GeneralUtilities.ensure_directory_exists(certificate_folder)
            self.__sc.log.log("Generate TLS-certificate for development-purposes...")
            self.__sc.generate_certificate(certificate_folder, domain, resource_content_filename, "DE", "SubjST", "SubjL", "SubjO", "SubjOU")
            self.__sc.generate_certificate_sign_request(certificate_folder, domain, resource_content_filename, "DE", "SubjST", "SubjL", "SubjO", "SubjOU")
            ca_name = os.path.basename(self.__sc.find_last_file_by_extension(ca_folder, "crt"))[:-4]
            self.__sc.sign_certificate(certificate_folder, ca_folder, ca_name, domain, resource_content_filename)
            GeneralUtilities.ensure_file_does_not_exist(unsignedcertificate_file)
            self.__sc.log.log("Finished generating TLS-certificate for development-purposes...",LogLevel.Debug)

 
    @GeneralUtilities.check_arguments
    def do_npm_install(self, package_json_folder: str, npm_force: bool,use_cache:bool) -> None:
        """Installs the npm-dependencies of the package.json in package_json_folder (using epew, which must be available).
        Side-effects: the package-lock.json is updated and node_modules is recreated; a marker-file ".sc_install_fingerprint" is
        written into node_modules. If use_cache is set and node_modules was installed before for the same fingerprint (see
        get_npm_install_fingerprint), nothing is done.
        npm_force passes "--force" to every npm-call, which also hides dependency-conflicts instead of reporting them."""
        target_folder:str=os.path.join(package_json_folder,"node_modules")
        fingerprint_marker_file:str=os.path.join(target_folder,".sc_install_fingerprint")
        cache_is_reusable:bool=os.path.isdir(target_folder) \
            and not GeneralUtilities.folder_is_empty(target_folder) \
            and os.path.isfile(fingerprint_marker_file) \
            and GeneralUtilities.read_text_from_file(fingerprint_marker_file).strip()==self.get_npm_install_fingerprint(package_json_folder)
        update:bool=not (use_cache and cache_is_reusable)
        if update:
            self.__sc.log.log("Do npm-install...")
            argument1 = "install"
            if npm_force:
                argument1 = f"{argument1} --force"
            self.__sc.run_with_epew("npm", argument1, package_json_folder)

            argument2 = "install --package-lock-only"
            if npm_force:
                argument2 = f"{argument2} --force"
            self.__sc.run_with_epew("npm", argument2, package_json_folder)

            argument3 = "clean-install"
            if npm_force:
                argument3 = f"{argument3} --force"
            self.__sc.run_with_epew("npm", argument3, package_json_folder)

            # 'npm clean-install' recreates node_modules and the npm-calls above may rewrite package-lock.json,
            # so the fingerprint-marker must be calculated and written afterwards.
            GeneralUtilities.write_text_to_file(fingerprint_marker_file, self.get_npm_install_fingerprint(package_json_folder))

    @GeneralUtilities.check_arguments
    def get_npm_install_fingerprint(self, package_json_folder: str) -> str:
        """Returns a value which identifies for which state node_modules in package_json_folder would be installed by do_npm_install.
        It consists of the current platform and the sha256-hashes of package.json and (if it exists) package-lock.json."""
        # node_modules holds platform-specific native binaries (esbuild, rollup, lightningcss, swc, ...) which
        # get installed only for the current host-platform. When node_modules is cached/shared between build-hosts
        # of different platforms (e.g. a Windows-native build via 'scbuildcodeunits' followed by a build inside a
        # mounted Linux-container via 'scbuildcodeunitsc') the cached node_modules contains the binaries for the
        # foreign platform and lacks the ones for the current platform, which breaks the build. Therefore the platform
        # is part of the fingerprint.
        # The dependency-files are part of the fingerprint too, because otherwise a cached node_modules would still be
        # reused after the dependencies were changed (e.g. by an update of a package-version), so the build would run
        # with the outdated packages of the previous install.
        current_platform:str=f"{sys.platform}-{platform.machine().lower()}"
        fingerprint_parts:list[str]=[current_platform]
        for dependency_file_name in ["package.json","package-lock.json"]:
            dependency_file:str=os.path.join(package_json_folder,dependency_file_name)
            if os.path.isfile(dependency_file):
                fingerprint_parts.append(f"{dependency_file_name}:{GeneralUtilities.get_sha256_of_file(dependency_file)}")
        return ";".join(fingerprint_parts)

    @staticmethod
    @GeneralUtilities.check_arguments
    def sort_reference_folder(folder1: str, folder2: str) -> int:
        """Returns a value greater than 0 if and only if folder1 has a base-folder-name with a higher version than the base-folder-name of folder2.
        Returns a value lower than 0 if and only if folder1 has a base-folder-name with a lower version than the base-folder-name of folder2.
        Returns 0 if both values are equal."""
        if (folder1 == folder2):
            return 0

        version_identifier_1 = os.path.basename(folder1)
        if version_identifier_1 == "Latest":
            return -1
        version_identifier_1 = version_identifier_1[1:]

        version_identifier_2 = os.path.basename(folder2)
        if version_identifier_2 == "Latest":
            return 1
        version_identifier_2 = version_identifier_2[1:]

        if version.parse(version_identifier_1) < version.parse(version_identifier_2):
            return -1
        elif version.parse(version_identifier_1) > version.parse(version_identifier_2):
            return 1
        else:
            return 0

    @GeneralUtilities.check_arguments
    def t4_transform(self, codeunit_folder: str, ignore_git_ignored_files: bool ,use_cache:bool):
        grylib_dll:str=self.ensure_grylibrary_is_available(not use_cache)
        repository_folder: str = os.path.dirname(codeunit_folder)
        codeunitname: str = os.path.basename(codeunit_folder)
        codeunit_folder = os.path.join(repository_folder, codeunitname)
        for search_result in Path(codeunit_folder).glob('**/*.tt'):
            tt_file = str(search_result)
            relative_path_to_tt_file_from_repository = str(Path(tt_file).relative_to(repository_folder))
            if (not ignore_git_ignored_files) or (ignore_git_ignored_files and not self.__sc.file_is_git_ignored(relative_path_to_tt_file_from_repository, repository_folder)):
                relative_path_to_tt_file_from_codeunit_file = str(Path(tt_file).relative_to(codeunit_folder))
                argument = [f"--parameter=repositoryFolder={repository_folder}", f"--parameter=codeUnitName={codeunitname}", f"--parameter=gryLibraryDLLFile={grylib_dll}", relative_path_to_tt_file_from_codeunit_file]
                self.__sc.run_program_argsasarray("t4", argument, codeunit_folder)

    @GeneralUtilities.check_arguments
    def ensure_grylibrary_is_available(self, enforce_update:bool) -> str:
        """Ensures that the GRYLibrary which the t4-transformation uses is available in the global cache and returns the path of
        its dll-file.
        The latest release is only looked up (which requires a call of the GitHub-API) if the library has to be downloaded, so a
        warmed cache (see download_grylibrary) does not need the GitHub-API at all."""
        grylibrary_folder =os.path.join( self.__sc.get_global_cache_folder(),"Tools","GRYLibrary")
        #the artifacts-archive of a GRYLibrary-release contains the folder "GRYLibrary" as root-folder
        grylibrary_dll_file = os.path.join(grylibrary_folder, "GRYLibrary", "BuildResult_DotNet_win-x64", "GRYLibrary.dll")
        if enforce_update or not os.path.isfile(grylibrary_dll_file):
            self.__sc.log.log("Download GRYLibrary to global cache...",LogLevel.Information)
            grylibrary_latest_tag = self.get_tag_of_latest_github_release("anionDevelopment", "GRYLibrary")
            GeneralUtilities.assert_condition(grylibrary_latest_tag.startswith("v"), f"The tag '{grylibrary_latest_tag}' of the latest GRYLibrary-release does not have the expected format 'v<version>'.")
            grylibrary_latest_version = grylibrary_latest_tag[1:]
            GeneralUtilities.ensure_directory_does_not_exist(grylibrary_folder)
            GeneralUtilities.ensure_directory_exists(grylibrary_folder)
            archive_name = f"GRYLibrary_Artifacts_v{grylibrary_latest_version}.zip"
            archive_download_link = f"https://github.com/anionDevelopment/GRYLibrary/releases/download/{grylibrary_latest_tag}/{archive_name}"
            archive_file = os.path.join(grylibrary_folder, archive_name)
            urllib.request.urlretrieve(archive_download_link, archive_file)
            with zipfile.ZipFile(archive_file, 'r') as zip_ref:
                zip_ref.extractall(grylibrary_folder)
            GeneralUtilities.ensure_file_does_not_exist(archive_file)
            GeneralUtilities.assert_file_exists(grylibrary_dll_file)
        return grylibrary_dll_file
    
    @GeneralUtilities.check_arguments
    def ensure_ffmpeg_is_available(self, codeunit_folder: str,use_cache:bool) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        ffmpeg_folder = os.path.join(codeunit_folder, "Other", "Resources", "FFMPEG")
        internet_connection_is_available = GeneralUtilities.internet_connection_is_available()
        exe_file = f"{ffmpeg_folder}/ffmpeg.exe"
        exe_file_exists = os.path.isfile(exe_file)
        update:bool=(not exe_file_exists) or (not use_cache)
        if update:
            if internet_connection_is_available:  # Load/Update
                GeneralUtilities.ensure_directory_does_not_exist(ffmpeg_folder)
                GeneralUtilities.ensure_directory_exists(ffmpeg_folder)
                ffmpeg_temp_folder = ffmpeg_folder+"Temp"
                GeneralUtilities.ensure_directory_does_not_exist(ffmpeg_temp_folder)
                GeneralUtilities.ensure_directory_exists(ffmpeg_temp_folder)
                zip_file_on_disk = os.path.join(ffmpeg_temp_folder, "ffmpeg.zip")
                original_zip_filename = "ffmpeg-master-latest-win64-gpl-shared"
                #TODO make version configurable instead of always using "latest"
                zip_link = f"https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/{original_zip_filename}.zip"
                urllib.request.urlretrieve(zip_link, zip_file_on_disk)
                shutil.unpack_archive(zip_file_on_disk, ffmpeg_temp_folder)
                bin_folder_source = os.path.join(ffmpeg_temp_folder, "ffmpeg-master-latest-win64-gpl-shared/bin")
                bin_folder_target = ffmpeg_folder
                GeneralUtilities.copy_content_of_folder(bin_folder_source, bin_folder_target)
                GeneralUtilities.ensure_directory_does_not_exist(ffmpeg_temp_folder)
            else:
                if exe_file_exists:
                    self.__sc.log.log("Can not check for updates of FFMPEG due to missing internet-connection.")
                else:
                    raise ValueError("Can not download FFMPEG.")

    @GeneralUtilities.check_arguments
    def set_constants_for_certificate_private_information(self, codeunit_folder: str) -> None:
        """Expects a certificate-resource and generates a constant for its sensitive information in hex-format"""
        self.assert_is_codeunit_folder(codeunit_folder)
        repository_folder:str=GeneralUtilities.resolve_relative_path("..",codeunit_folder)
        product_name:str=self.get_product_name(repository_folder)
        resource_name: str = "DevelopmentCertificate"
        filename: str = product_name+"DevelopmentCertificate"
        self.generate_constant_from_resource_by_filename(codeunit_folder, resource_name, f"{filename}.pfx", "PFX")
        self.generate_constant_from_resource_by_filename(codeunit_folder, resource_name, f"{filename}.password", "Password")

    @GeneralUtilities.check_arguments
    def generate_constant_from_resource_by_filename(self, codeunit_folder: str, resource_name: str, filename: str, constant_name: str) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        certificate_resource_folder = GeneralUtilities.resolve_relative_path(f"Other/Resources/{resource_name}", codeunit_folder)
        resource_file = os.path.join(certificate_resource_folder, filename)
        resource_file_content = GeneralUtilities.read_binary_from_file(resource_file)
        resource_file_as_hex = resource_file_content.hex()
        self.set_constant(codeunit_folder, f"{resource_name}{constant_name}Hex", resource_file_as_hex)

    @GeneralUtilities.check_arguments
    def get_resource_from_global_resource(self, codeunit_folder: str, resource_name: str):
        repository_folder: str = GeneralUtilities.resolve_relative_path("..", codeunit_folder)
        source_folder: str = os.path.join(repository_folder, "Other", "Resources", resource_name)
        target_folder: str = os.path.join(codeunit_folder, "Other", "Resources", resource_name)
        GeneralUtilities.ensure_folder_exists_and_is_empty(target_folder)
        GeneralUtilities.copy_content_of_folder(source_folder, target_folder)


    @GeneralUtilities.check_arguments
    def convert_jacoco_report_to_cobertura_report(self, jacoco_file: str, cobertura_file: str, package_name: str, codeunit_folder: str, source_folders_relative_to_codeunit: list[str]) -> None:
        """Converts a coverage-report in the jacoco-format into a coverage-report in the cobertura-format.
        This is required because the tools of the jvm-ecosystem write jacoco-reports while the further processing of a
        coverage-report (the check of the coverage-threshold, the html-report and the badges) expects the cobertura-format.
        The resulting report contains exactly one package (named package_name) and the filename of each class is relative
        to the codeunit-folder, which is what the further processing expects. source_folders_relative_to_codeunit contains
        the source-folders in which the source-files of the report are searched (for example the main- and the test-source-folder);
        the first folder which actually contains the file wins, and a file which does not exist in any of them is skipped."""
        GeneralUtilities.assert_file_exists(jacoco_file)
        jacoco_root = etree.parse(jacoco_file).getroot()
        coverage_element = etree.Element("coverage")
        sources_element = etree.SubElement(coverage_element, "sources")
        etree.SubElement(sources_element, "source").text = codeunit_folder.replace("\\", "/")
        packages_element = etree.SubElement(coverage_element, "packages")
        package_element = etree.SubElement(packages_element, "package", name=package_name)
        classes_element = etree.SubElement(package_element, "classes")
        for jacoco_package in jacoco_root.findall("./package"):
            package_path = jacoco_package.get("name")  # jacoco writes the package as path, for example "com/example"
            for jacoco_sourcefile in jacoco_package.findall("./sourcefile"):
                sourcefile_name = jacoco_sourcefile.get("name")
                relative_file: str = None
                for source_folder in source_folders_relative_to_codeunit:
                    candidate = f"{source_folder}/{package_path}/{sourcefile_name}"
                    if os.path.isfile(os.path.join(codeunit_folder, candidate)):
                        relative_file = candidate
                        break
                if relative_file is None:
                    # A sourcefile which does not exist in any of the given source-folders is generated code or belongs to
                    # another codeunit. Keeping it would let the further processing fail when it verifies that every file
                    # of the report exists, so it is left out here where the reason for it is known.
                    self.__sc.log.log(f"Sourcefile \"{package_path}/{sourcefile_name}\" of the jacoco-report was not found in the codeunit and is therefore not part of the cobertura-report.", LogLevel.Debug)
                    continue
                class_element = etree.SubElement(classes_element, "class", name=sourcefile_name, filename=relative_file)
                etree.SubElement(class_element, "methods")
                lines_element = etree.SubElement(class_element, "lines")
                for jacoco_line in jacoco_sourcefile.findall("./line"):
                    covered_instructions = int(jacoco_line.get("ci", "0"))
                    covered_branches = int(jacoco_line.get("cb", "0"))
                    missed_branches = int(jacoco_line.get("mb", "0"))
                    amount_of_branches = covered_branches+missed_branches
                    line_element = etree.SubElement(lines_element, "line", number=jacoco_line.get("nr"), hits=str(covered_instructions))
                    if 0 < amount_of_branches:
                        line_element.set("branch", "true")
                        line_element.set("condition-coverage", f"{round(covered_branches/amount_of_branches*100)}% ({covered_branches}/{amount_of_branches})")
                    else:
                        line_element.set("branch", "false")
        GeneralUtilities.ensure_directory_exists(os.path.dirname(cobertura_file))
        etree.ElementTree(coverage_element).write(cobertura_file, pretty_print=True, xml_declaration=True, encoding="UTF-8")
        self.calculate_entire_line_rate(cobertura_file)

    @GeneralUtilities.check_arguments
    def convert_go_coverprofile_to_cobertura_report(self, coverprofile_file: str, cobertura_file: str, package_name: str, codeunit_folder: str, go_module_name: str, source_folder_relative_to_codeunit: str) -> None:
        """Converts a coverage-report in the coverprofile-format which "go test -coverprofile" writes into a
        coverage-report in the cobertura-format.
        The conversion is done here instead of by a third-party-tool because such a tool would have to be installed
        during the build (which makes the build depend on the state of a foreign repository at that moment) and because
        the tools for it read their input from stdin, which is not available on every platform in the same way.
        A line of a coverprofile-file looks like "<go-module>/<file>:<startline>.<startcolumn>,<endline>.<endcolumn> <amount-of-statements> <amount-of-executions>"
        and describes a block of statements, so every line of such a block gets the amount of executions of its block.
        If a line is covered by several blocks then the highest amount of executions wins, because the line was executed
        as soon as one of the blocks containing it was executed."""
        GeneralUtilities.assert_file_exists(coverprofile_file)
        hits_per_file: dict[str, dict[int, int]] = {}
        for line in GeneralUtilities.read_lines_from_file(coverprofile_file):
            stripped_line = line.strip()
            if not GeneralUtilities.string_has_content(stripped_line) or stripped_line.startswith("mode:"):
                continue
            match = re.match(r"^(.+):(\d+)\.\d+,(\d+)\.\d+ \d+ (\d+)$", stripped_line)
            GeneralUtilities.assert_condition(match is not None, f'Unparsable line in the coverprofile-file: "{stripped_line}"')
            file_in_module = match.group(1)
            if file_in_module.startswith(f"{go_module_name}/"):
                file_in_module = file_in_module[len(go_module_name)+1:]
            relative_file = f"{source_folder_relative_to_codeunit}/{file_in_module}"
            if not os.path.isfile(os.path.join(codeunit_folder, relative_file)):
                self.__sc.log.log(f'File "{relative_file}" of the coverprofile-file was not found in the codeunit and is therefore not part of the cobertura-report.', LogLevel.Debug)
                continue
            hits_of_file = hits_per_file.setdefault(relative_file, {})
            amount_of_executions = int(match.group(4))
            for line_number in range(int(match.group(2)), int(match.group(3))+1):
                hits_of_file[line_number] = max(hits_of_file.get(line_number, 0), amount_of_executions)
        coverage_element = etree.Element("coverage")
        sources_element = etree.SubElement(coverage_element, "sources")
        etree.SubElement(sources_element, "source").text = codeunit_folder.replace("\\", "/")
        packages_element = etree.SubElement(coverage_element, "packages")
        package_element = etree.SubElement(packages_element, "package", name=package_name)
        classes_element = etree.SubElement(package_element, "classes")
        for relative_file, hits_of_file in sorted(hits_per_file.items()):
            class_element = etree.SubElement(classes_element, "class", name=os.path.basename(relative_file), filename=relative_file)
            etree.SubElement(class_element, "methods")
            lines_element = etree.SubElement(class_element, "lines")
            for line_number, hits in sorted(hits_of_file.items()):
                etree.SubElement(lines_element, "line", number=str(line_number), hits=str(hits), branch="false")
        GeneralUtilities.ensure_directory_exists(os.path.dirname(cobertura_file))
        etree.ElementTree(coverage_element).write(cobertura_file, pretty_print=True, xml_declaration=True, encoding="UTF-8")
        self.calculate_entire_line_rate(cobertura_file)

    @GeneralUtilities.check_arguments
    def merge_packages(self,coverage_file:str,package_name:str) -> None:
        tree = etree.parse(coverage_file)
        root = tree.getroot()
        packages = root.findall("./packages/package")
        all_classes = []
        for pkg in packages:
            pkg_name:str=pkg.get("name")
            if len(packages)==1 or ( pkg_name==package_name or pkg_name.startswith(f"{package_name}.")):
                classes = pkg.find("classes")
                if classes is not None:
                    all_classes.extend(classes.findall("class"))
        new_package = etree.Element("package", name=package_name)
        new_classes = etree.SubElement(new_package, "classes")
        for cls in all_classes:
            new_classes.append(cls)
        packages_node = root.find("./packages")
        packages_node.clear()
        packages_node.append(new_package)
        tree.write(coverage_file, pretty_print=True, xml_declaration=True, encoding="UTF-8")
        self.calculate_entire_line_rate(coverage_file)

    
    @GeneralUtilities.check_arguments
    def calculate_entire_line_rate(self,coverage_file:str) -> None:
        tree = etree.parse(coverage_file)
        root = tree.getroot()
        package = root.find("./packages/package")
        if package is None:
            raise RuntimeError("No <package>-Element found")

        line_elements = package.findall(".//line")

        amount_of_lines = 0
        amount_of_hit_lines = 0

        for line in line_elements:
            amount_of_lines += 1
            hits = int(line.get("hits", "0"))
            if hits > 0:
                amount_of_hit_lines += 1
        line_rate = amount_of_hit_lines / amount_of_lines if amount_of_lines > 0 else 0.0
        package.set("line-rate", str(line_rate))
        tree.write(coverage_file, pretty_print=True, xml_declaration=True, encoding="UTF-8")


    @GeneralUtilities.check_arguments
    def generate_api_client_from_dependent_codeunit_with_default_properties(self, codeunit_folder:str, name_of_api_providing_codeunit: str, target_subfolder_in_codeunit: str,language:str,use_cache:bool) -> None:
        self.generate_api_client_from_dependent_codeunit(codeunit_folder,name_of_api_providing_codeunit,target_subfolder_in_codeunit,language,use_cache,["models","apis"])

    @GeneralUtilities.check_arguments
    def generate_api_client_from_dependent_codeunit(self, codeunit_folder:str, name_of_api_providing_codeunit: str, target_subfolder_in_codeunit: str,language:str,use_cache:bool,properties:list[str]) -> None:
        openapigenerator_jar_file = self.ensure_openapigenerator_is_available(use_cache, os.path.dirname(codeunit_folder))
        openapi_spec_file = os.path.join(codeunit_folder, "Other", "Resources", "DependentCodeUnits", name_of_api_providing_codeunit, "APISpecification", f"{name_of_api_providing_codeunit}.latest.api.json")
        target_folder = os.path.join(codeunit_folder, target_subfolder_in_codeunit)
        GeneralUtilities.ensure_folder_exists_and_is_empty(target_folder)
        argument=f'-jar {openapigenerator_jar_file} generate -i {openapi_spec_file} -g {language} -o {target_folder}'
        for property_value in properties:
            argument=f"{argument} --global-property {property_value}"
        self.__sc.run_program("java",argument , codeunit_folder)

    @GeneralUtilities.check_arguments
    def replace_version_in_packagejson_file(self, packagejson_file: str, codeunit_version: str) -> None:
        encoding = "utf-8"
        with open(packagejson_file, encoding=encoding) as f:
            data = json.load(f)
        data['version'] = codeunit_version
        with open(packagejson_file, 'w', encoding=encoding) as f:
            json.dump(data, f, indent=2)
        GeneralUtilities.write_text_to_file(packagejson_file, GeneralUtilities.read_text_from_file(packagejson_file).replace("\r", ""))

    @GeneralUtilities.check_arguments
    def ensure_openapigenerator_is_available(self, use_cache: bool, repository_folder: str = None) -> str:
        openapigenerator_folder = os.path.join(self.__sc.get_global_cache_folder(), "Tools", "OpenAPIGenerator")
        filename = "open-api-generator.jar"
        jar_file = f"{openapigenerator_folder}/{filename}"
        cache_version_file = os.path.join(openapigenerator_folder, "Version.txt")
        # Resolve the desired version from the repo's Version.txt (analogous to PlantUML).
        pinned_version: str = None
        if repository_folder is not None:
            pinned_version = self.get_latest_version_of_openapigenerator(repository_folder)
        # Read what version is currently in the cache.
        cached_version: str = None
        if os.path.isfile(cache_version_file):
            cached_version = GeneralUtilities.read_text_from_file(cache_version_file).strip()
        jar_file_exists = os.path.isfile(jar_file)
        # Mismatch: a different version is pinned than what's cached — drop the cache so the right one gets downloaded.
        if pinned_version is not None and cached_version is not None and cached_version != pinned_version:
            self.__sc.log.log(f"Cached OpenAPIGenerator version is '{cached_version}' but pinned version is '{pinned_version}'. Removing cache and re-downloading.", LogLevel.Information)
            GeneralUtilities.ensure_directory_does_not_exist(openapigenerator_folder)
            jar_file_exists = False
            cached_version = None
        # Untrusted cache: a jar exists but has no version-marker (e.g. downloaded by an older ScriptCollection-version).
        # Its actual version is unknown, so it cannot be matched against the pinned version — drop it and re-download.
        if pinned_version is not None and cached_version is None and jar_file_exists:
            self.__sc.log.log(f"Cached OpenAPIGenerator-jar has no version-marker and can not be trusted. Removing cache and re-downloading pinned version '{pinned_version}'.", LogLevel.Information)
            GeneralUtilities.ensure_directory_does_not_exist(openapigenerator_folder)
            jar_file_exists = False
        # Caller explicitly asked to bypass the cache.
        if not use_cache:
            GeneralUtilities.ensure_directory_does_not_exist(openapigenerator_folder)
            jar_file_exists = False
            cached_version = None
        if not jar_file_exists:
            self.__sc.log.log("Download OpenAPIGeneratorCLI...", LogLevel.Debug)
            if pinned_version is None:
                # No repository-specific version is pinned. This happens when the global cache is warmed
                # without a repository-context (e.g. scdownloadcacheabletools in a build-image). Fall back
                # to the default version that ships with the ScriptCollection-package instead of failing.
                # Actual codeunit-builds always pass a repository_folder and therefore use the version
                # pinned in their own '<repo>/Other/Resources/Dependencies/OpenAPIGenerator/Version.txt'.
                pinned_version = self.get_default_openapigenerator_version()
                self.__sc.log.log(f"No repository-specific OpenAPIGenerator version pinned; falling back to default version '{pinned_version}'.", LogLevel.Debug)
            version_to_download = pinned_version
            download_link = f"https://repo1.maven.org/maven2/org/openapitools/openapi-generator-cli/{version_to_download}/openapi-generator-cli-{version_to_download}.jar"
            GeneralUtilities.ensure_directory_exists(openapigenerator_folder)
            urllib.request.urlretrieve(download_link, jar_file)
            GeneralUtilities.write_text_to_file(cache_version_file, version_to_download)
        GeneralUtilities.assert_file_exists(jar_file)
        return jar_file

    @GeneralUtilities.check_arguments
    def standardized_tasks_update_version_in_docker_examples_if_available(self, codeunit_folder:str, codeunit_version:str) -> None:
        codeunit_name = os.path.basename(codeunit_folder)
        codeunit_name_lower = codeunit_name.lower()
        examples_folder = GeneralUtilities.resolve_relative_path("Other/Reference/ReferenceContent/Examples", codeunit_folder)
        if os.path.isdir(examples_folder):
            for example_folder in GeneralUtilities.get_direct_folders_of_folder(examples_folder):
                docker_compose_file = os.path.join(example_folder, "docker-compose.yml")
                if os.path.isfile(docker_compose_file):
                    filecontent = GeneralUtilities.read_text_from_file(docker_compose_file)
                    replaced = re.sub(f'image:\\s+{codeunit_name_lower}:\\d+\\.\\d+\\.\\d+', f"image: {codeunit_name_lower}:{codeunit_version}", filecontent)
                    GeneralUtilities.write_text_to_file(docker_compose_file, replaced)

    @GeneralUtilities.check_arguments
    def set_version_of_openapigenerator(self, codeunit_folder: str, used_version: str = None) -> None:
        target_folder: str = os.path.join(codeunit_folder, "Other", "Resources", "Dependencies", "OpenAPIGenerator")
        version_file = os.path.join(target_folder, "Version.txt")
        GeneralUtilities.ensure_directory_exists(target_folder)
        GeneralUtilities.ensure_file_exists(version_file)
        GeneralUtilities.write_text_to_file(version_file, used_version)

    @GeneralUtilities.check_arguments
    def get_latest_version_of_openapigenerator(self, repository_folder: str) -> str:
        version_file = os.path.join(repository_folder, "Other", "Resources", "Dependencies", "OpenAPIGenerator", "Version.txt")
        GeneralUtilities.assert_file_exists(version_file)
        return GeneralUtilities.read_text_from_file(version_file).strip()

    @GeneralUtilities.check_arguments
    def get_default_openapigenerator_version(self) -> str:
        """Returns the OpenAPIGenerator-version used when no repository-specific version is pinned
        (for example when warming the global cache via scdownloadcacheabletools). The value is read from
        '<repo>/Other/Resources/Dependencies/OpenAPIGenerator/Version.txt', which the build copies into the
        ScriptCollection.Resources-package so it is available at runtime from the installed wheel."""
        content = GeneralUtilities._internal_load_resource(TFCPS_Tools_General.__openapigenerator_version_resource_relative_path)
        return content.decode("utf-8").strip()

    @GeneralUtilities.check_arguments
    def update_images_in_example_with_default_excluded(self, codeunit_folder: str,custom_updater:AbstractImageHandler):
        self.update_images_in_example(codeunit_folder,[],custom_updater)

    @GeneralUtilities.check_arguments
    def update_images_in_example(self, codeunit_folder: str,excluded:list[str],custom_updater:AbstractImageHandler):
        #only the version of the project itself must be updated. dependencies like postgresql or adminer for example should be updated by the usual used-image-update-mechanism
        dockercomposefile: str = f"{codeunit_folder}\\Other\\Reference\\ReferenceContent\\Examples\\MinimalDockerComposeFile\\docker-compose.yml"
        GeneralUtilities.assert_file_exists(dockercomposefile)
        #TODO update images in docker-compose files

    @GeneralUtilities.check_arguments
    def push_wheel_build_artifact(self, push_build_artifacts_file,  codeunitname, repository: str, apikey: str, gpg_identity: str, repository_folder_name: str,verbosity:LogLevel) -> None:
        folder_of_this_file = os.path.dirname(push_build_artifacts_file)
        repository_folder = GeneralUtilities.resolve_relative_path(f"..{os.path.sep}../Submodules{os.path.sep}{repository_folder_name}", folder_of_this_file)
        wheel_file = self.get_wheel_file(repository_folder, codeunitname)
        self.__standardized_tasks_push_wheel_file_to_registry(wheel_file, apikey, repository, gpg_identity,verbosity)

    @GeneralUtilities.check_arguments
    def get_wheel_file(self, repository_folder: str, codeunit_name: str) -> str:
        self.__sc.assert_is_git_repository(repository_folder)
        return self.__sc.find_file_by_extension(os.path.join(repository_folder, codeunit_name,"Other","Artifacts", "BuildResult_Wheel"), "whl")

    @GeneralUtilities.check_arguments
    def __standardized_tasks_push_wheel_file_to_registry(self, wheel_file: str, api_key: str, repository: str, gpg_identity: str,verbosity:LogLevel) -> None:
        # repository-value when PyPi should be used: "pypi"
        # gpg_identity-value when wheel-file should not be signed: None
        folder = os.path.dirname(wheel_file)
        filename = os.path.basename(wheel_file)

        if gpg_identity is None:
            gpg_identity_argument = GeneralUtilities.empty_string
        else:
            gpg_identity_argument = GeneralUtilities.empty_string  # f" --sign --identity {gpg_identity}"
            # disabled due to https://blog.pypi.org/posts/2023-05-23-removing-pgp/

        if int(LogLevel.Information)<int(verbosity):
            verbose_argument = " --verbose"
        else:
            verbose_argument = GeneralUtilities.empty_string

        twine_argument = f"upload{gpg_identity_argument} --repository {repository} --non-interactive {filename} --disable-progress-bar"
        twine_argument = f"{twine_argument}{verbose_argument}"
        # The credentials are passed as environment-variables and not as arguments, because the arguments are written to the log and to the message of the exception when the upload fails.
        self.__sc.run_program("twine", twine_argument, folder, throw_exception_if_exitcode_is_not_zero=True, env_vars={"TWINE_USERNAME": "__token__", "TWINE_PASSWORD": api_key})

    @GeneralUtilities.check_arguments
    def push_nuget_build_artifact(self, push_script_file: str, repository_folder_name: str,  codeunitname: str, registry_address: str,api_key: str):
        build_artifact_folder = GeneralUtilities.resolve_relative_path(f"../../Submodules/{repository_folder_name}/{codeunitname}/Other/Artifacts/BuildResult_NuGet", os.path.dirname(push_script_file))
        self.__sc.push_nuget_build_artifact(self.__sc.find_file_by_extension(build_artifact_folder, "nupkg"), registry_address, api_key)

    @GeneralUtilities.check_arguments
    def support_information_exists(self, repository_folder: str, version_of_product: str) -> bool:
        self.__sc.assert_is_git_repository(repository_folder)
        folder = os.path.join(repository_folder, "Other", "Resources", "Support")
        file = os.path.join(folder, "InformationAboutSupportedVersions.csv")
        if not os.path.isfile(file):
            return False
        entries = GeneralUtilities.read_csv_file(file, True)
        for entry in entries:
            if entry[0] == version_of_product:
                return True
        return False
    
    @GeneralUtilities.check_arguments
    def mark_current_version_as_supported(self, repository_folder: str, version_of_product: str, supported_from: datetime, supported_until: datetime):
        self.__sc.assert_is_git_repository(repository_folder)
        if self.support_information_exists(repository_folder, version_of_product):
            raise ValueError(f"Version-support for v{version_of_product} already defined.")
        folder = os.path.join(repository_folder, "Other", "Resources", "Support")
        GeneralUtilities.ensure_directory_exists(folder)
        file = os.path.join(folder, "InformationAboutSupportedVersions.csv")
        if not os.path.isfile(file):
            GeneralUtilities.ensure_file_exists(file)
            GeneralUtilities.append_line_to_file(file, "Version;SupportBegin;SupportEnd")
        GeneralUtilities.append_line_to_file(file, f"{version_of_product};{GeneralUtilities.datetime_to_string(supported_from)};{GeneralUtilities.datetime_to_string(supported_until)}")


    @GeneralUtilities.check_arguments
    def add_github_release(self, productname: str, projectversion: str, build_artifacts_folder: str, github_username: str, repository_folder: str, additional_attached_files: list[str]) -> None:
        self.__sc.assert_is_git_repository(repository_folder)
        self.__sc.log.log(f"Create GitHub-release for {productname}...")
        github_repo = f"{github_username}/{productname}"
        artifact_files = []
        codeunits = self.get_codeunits(repository_folder)
        for codeunit in codeunits:
            artifact_files.append(self.__sc.find_file_by_extension(f"{build_artifacts_folder}/{productname}/{projectversion}/{codeunit}", "Artifacts.zip"))
        if additional_attached_files is not None:
            for additional_attached_file in additional_attached_files:
                artifact_files.append(additional_attached_file)
        changelog_file = os.path.join(repository_folder, "Other", "Resources", "Changelog", f"v{projectversion}.md")
        self.__sc.run_program_argsasarray("gh", ["release", "create", f"v{projectversion}", "--repo",  github_repo, "--notes-file", changelog_file, "--title", f"Release v{projectversion}"]+artifact_files)

    @GeneralUtilities.check_arguments
    def update_lock_files_of_dotnet_codeunit(self, codeunit_folder: str) -> None:
        """Restores the projects of the given dotnet-codeunit and writes what was resolved into their lock-files.

        This is how a changed dependency is confirmed: the build restores in locked mode, which resolves exactly what the
        lock-files state and fails with NU1004 as soon as the project asks for something else. A dependency which was
        changed on purpose therefore needs this - it says "this is the new state" - and the changed lock-files belong to
        the commit of that change.
        No runtime is named, so the restore resolves the runtimes which the projects state and writes one lock-file per
        project which covers all of them.
        "--force" is required because a restore whose inputs did not change since the last restore is skipped entirely
        (no-op restore) and then writes no lock-file at all. "--force-evaluate" is required because without it an existing
        lock-file is taken as it is instead of being resolved again.
        The restore is run with the environment-variables of the environment-variables-configuration-file (see
        ScriptCollectionCore.get_environment_variables_from_configuration_file), because a NuGet.config can read the url and the
        credentials of a private package-source from them. This lets the update work from every shell and not only from one in which
        these variables happen to be set."""
        codeunit_name: str = os.path.basename(codeunit_folder)
        sln_file: str = os.path.join(codeunit_folder, f"{codeunit_name}.sln")
        if not os.path.isfile(sln_file):
            raise ValueError(f"The codeunit-folder \"{codeunit_folder}\" does not contain the solution \"{codeunit_name}.sln\", so it is no dotnet-codeunit whose lock-files could be updated.")
        self.__sc.log.log(f"Update the lock-files of codeunit \"{codeunit_name}\"...")
        GeneralUtilities.ensure_file_exists(os.path.join(codeunit_folder, codeunit_name,"packages.lock.json"))
        GeneralUtilities.ensure_file_exists(os.path.join(codeunit_folder, codeunit_name+"Tests","packages.lock.json"))
        environment_variables: dict[str, str] = self.__sc.get_environment_variables_from_configuration_file(f"the update of the lock-files of codeunit \"{codeunit_name}\"")
        self.__sc.run_program_argsasarray("dotnet", ["restore", sln_file, "--force", "--force-evaluate"], codeunit_folder, env_vars=environment_variables)
        #dotnet writes the lock-files with the line-endings of the operating-system it runs on, so the same dependencies produce a
        #different file on windows than on linux. The lock-files are committed, so that difference would show up as a change of the whole
        #file in every commit which was created on the other operating-system. They are therefore normalized to LF here, independent of
        #where the update ran.
        for lock_file in Path(codeunit_folder).rglob("packages.lock.json"):
            self.__sc.normalize_invisible_characters(str(lock_file))

    @GeneralUtilities.check_arguments
    def get_dependency_version_in_resources_folder(self, resources_folder:str, dependency_name: str) ->str:
        dependency_folder = os.path.join(resources_folder, "Dependencies", dependency_name)
        version_file = os.path.join(dependency_folder, "Version.txt")
        if not os.path.isfile(version_file):
            raise ValueError(f"Version-file for dependency {dependency_name} does not exist. Expected location: {version_file}")
        # strip() so a trailing line-break in the Version.txt-file does not become part of the version (consistent with
        # get_jre_version); the raw value is often used verbatim, e.g. as a docker-build-arg or inside a download-url.
        return GeneralUtilities.read_text_from_file(version_file).strip()

    @GeneralUtilities.check_arguments
    def update_dependency_in_resources_folder(self, update_dependencies_file, dependency_name: str, latest_version_function: str) -> None:
        dependency_folder = GeneralUtilities.resolve_relative_path(f"../Resources/Dependencies/{dependency_name}", update_dependencies_file)
        version_file = os.path.join(dependency_folder, "Version.txt")
        version_file_exists = os.path.isfile(version_file)
        write_to_file = False
        if version_file_exists:
            current_version = GeneralUtilities.read_text_from_file(version_file)
            if current_version != latest_version_function:
                write_to_file = True
        else:
            GeneralUtilities.ensure_directory_exists(dependency_folder)
            GeneralUtilities.ensure_file_exists(version_file)
            write_to_file = True
        if write_to_file:
            GeneralUtilities.write_text_to_file(version_file, latest_version_function)

    @GeneralUtilities.check_arguments
    def push_docker_build_artifact(self, push_artifacts_file: str, registry: str, push_readme: bool, repository_folder_name: str, remote_image_name: str = None) -> None:
        """Pushes the OCI-image-artifacts ("Other/Artifacts/BuildResult_OCIImage/*.tar") of a codeunit as one multi-arch-image to
        "<registry>/<remote_image_name>" with the tags "v<codeunit-version>" and "latest".
        This function is meant to be called by a script named "PushArtifacts.<codeunitname>.py" (the codeunit-name is taken from this
        filename) which is located in a folder two levels below a folder which contains the repository as
        "Submodules/<repository_folder_name>". remote_image_name defaults to the lowercase codeunit-name. With push_readme the
        ReadMe.md of the codeunit is pushed as description of the image using docker-pushrm.
        Raises a ValueError if the filename does not match the expected pattern or an artifact has an unsupported platform, and a
        NotImplementedError for Windows- and MacOS-images."""
        folder_of_this_file = os.path.dirname(push_artifacts_file)
        filename = os.path.basename(push_artifacts_file)
        codeunitname_regex: str = "([a-zA-Z0-9]+)"
        filename_regex: str = f"PushArtifacts\\.{codeunitname_regex}\\.py"
        if match := re.search(filename_regex, filename, re.IGNORECASE):
            codeunitname = match.group(1)
        else:
            raise ValueError(f"Expected push-artifacts-file to match the regex \"{filename_regex}\" where \"{codeunitname_regex}\" represents the codeunit-name.")        
        repository_folder = GeneralUtilities.resolve_relative_path(f"..{os.path.sep}..{os.path.sep}Submodules{os.path.sep}{repository_folder_name}", folder_of_this_file)
        codeunit_folder = os.path.join(repository_folder, codeunitname)
        artifacts_folder = os.path.join(repository_folder,codeunitname, "Other", "Artifacts")
        applicationimage_folder = os.path.join(artifacts_folder, "BuildResult_OCIImage")
        codeunit_version = self.get_version_of_codeunit(os.path.join(codeunit_folder, f"{codeunitname}.codeunit.xml"))
        if remote_image_name is None:
            remote_image_name = codeunitname.lower()
        tar_files=[f for f in GeneralUtilities.get_direct_files_of_folder(applicationimage_folder) if f.endswith(".tar")]
        target_image_address=f"{registry}/{remote_image_name}"
        tar_files_with_platforms: list[tuple[str, str, str]] = []
        for tar_file in tar_files:
            filename=os.path.basename(tar_file)#filename looks like "{codeunitname}_v{codeunitversion}_{GeneralUtilities.platform_to_dash_str(platform)}.tar"
            platform_of_file:Platform=self.platform_from_filename(filename)#GeneralUtilities.platform_from_dash_str( filename.split("_")[-1].split(".")[0])
            platform_os_in_docker_format :str = None
            platform_arch_in_docker_format :str = None
            if platform_of_file==Platform.Windows_AMD64:
                raise NotImplementedError("Building docker images for Windows is not implemented yet.")
            elif platform_of_file==Platform.Linux_AMD64:
                platform_os_in_docker_format = "linux"
                platform_arch_in_docker_format = "amd64"
            elif platform_of_file==Platform.Linux_ARM64: 
                platform_os_in_docker_format = "linux"
                platform_arch_in_docker_format = "arm64"
            elif platform_of_file==Platform.MacOS_ARM64:
                raise NotImplementedError("Building docker images for MacOS is not implemented yet.")
            else:
                raise ValueError(f"Unsupported platform {platform_of_file} extracted from filename {filename}.")
            tar_files_with_platforms.append((tar_file, platform_os_in_docker_format, platform_arch_in_docker_format))
        self.push_docker_build_artifact_as_multi_arch_artifact(tar_files_with_platforms,target_image_address, "v"+codeunit_version)
        self.push_docker_build_artifact_as_multi_arch_artifact(tar_files_with_platforms,target_image_address, "latest")
        if push_readme:
            GeneralUtilities.assert_file_exists(os.path.join(codeunit_folder, "ReadMe.md"))
            self.__sc.run_program_with_retry("docker-pushrm", target_image_address, codeunit_folder)

    @GeneralUtilities.check_arguments
    def push_docker_build_artifact_as_multi_arch_artifact(self,tar_files: list[tuple[str, str, str]], image_address: str, tag: str):
        """
        tar_files: list of (tar_path, os, arch) tuples
        for example [
            ("MyApp.Linux.arm64.tar", "linux", "arm64"),
            ("MyApp.Linux.amd64.tar", "linux", "amd64")
        ]
        image_address for example: "myregistry.example.com/myapp"
        tag for example: "1.0.0"
        """
        GeneralUtilities.write_message_to_stdout(f"Creating multi-arch artifact {image_address}:{tag}...")
        arch_tags = []
        for tar_path, os_name, arch in tar_files:
            arch_tag = f"{image_address}:{tag}-{os_name}-{arch}"
            arch_tags.append(arch_tag)
            # Load tar → local image
            GeneralUtilities.write_message_to_stdout(f"Loading {tar_path}...")
            result = self.__sc.run_program_argsasarray_with_retry("docker",[ "load", "-i", tar_path],amount_of_attempts=3,delay_in_seconds=5)
            # docker load outputs: "Loaded image: sha256:abc123..." or "Loaded image ID: ..."
            # we need the loaded image ID
            loaded_id = None
            for line in GeneralUtilities.string_to_lines(result[1]):
                if "Loaded image" in line:
                    loaded_id = line.split(":", 1)[1].strip()
                    break
            if not loaded_id:
                raise RuntimeError(f"Could not determine loaded image from output: \"{result[1]}\"")
            # Retag + push
            self.__sc.run_program_argsasarray("docker",[ "tag", loaded_id, arch_tag])
            self.__sc.run_program_argsasarray("docker",[ "push", arch_tag])
        # Create multi-arch manifest
        final_tag = f"{image_address}:{tag}"
        self.__sc.run_program_argsasarray("docker", [ "buildx", "imagetools", "create", "--tag", final_tag] + arch_tags, print_errors_as_information=True)#imagetools create pulls and pushes the manifests; docker writes the progress-output of the pull to std-err, so it must not be treated as error.

    @GeneralUtilities.check_arguments
    def platform_from_filename(self,filename: str) -> Platform:
        match = re.search(r'_([^_]+)\.tar', filename)
        if match:
            return GeneralUtilities.platform_from_dash_str(match.group(1))
        else:
            raise ValueError(f"Cannot extract platform from filename: \"{filename}\"")
    
    def prepare_building_codeunits(self,repository_folder:str,use_cache:bool,generate_development_certificate:bool):        
        if generate_development_certificate:
            self.ensure_certificate_authority_for_development_purposes_is_generated(repository_folder)
            self.generate_certificate_for_development_purposes_for_product(repository_folder)
        self.generate_tasksfile_from_workspace_file(repository_folder)
        self.generate_codeunits_overview_diagram(repository_folder)
        self.generate_svg_files_from_plantuml_files_for_repository(repository_folder,use_cache)

    @GeneralUtilities.check_arguments
    def copy_product_resource_to_codeunit_resource_folder(self, codeunit_folder: str, resourcename: str) -> None:
        repository_folder = GeneralUtilities.resolve_relative_path(f"..", codeunit_folder)
        self.__sc.assert_is_git_repository(repository_folder)
        src_folder = GeneralUtilities.resolve_relative_path(f"Other/Resources/{resourcename}", repository_folder)
        GeneralUtilities.assert_condition(os.path.isdir(src_folder), f"Required product-resource {resourcename} does not exist. Expected folder: {src_folder}")
        trg_folder = GeneralUtilities.resolve_relative_path(f"Other/Resources/{resourcename}", codeunit_folder)
        GeneralUtilities.ensure_directory_does_not_exist(trg_folder)
        GeneralUtilities.ensure_directory_exists(trg_folder)
        GeneralUtilities.copy_content_of_folder(src_folder, trg_folder)
        
    @GeneralUtilities.check_arguments
    def ensure_containers_are_not_running(self, container_names_to_remove:list[str]) -> None:
        for container_name in container_names_to_remove:
            self.__sc.log.log(f"Ensure container {container_name} does not exist...")
            self.__sc.run_program("docker", f"container rm -f {container_name}", throw_exception_if_exitcode_is_not_zero=False)
        
    @GeneralUtilities.check_arguments
    def load_docker_image(self, oci_image_artifacts_folder:str,platform_for_image:Platform) -> None:
        for file in GeneralUtilities.get_direct_files_of_folder(oci_image_artifacts_folder):            
            if file.endswith(f"_{GeneralUtilities.platform_to_dash_str(platform_for_image)}.tar"):
                image_filename = file
                self.__sc.log.log(f"Load docker-image {image_filename}...")
                self.__sc.run_program("docker", f"load -i {image_filename}", oci_image_artifacts_folder)
                return
        raise ValueError(f"No docker-image found for platform {GeneralUtilities.platform_to_dash_str(platform_for_image)} in folder {oci_image_artifacts_folder}.")

    @GeneralUtilities.check_arguments
    def start_dockerfile_example(self, current_file: str,remove_old_container: bool, remove_volumes_folder: bool, env_file: str) -> None:
        container_names_to_remove:list[str]=[]
        folder_of_current_file = os.path.dirname(current_file)
        if remove_old_container:
            docker_compose_file = f"{folder_of_current_file}/docker-compose.yml"
            lines = GeneralUtilities.read_lines_from_file(docker_compose_file)
            for line in lines:
                if match := re.search("container_name:\\s*'?([^']+)'?", line):
                    container_names_to_remove.append(match.group(1))
            self.__sc.log.log(f"Ensure container of {docker_compose_file} do not exist...")
        oci_image_artifacts_folder = GeneralUtilities.resolve_relative_path("../../../../Artifacts/BuildResult_OCIImage", folder_of_current_file)
        self.ensure_containers_are_not_running(container_names_to_remove)
        platform_for_image :Platform=None
        if GeneralUtilities.current_system_is_x64():
            platform_for_image=Platform.Linux_AMD64
        elif GeneralUtilities.current_system_is_arm64():
            platform_for_image=Platform.Linux_ARM64
        else:
            raise ValueError("Unsupported platform for docker-image. Only AMD64 and ARM64 are supported.")
        self.load_docker_image(oci_image_artifacts_folder,platform_for_image)
        example_name = os.path.basename(folder_of_current_file)
        codeunit_name = os.path.basename(GeneralUtilities.resolve_relative_path("../../../../..", folder_of_current_file))
        if remove_volumes_folder:
            volumes_folder = os.path.join(folder_of_current_file, "Volumes")
            self.__sc.log.log(f"Ensure volumes-folder '{volumes_folder}' does not exist...")
            GeneralUtilities.ensure_directory_does_not_exist(volumes_folder)
            GeneralUtilities.ensure_directory_exists(volumes_folder)
        docker_project_name = f"{codeunit_name}_{example_name}".lower()
        self.__sc.log.log("Start docker-container...")
        argument = f"compose --project-name {docker_project_name}"
        if env_file is not None:
            argument = f"{argument} --env-file {env_file}"
        compose_arguments_without_verb = argument
        argument = f"{argument} up --detach"
        # The images used by the compose-file are pulled explicitly here so that "compose up" does not have to download them implicitly (see docker_compose_pull).
        # Pull-failures are ignored because the compose-file also contains the image of the codeunit itself, which was loaded from the build-artifact above and does not exist in a registry.
        self.__sc.docker_compose_pull(folder_of_current_file, compose_arguments_without_verb, True)
        self.__sc.run_program("docker", argument, folder_of_current_file)

    @GeneralUtilities.check_arguments
    def ensure_env_file_is_generated(self, current_file: str, env_file_name: str, env_values: dict[str, str]):
        folder = os.path.dirname(current_file)
        env_file = os.path.join(folder, env_file_name)
        GeneralUtilities.ensure_file_exists(env_file)
        lines = []
        for key, value in env_values.items():
            lines.append(f"{key}={value}")
        GeneralUtilities.write_lines_to_file(env_file, lines)

    @GeneralUtilities.check_arguments
    def stop_dockerfile_example(self, current_file: str, remove_old_container: bool, remove_volumes_folder: bool) -> None:
        folder = os.path.dirname(current_file)
        example_name = os.path.basename(folder)
        codeunit_name = os.path.basename(GeneralUtilities.resolve_relative_path("../../../../..", folder))
        docker_project_name = f"{codeunit_name}_{example_name}".lower()
        self.__sc.log.log("Stop docker-container...")
        self.__sc.run_program("docker", f"compose --project-name {docker_project_name} down", folder)
        if  remove_old_container:
            pass#TODO
        if  remove_volumes_folder:
            pass#TODO

    @GeneralUtilities.check_arguments
    def update_submodule(self, repository_folder: str, submodule_name: str, local_branch: str = "main", remote_branch: str = "main", remote: str = "origin"):
        submodule_folder = GeneralUtilities.resolve_relative_path("Other/Resources/Submodules/"+submodule_name, repository_folder)
        self.__sc.git_fetch(submodule_folder, remote)
        self.__sc.git_checkout(submodule_folder, local_branch)
        self.__sc.git_pull(submodule_folder, remote, local_branch, remote_branch, True)
        current_version = self.__sc.get_semver_version(repository_folder)
        changelog_file = os.path.join(repository_folder, "Other", "Resources", "Changelog", f"v{current_version}.md")
        if (not os.path.isfile(changelog_file)):
            GeneralUtilities.ensure_file_exists(changelog_file)
            GeneralUtilities.write_text_to_file(changelog_file, f"""# Release notes

## Changes

- Updated submodule {submodule_name}.
""")

    @GeneralUtilities.check_arguments
    def set_latest_version_for_clone_repository_as_resource(self,repository_folder:str, resourcename: str, github_link: str, branch: str = "main"):
        resrepo_commit_id_folder: str = os.path.join(repository_folder, "Other", "Resources", f"{resourcename}Version")
        resrepo_commit_id_file: str = os.path.join(resrepo_commit_id_folder, f"{resourcename}Version.txt")
        current_version: str = GeneralUtilities.read_text_from_file(resrepo_commit_id_file)

        stdOut = [l.split("\t") for l in GeneralUtilities.string_to_lines(self.__sc.run_program("git", f"ls-remote {github_link}")[1])]
        stdOut = [l for l in stdOut if l[1] == f"refs/heads/{branch}"]
        GeneralUtilities.assert_condition(len(stdOut) == 1)
        latest_version: str = stdOut[0][0]
        if current_version != latest_version:
            GeneralUtilities.write_text_to_file(resrepo_commit_id_file, latest_version)

    @GeneralUtilities.check_arguments
    def log_newer_major_versions_of_dependency(self, dependency_name: str, available_versions: list[str], used_version: str) -> None:
        """Logs if a newer major-version of the given dependency is available than the used one.
        An update with an echelon like LatestPatchOrLatestMinor does not take over a new major-version, so without this message it would not be visible that the dependency falls behind.
        Being 1 major-version behind is logged as information, being 2 or more major-versions behind is logged as warning.
        used_version is the version which is used after the update (if an update was done)."""
        amount_of_major_versions_behind: int = GeneralUtilities.get_amount_of_major_versions_behind(available_versions, used_version)
        if amount_of_major_versions_behind == 0:
            return
        loglevel: LogLevel = LogLevel.Information if amount_of_major_versions_behind == 1 else LogLevel.Warning
        latest_version: str = GeneralUtilities.get_latest_version(available_versions)
        self.__sc.log.log(f"Dependency {dependency_name} is used in version {used_version}, which is {amount_of_major_versions_behind} major-version(s) behind the latest available version {latest_version}. A new major-version has to be taken over deliberately.", loglevel)

    @GeneralUtilities.check_arguments
    def update_dependencies_of_package_json_file(self, package_json_file: str, echelon: VersionEchelon) -> None:
        """Updates the versions of the dependencies and dev-dependencies which the given package.json-file declares, according to the given echelon.
        This is intended for a package-file which does not belong to a codeunit (for example "<repository>/package.json", which declares the git-hooks-tool of the repository),
        so it is called by "<repository>/Other/Scripts/UpdateDependencies.py". The package-file of a nodejs- or typescript-codeunit is updated by the update of that codeunit instead.
        Only dependencies which are declared with a plain version-number are updated (see NpmDependencies.get_dependency_entries).
        No lock-file is written and nothing is installed, because such a package-file is not part of a build."""
        GeneralUtilities.assert_file_exists(package_json_file)
        for dependency in NpmDependencies.get_dependencies(package_json_file):
            available_versions: list[str] = NpmDependencies.get_available_versions(dependency.dependencyname)
            desired_version: str = GeneralUtilities.choose_version(available_versions, dependency.current_version, echelon)
            GeneralUtilities.assert_condition(version.parse(dependency.current_version) <= version.parse(desired_version), f"Desired version {desired_version} for dependency {dependency.dependencyname} is less than the actual used version {dependency.current_version}.")
            if desired_version != dependency.current_version:
                self.__sc.log.log(f"Update dependency {dependency.dependencyname} (which is currently used in version {dependency.current_version}) to version {desired_version}.")
                NpmDependencies.set_dependency_version(package_json_file, dependency.dependencyname, desired_version)
            self.log_newer_major_versions_of_dependency(dependency.dependencyname, available_versions, desired_version)

    @GeneralUtilities.check_arguments
    def get_dependencies_which_are_ignored_from_updates(self, codeunit_folder: str) -> list[str]:
        self.assert_is_codeunit_folder(codeunit_folder)
        namespaces = {'cps': TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion), 'xsi': 'http://www.w3.org/2001/XMLSchema-instance'}
        codeunit_name = os.path.basename(codeunit_folder)
        codeunit_file = os.path.join(codeunit_folder, f"{codeunit_name}.codeunit.xml")
        root: etree._ElementTree = etree.parse(codeunit_file)
        ignoreddependencies = root.xpath('//cps:codeunit/cps:properties/cps:updatesettings/cps:ignoreddependencies/cps:ignoreddependency', namespaces=namespaces)
        result = [x.text.replace("\\n", GeneralUtilities.empty_string).replace("\\r", GeneralUtilities.empty_string).replace("\n", GeneralUtilities.empty_string).replace("\r", GeneralUtilities.empty_string).strip() for x in ignoreddependencies]
        return result

    @GeneralUtilities.check_arguments
    def get_resource_from_submodule_with_default_ignore_pattern(self,codeunit_folder:str,submodule_name:str,resource_name:str):
        self.get_resource_from_submodule(codeunit_folder,submodule_name,resource_name,["**.git","**.gitmodules"])
        
    @GeneralUtilities.check_arguments
    def get_resource_from_submodule(self,codeunit_folder:str,submodule_name:str,resource_name:str,ignore_patterns:list[str]):
        self.assert_is_codeunit_folder(codeunit_folder)
        repository=os.path.dirname(codeunit_folder)
        source_folder=os.path.join(repository,"Other","Resources","Submodules",submodule_name)
        GeneralUtilities.assert_folder_exists(source_folder)
        target_folder=os.path.join(codeunit_folder,"Other","Resources",resource_name)
        GeneralUtilities.ensure_folder_exists_and_is_empty(target_folder)
        GeneralUtilities.copy_content_of_folder(source_folder,target_folder,True,ignore_patterns)


    @GeneralUtilities.check_arguments
    def pull_images_of_test_services(self,repository_folder:str,env_variables:dict[str,str]):
        if env_variables is None:
            env_variables={} 
        for image in self.oci_image_manager.get_used_images_in_repository(repository_folder):
            env_variables[f"image_{image.lower()}"]=self.oci_image_manager.get_registry_address_for_image(repository_folder,image)+":"+self.oci_image_manager.get_tag_for_image(repository_folder,image)
        test_services=GeneralUtilities.get_direct_folders_of_folder(os.path.join(repository_folder,"Other","Resources","LocalTestServices"))
        if len(test_services)==0:
            return
        self.__sc.log.log("Pull images for local test-services...")
        self.__sc.login_to_defined_docker_registries()
        for test_service_folder in test_services:
            test_service_name=os.path.basename(test_service_folder)
            self.__sc.log.log(f"Pull images for test-service {test_service_name}...")
            arguments=f"compose -f docker-compose.yml"
            env_variables_file=os.path.join(test_service_folder,"Parameters.env")
            GeneralUtilities.ensure_file_exists(env_variables_file)
            lines=[]
            for k,v in env_variables.items():
                lines=lines+[f"{k}={v}"]
            GeneralUtilities.write_lines_to_file(env_variables_file,lines)
            arguments=arguments + " --env-file Parameters.env"
            # Pull-failures are not ignored here because a test-service only uses images which are available in a registry.
            self.__sc.docker_compose_pull(test_service_folder,arguments,False)

    @GeneralUtilities.check_arguments
    def load_deb_control_file_content(self, file: str, codeunitname: str, codeunitversion: str, installedsize: int, maintainername: str, maintaineremail: str, description: str) -> str:
        content = GeneralUtilities.read_text_from_file(file)
        content = GeneralUtilities.replace_variable_in_string(content, "codeunitname", codeunitname)
        content = GeneralUtilities.replace_variable_in_string(content, "codeunitversion", codeunitversion)
        content = GeneralUtilities.replace_variable_in_string(content, "installedsize", str(installedsize))
        content = GeneralUtilities.replace_variable_in_string(content, "maintainername", maintainername)
        content = GeneralUtilities.replace_variable_in_string(content, "maintaineremail", maintaineremail)
        content = GeneralUtilities.replace_variable_in_string(content, "description", description)
        return content

    @GeneralUtilities.check_arguments
    def calculate_deb_package_size(self, binary_folder: str) -> int:
        size_in_bytes = 0
        for file in GeneralUtilities.get_all_files_of_folder(binary_folder):
            size_in_bytes = size_in_bytes+os.path.getsize(file)
        result = math.ceil(size_in_bytes/1024)
        return result

    @GeneralUtilities.check_arguments
    def create_deb_package_for_artifact(self,codeunit_folder: str, maintainername: str, maintaineremail: str, description: str) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        codeunit_name = os.path.basename(codeunit_folder)
        binary_folder = GeneralUtilities.resolve_relative_path("Other/Artifacts/BuildResult_DotNet_linux-x64", codeunit_folder)
        deb_output_folder = GeneralUtilities.resolve_relative_path("Other/Artifacts/BuildResult_Deb", codeunit_folder)
        control_file = GeneralUtilities.resolve_relative_path("Other/Build/DebControlFile.txt", codeunit_folder)
        installedsize = self.calculate_deb_package_size(binary_folder)
        control_file_content = self.load_deb_control_file_content(control_file, codeunit_name, self.get_version_of_codeunit(os.path.join(codeunit_folder,f"{codeunit_name}.codeunit.xml")), installedsize, maintainername, maintaineremail, description)
        self.__sc.create_deb_package(codeunit_name, binary_folder, control_file_content, deb_output_folder, 555)

    @GeneralUtilities.check_arguments
    def create_zip_file_for_artifact(self, codeunit_folder: str, artifact_source_name: str, name_of_new_artifact: str) -> None:
        self.assert_is_codeunit_folder(codeunit_folder)
        src_artifact_folder = GeneralUtilities.resolve_relative_path(f"Other/Artifacts/{artifact_source_name}", codeunit_folder)
        shutil.make_archive(name_of_new_artifact, 'zip', src_artifact_folder)
        archive_file = os.path.join(os.getcwd(), f"{name_of_new_artifact}.zip")
        target_folder = GeneralUtilities.resolve_relative_path(f"Other/Artifacts/{name_of_new_artifact}", codeunit_folder)
        GeneralUtilities.ensure_folder_exists_and_is_empty(target_folder)
        shutil.move(archive_file, target_folder)

    @GeneralUtilities.check_arguments
    def generate_winget_zip_manifest(self, codeunit_folder: str, artifact_name_of_zip: str):
        self.assert_is_codeunit_folder(codeunit_folder)
        codeunit_name = os.path.basename(codeunit_folder)
        codeunit_version = self.get_version_of_codeunit(os.path.join(codeunit_folder,f"{codeunit_name}.codeunit.xml"))
        build_folder = os.path.join(codeunit_folder, "Other", "Build")
        artifacts_folder = os.path.join(codeunit_folder, "Other", "Artifacts", artifact_name_of_zip)
        manifest_folder = os.path.join(codeunit_folder, "Other", "Artifacts", "WinGet-Manifest")
        GeneralUtilities.assert_folder_exists(artifacts_folder)
        artifacts_file = self.__sc.find_file_by_extension(artifacts_folder, "zip")
        winget_template_file = os.path.join(build_folder, "WinGet-Template.yaml")
        winget_manifest_file = os.path.join(manifest_folder, "WinGet-Manifest.yaml")
        GeneralUtilities.assert_file_exists(winget_template_file)
        GeneralUtilities.ensure_directory_exists(manifest_folder)
        GeneralUtilities.ensure_file_exists(winget_manifest_file)
        manifest_content = GeneralUtilities.read_text_from_file(winget_template_file)
        manifest_content = GeneralUtilities.replace_variable_in_string(manifest_content, "version", codeunit_version)
        manifest_content = GeneralUtilities.replace_variable_in_string(manifest_content, "sha256_hashvalue", GeneralUtilities.get_sha256_of_file(artifacts_file))
        GeneralUtilities.write_text_to_file(winget_manifest_file, manifest_content)

    @GeneralUtilities.check_arguments
    def download_file(self,source:str, target:str):
        GeneralUtilities.ensure_directory_exists(os.path.dirname(target))
        GeneralUtilities.ensure_file_exists(target)
        response = requests.get(source, timeout=30)
        response.raise_for_status()
        with open(target, "wb") as f:
            f.write(response.content)

    @GeneralUtilities.check_arguments
    def try_update_basic_codeunitreference_from_examples_repository(self, codeunit_folder:str,example_codeunit_name: str):
        """Replaces "<codeunit_folder>/Other/Reference/ReferenceContent/HowToBuild.md" by the current version of this file
        of the given codeunit in the examples-repository.
        This function changes a tracked file based on a remote resource which can change at any time. So it must only be
        called while updating the dependencies of the codeunit (in "<codeunit_folder>/Other/UpdateDependencies.py") and
        never while building the codeunit (for example in "<codeunit_folder>/Other/Reference/GenerateReference.py"),
        because a build on the main-branch is not allowed to change tracked files."""
        source=f"https://raw.githubusercontent.com/anionDev/CommonProjectStructureExamples/refs/heads/main/{example_codeunit_name}/Other/Reference/ReferenceContent/HowToBuild.md"
        target=f"{codeunit_folder}/Other/Reference/ReferenceContent/HowToBuild.md"
        self.download_file(source,target)   

    @GeneralUtilities.check_arguments
    def update_dependent_oci_images(self, repo:str):
        self.oci_image_manager.update_default_tag_for_images_in_image_definitions_file(repo,True)

    @GeneralUtilities.check_arguments
    def update_github_actions_image(self, repo_path: str, image_name: str, new_tag: str):
        """
        Updates the Docker image name + tag in .github/workflows/buildpipeline.yml

        Args:
            repo_path (str): Path to repository root
            image_name (str): Docker image name (e.g. 'aniondev/scbuilder')
            new_tag (str): New tag (e.g. 'v1.2.3')
        """

        workflow_file = Path(repo_path) / ".github" / "workflows" / "buildpipeline.yml"
        if not workflow_file.exists():
            raise FileNotFoundError(f"Workflow file not found: {workflow_file}")
        content = workflow_file.read_text(encoding="utf-8")
        escaped_image = re.escape(image_name)
        pattern = rf"({escaped_image}:)([^\s\"']+)"
        new_content, count = re.subn(
            pattern,
            rf"\1{new_tag}",
            content
        )
        if count == 0:
            raise ValueError(f"No matching image '{image_name}' found in workflow file.")
        workflow_file.write_text(new_content, encoding="utf-8")

    def write_languages_as_resource(self,codeunit_folder:str,languages:list[str])->None:
        languages=sorted(languages)
        resources_folder = os.path.join(codeunit_folder, "Other", "Resources")
        GeneralUtilities.ensure_directory_exists(resources_folder)
        languages_folder:str = os.path.join(resources_folder, "Languages")
        GeneralUtilities.ensure_folder_exists_and_is_empty(languages_folder)
        languages_file = os.path.join(languages_folder, "Languages.txt")
        GeneralUtilities.ensure_file_exists(languages_file)
        GeneralUtilities.write_lines_to_file(languages_file, languages)

# Kept for compatibility with callers outside of ScriptCollection which use these values directly. Both are derived from
# CommonProjectStructureVersion via TFCPS_Tools_General.get_common_project_structure_namespace and
# TFCPS_Tools_General.get_common_project_structure_xsd_base_url, so the version still has to be updated only in one place.
CommonProjectStructureNamespace: str = TFCPS_Tools_General.get_common_project_structure_namespace(CommonProjectStructureVersion)
CommonProjectStructureXSDBaseURL: str = TFCPS_Tools_General.get_common_project_structure_xsd_base_url(CommonProjectStructureVersion)
