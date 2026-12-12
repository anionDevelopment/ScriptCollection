import json
import os
import tempfile
import unittest
from unittest.mock import patch

from ..ScriptCollection.GeneralUtilities import GeneralUtilities
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore


class TranslationStateOfCodeUnitTests(unittest.TestCase):

    def test_specification_and_image_are_stored_in_the_resources_and_the_former_file_is_removed(self) -> None:
        # arrange
        with tempfile.TemporaryDirectory() as codeunit_folder:
            former_file = os.path.join(codeunit_folder, "Other", "Resources", "Translations", "TranslationState.json")
            GeneralUtilities.ensure_directory_exists(os.path.dirname(former_file))
            GeneralUtilities.ensure_file_exists(former_file)
            sc = ScriptCollectionCore()

            def render(source_file: str, target_file: str) -> None:  # stands in for "vl2svg", which is not available everywhere
                GeneralUtilities.write_text_to_file(os.path.join(os.path.dirname(source_file), target_file), '<svg xmlns="http://www.w3.org/2000/svg">\r\n<g/>\r\n</svg>')

            # act
            with patch.object(sc, "generate_chart_diagram", side_effect=render):
                sc.generate_translation_state_of_codeunit({"de": {0: 1.0, 1: 0.0, 2: 0.0, 3: 0.0}}, codeunit_folder)

            # assert
            folder = os.path.join(codeunit_folder, "Other", "Resources", "TranslationState")
            self.assertEqual(["TranslationState.svg", "TranslationState.vegalite.json"], sorted(os.listdir(folder)))
            for file_name in os.listdir(folder):
                self.assertNotIn(b"\r", GeneralUtilities.read_binary_from_file(os.path.join(folder, file_name)))
            self.assertFalse(os.path.exists(former_file))
            specification = json.loads(GeneralUtilities.read_text_from_file(os.path.join(folder, "TranslationState.vegalite.json")))
            self.assertEqual("Initial: 100%; Translated: 0%; Reviewed: 0%; Final: 0%", specification["hconcat"][1]["data"]["values"][0]["label"])
