import re
from abc import abstractmethod
from packaging.version import Version
from ..GeneralUtilities import GeneralUtilities
from ..GeneralUtilities import VersionEchelon
from .AbstractImageHandler import AbstractImageHandler

class AbstractGitlabImageHandler(AbstractImageHandler):
    """Base for the image-handlers of GitLab (for example "18.5.1-ce.0" or "18.5.1-ee.0").
    The default echelon is VersionEchelon.CustomAlgorithm, which respects the required upgrade-stops of GitLab
    (see https://docs.gitlab.com/update/upgrade_paths/ ): an update never skips a required upgrade-stop and a required upgrade-stop is
    always left from its latest available patch-version."""

    #the required upgrade-stops (major, minor) before GitLab 17.5. The conditional ones (which are only required for certain instances)
    #are contained too, because it is unknown here whether they are required for the instance.
    __required_upgrade_stops_before_predictable_schedule:list[tuple[int,int]]=[
        (15,0),(15,1),(15,4),(15,11),
        (16,0),(16,1),(16,2),(16,3),(16,7),(16,11),
        (17,1),(17,3),
    ]
    #since GitLab 17.5 the required upgrade-stops are the minor-versions x.2, x.5, x.8 and x.11.
    __first_version_with_predictable_schedule:tuple[int,int]=(17,5)
    __minor_versions_of_predictable_schedule:list[int]=[2,5,8,11]
    #upgrade-stops before this version are not known here.
    __first_supported_version:tuple[int,int]=(15,0)

    @abstractmethod
    def _protected_get_edition(self)->str:
        """Returns the edition which is contained in the tags, for example "ce"."""
        raise NotImplementedError()#because it is abstract

    def can_handle(self,image_name:str,tag:str)->bool:
        return "gitlab" in image_name.lower() and self.__split_tag(tag) is not None

    def tag_has_same_format(self,image_name:str,tag:str,reference_tag:str)->bool:
        return self.__split_tag(tag) is not None and self.__split_tag(reference_tag) is not None

    def tag_to_version(self,image_name:str,tag:str)->Version:
        tag_parts=self.__split_tag(tag)
        GeneralUtilities.assert_condition(tag_parts is not None,f"Tag \"{tag}\" of image \"{image_name}\" does not have the format <major>.<minor>.<patch>-{self._protected_get_edition()}.<build>.")
        major,minor,patch,build=tag_parts
        return Version(f"{major}.{minor}.{patch}.{build}")

    def get_default_echelon_for_update(self,image_name:str)->VersionEchelon:
        return VersionEchelon.CustomAlgorithm

    def get_latest_tag_custom(self,image_name:str,current_tag:str,candidate_tags:list[str])->str:
        """Returns the tag of the next version on the upgrade-path of GitLab:
        If the current version is a required upgrade-stop and a newer patch-version of it is available then this is the latest patch-version of the current minor-version.
        Otherwise it is the latest available version which does not skip the next required upgrade-stop."""
        current_version=self.tag_to_version(image_name,current_tag)
        current_minor_version=(current_version.major,current_version.minor)
        GeneralUtilities.assert_condition(AbstractGitlabImageHandler.__first_supported_version<=current_minor_version,f"Updating GitLab from version {current_version} is not supported because the required upgrade-stops before GitLab {AbstractGitlabImageHandler.__first_supported_version[0]}.{AbstractGitlabImageHandler.__first_supported_version[1]} are not known.")
        tags_by_version:dict[Version,str]={}
        for tag in candidate_tags:
            tags_by_version.setdefault(self.tag_to_version(image_name,tag),tag)
        current_minor_has_newer_patch=any((v.major,v.minor)==current_minor_version and current_version<v for v in tags_by_version)
        if AbstractGitlabImageHandler.is_required_upgrade_stop(current_minor_version) and current_minor_has_newer_patch:
            highest_allowed_minor_version=current_minor_version
        else:
            highest_allowed_minor_version=AbstractGitlabImageHandler.get_next_required_upgrade_stop(current_minor_version)
        allowed_versions=[v for v in tags_by_version if (v.major,v.minor)<=highest_allowed_minor_version and current_version<=v]
        return tags_by_version[max(allowed_versions)]

    @staticmethod
    def is_required_upgrade_stop(minor_version:tuple[int,int])->bool:
        """Returns whether the given (major, minor) is a required upgrade-stop of GitLab."""
        if minor_version<AbstractGitlabImageHandler.__first_version_with_predictable_schedule:
            return minor_version in AbstractGitlabImageHandler.__required_upgrade_stops_before_predictable_schedule
        return minor_version[1] in AbstractGitlabImageHandler.__minor_versions_of_predictable_schedule

    @staticmethod
    def get_next_required_upgrade_stop(minor_version:tuple[int,int])->tuple[int,int]:
        """Returns the first required upgrade-stop (major, minor) of GitLab which is greater than the given (major, minor).
        This assumes that every major-version of GitLab since 17 has the minor-versions until x.11, as it was the case until now."""
        for upgrade_stop in AbstractGitlabImageHandler.__required_upgrade_stops_before_predictable_schedule:
            if minor_version<upgrade_stop:
                return upgrade_stop
        if minor_version<AbstractGitlabImageHandler.__first_version_with_predictable_schedule:
            return AbstractGitlabImageHandler.__first_version_with_predictable_schedule
        major,minor=minor_version
        for minor_of_upgrade_stop in AbstractGitlabImageHandler.__minor_versions_of_predictable_schedule:
            if minor<minor_of_upgrade_stop:
                return (major,minor_of_upgrade_stop)
        return (major+1,AbstractGitlabImageHandler.__minor_versions_of_predictable_schedule[0])

    def __split_tag(self,tag:str)->tuple[int,int,int,int]:
        """Returns (major, minor, patch, build) of the tag or None if the tag does not have the format <major>.<minor>.<patch>-<edition>.<build>.
        Other tags (like release-candidates "18.6.0-rc42.ce.0", "latest" or "nightly") do not have this format."""
        match=re.match(rf"^(\d+)\.(\d+)\.(\d+)-{re.escape(self._protected_get_edition())}\.(\d+)$",tag)
        if match is None:
            return None
        return (int(match.group(1)),int(match.group(2)),int(match.group(3)),int(match.group(4)))
