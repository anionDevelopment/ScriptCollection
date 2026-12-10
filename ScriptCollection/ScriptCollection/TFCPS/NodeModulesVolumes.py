import hashlib
import os
from ..GeneralUtilities import GeneralUtilities
from .TFCPS_Tools_General import TFCPS_Tools_General


class NodeModulesVolumes:
    """The docker-volumes which hide the "node_modules"-folders of a repository in a build-container which gets the repository as
    bind-mount.

    A "node_modules"-folder consists of a very large number of small files, and a bind-mount of a folder of a host whose
    operating-system differs from the one of the container (Docker Desktop on Windows or macOS) goes through a network-filesystem, where
    every file-operation is expensive and nothing is cached. Loading the packages from there can take longer than the tools which load
    them are willing to wait (for example: vitest gives a test-worker 60 seconds to start, and importing jsdom alone took more than that).
    A volume is located on the filesystem of the docker-daemon, so the packages are loaded from there as fast as in a container without
    any mount.

    The volume also separates the packages of the container from the ones of the host: they contain platform-specific binaries, so the
    container neither uses nor overwrites what a build without a container installed, and switching between both kinds of builds does not
    require a new installation each time.

    Nothing which belongs to the repository or to the artifacts of a codeunit is located in "node_modules", so everything else is still
    written to the bind-mounted repository."""

    __volume_name_prefix: str = "scbuild"
    __node_modules_folder_name: str = "node_modules"
    __package_file_name: str = "package.json"
    __tfcps_tools_general: TFCPS_Tools_General = None
    __repository: str = None

    def __init__(self, tfcps_tools_general: TFCPS_Tools_General, repository: str):
        self.__tfcps_tools_general = tfcps_tools_general
        self.__repository = repository

    @GeneralUtilities.check_arguments
    def get_package_folders(self) -> list[str]:
        """Returns the folders of the repository which contain a package-file and whose "node_modules"-folder therefore gets a volume, as
        paths relative to the repository with "/" as separator (an empty string for the repository itself).
        These are the repository itself and, per codeunit, the folder of the codeunit (where a NodeJS-codeunit has its package-file) and
        its source-folder "<codeunit>/<codeunit>" (where a TypeScript-codeunit has it)."""
        candidates: list[str] = [GeneralUtilities.empty_string]
        for codeunit_name in self.__tfcps_tools_general.get_codeunits(self.__repository):
            candidates += [codeunit_name, f"{codeunit_name}/{codeunit_name}"]
        return [candidate for candidate in candidates if os.path.isfile(os.path.join(self.__repository, candidate, self.__package_file_name))]

    @GeneralUtilities.check_arguments
    def get_volume_name(self, package_folder: str) -> str:
        """Returns the name of the volume for the "node_modules"-folder of the given folder (as returned by get_package_folders).
        The name contains a hash of the path of the repository, so that two working-copies of the same product do not share a volume, and
        the folder in a readable form, so that the volume of a certain codeunit can be found (for example to remove it)."""
        normalized_repository: str = os.path.normcase(os.path.normpath(self.__repository))
        repository_hash: str = hashlib.sha256(normalized_repository.encode("utf-8")).hexdigest()[:12]
        name_parts: list[str] = [self.__volume_name_prefix, repository_hash]
        if package_folder != GeneralUtilities.empty_string:
            name_parts.append(package_folder.replace("/", "-").lower())
        name_parts.append(self.__node_modules_folder_name.replace("_", "-"))
        return "-".join(name_parts)

    @GeneralUtilities.check_arguments
    def get_volume_arguments(self, container_repository_folder: str) -> list[str]:
        """Returns the docker-arguments which mount the volumes over the "node_modules"-folders of the repository, which is located in
        container_repository_folder inside the container. They have to be given to docker in addition to the bind-mount of the
        repository."""
        result: list[str] = []
        for package_folder in self.get_package_folders():
            # The paths inside the container are always posix-paths, independent of the operating-system this process runs on, so they
            # are composed textually and not by "os.path.join".
            folder_in_container: str = container_repository_folder if package_folder == GeneralUtilities.empty_string else f"{container_repository_folder}/{package_folder}"
            result += ["-v", f"{self.get_volume_name(package_folder)}:{folder_in_container}/{self.__node_modules_folder_name}"]
        return result
