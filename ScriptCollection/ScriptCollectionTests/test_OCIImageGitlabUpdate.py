import os
import tempfile
import unittest
from ..ScriptCollection.OCIImages.AbstractGitlabImageHandler import AbstractGitlabImageHandler
from ..ScriptCollection.OCIImages.ConcreteImageHandlers.ImageHandlerGitlabCE import ImageHandlerGitlabCE
from ..ScriptCollection.OCIImages.ConcreteImageHandlers.ImageHandlerGitlabEE import ImageHandlerGitlabEE
from .test_OCIImageManager import create_oci_image_manager
from .test_OCIImageTagUpdate import replace_registry


class OCIImageGitlabUpdateTests(unittest.TestCase):

    def __get_next_tag(self, current_tag: str, available_tags: list[str]) -> str:
        handler = ImageHandlerGitlabCE()
        return handler.get_latest_tag_custom("GitLab-ce", current_tag, [current_tag]+available_tags)

    def test_handler_is_selected_by_edition(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            oci_image_manager = create_oci_image_manager(temporary_folder, os.path.join(temporary_folder, "NotMounted.csv"), False, False)[0]

            # act & assert
            self.assertIsInstance(oci_image_manager.get_image_handler("GitLab-ce", "18.10.1-ce.0"), ImageHandlerGitlabCE)
            self.assertIsInstance(oci_image_manager.get_image_handler("GitLab-ee", "18.10.1-ee.0"), ImageHandlerGitlabEE)

    def test_only_released_tags_of_the_same_edition_have_the_same_format(self) -> None:
        # arrange
        handler = ImageHandlerGitlabCE()

        # act & assert
        self.assertTrue(handler.tag_has_same_format("GitLab-ce", "18.11.7-ce.0", "18.10.1-ce.0"))
        self.assertFalse(handler.tag_has_same_format("GitLab-ce", "18.11.7-ee.0", "18.10.1-ce.0"))
        self.assertFalse(handler.tag_has_same_format("GitLab-ce", "18.11.0-rc42.ce.0", "18.10.1-ce.0"))
        self.assertFalse(handler.tag_has_same_format("GitLab-ce", "latest", "18.10.1-ce.0"))
        self.assertFalse(handler.can_handle("GitLab-ce", "nightly"))

    def test_next_required_upgrade_stop_is_determined(self) -> None:
        # act & assert
        self.assertEqual((16, 7), AbstractGitlabImageHandler.get_next_required_upgrade_stop((16, 4)))
        self.assertEqual((17, 5), AbstractGitlabImageHandler.get_next_required_upgrade_stop((17, 3)))
        self.assertEqual((17, 5), AbstractGitlabImageHandler.get_next_required_upgrade_stop((17, 4)))
        self.assertEqual((17, 8), AbstractGitlabImageHandler.get_next_required_upgrade_stop((17, 5)))
        self.assertEqual((18, 11), AbstractGitlabImageHandler.get_next_required_upgrade_stop((18, 10)))
        self.assertEqual((19, 2), AbstractGitlabImageHandler.get_next_required_upgrade_stop((18, 11)))
        self.assertFalse(AbstractGitlabImageHandler.is_required_upgrade_stop((16, 5)))
        self.assertTrue(AbstractGitlabImageHandler.is_required_upgrade_stop((18, 8)))

    def test_update_goes_to_the_latest_patch_of_the_next_upgrade_stop(self) -> None:
        # act
        actual_result = self.__get_next_tag("18.10.1-ce.0", ["18.10.5-ce.0", "18.11.2-ce.0", "18.11.7-ce.0", "19.0.1-ce.0", "19.2.3-ce.0"])

        # assert
        self.assertEqual("18.11.7-ce.0", actual_result)

    def test_update_goes_to_the_latest_patch_of_the_current_upgrade_stop_first(self) -> None:
        # act
        actual_result = self.__get_next_tag("18.11.2-ce.0", ["18.11.7-ce.0", "19.0.1-ce.0", "19.2.3-ce.0"])

        # assert
        self.assertEqual("18.11.7-ce.0", actual_result)

    def test_update_crosses_the_major_version_until_the_next_upgrade_stop(self) -> None:
        # act
        actual_result = self.__get_next_tag("18.11.7-ce.0", ["19.0.1-ce.0", "19.1.4-ce.0", "19.2.3-ce.0", "19.2.5-ce.0", "19.3.0-ce.0"])

        # assert
        self.assertEqual("19.2.5-ce.0", actual_result)

    def test_update_does_not_skip_an_upgrade_stop_which_is_not_available(self) -> None:
        # act
        actual_result = self.__get_next_tag("18.9.0-ce.0", ["18.10.3-ce.0", "19.0.0-ce.0"])

        # assert
        self.assertEqual("18.10.3-ce.0", actual_result)

    def test_update_respects_the_upgrade_stops_before_the_predictable_schedule(self) -> None:
        # act & assert
        self.assertEqual("16.7.10-ce.0", self.__get_next_tag("16.4.0-ce.0", ["16.5.1-ce.0", "16.7.10-ce.0", "16.8.0-ce.0"]))
        self.assertEqual("17.5.5-ce.0", self.__get_next_tag("17.3.7-ce.0", ["17.4.0-ce.0", "17.5.5-ce.0", "17.6.0-ce.0"]))

    def test_current_tag_is_kept_when_no_newer_version_is_available(self) -> None:
        # act
        actual_result = self.__get_next_tag("18.11.7-ce.0", ["18.10.5-ce.0"])

        # assert
        self.assertEqual("18.11.7-ce.0", actual_result)

    def test_update_from_a_version_with_unknown_upgrade_stops_is_refused(self) -> None:
        # act & assert
        with self.assertRaises(ValueError):
            self.__get_next_tag("14.10.0-ce.0", ["15.0.5-ce.0"])

    def test_default_echelon_updates_along_the_upgrade_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_folder:
            # arrange
            oci_image_manager = create_oci_image_manager(temporary_folder, os.path.join(temporary_folder, "NotMounted.csv"), False, False)[0]
            replace_registry(oci_image_manager, {"docker.io/gitlab/gitlab-ee": ["latest", "nightly", "18.11.0-rc42.ee.0", "18.11.7-ce.0", "18.10.5-ee.0", "18.11.6-ee.0", "19.2.3-ee.0"]})
            echelon = ImageHandlerGitlabEE().get_default_echelon_for_update("GitLab-ee")

            # act
            actual_result = oci_image_manager.get_latest_tag_of_image("GitLab-ee", ["docker.io/gitlab/gitlab-ee"], "18.10.1-ee.0", echelon)

            # assert
            self.assertEqual("18.11.6-ee.0", actual_result)
