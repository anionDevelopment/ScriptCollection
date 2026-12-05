import unittest
from unittest.mock import MagicMock
from ..ScriptCollection.SCLog import SCLog
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore
from ..ScriptCollection.TFCPS.Android.TFCPS_CodeUnitSpecific_Android import TFCPS_CodeUnitSpecific_Android_Functions
from ..ScriptCollection.TFCPS.Android.TFCPS_AndroidBuildTools import TFCPS_AndroidBuildTools


BUILD_FILE_CONTENT: str = """plugins {
    id 'com.android.application' version '9.1.0'
    id("org.cyclonedx.bom") version("3.6.1")
}

android {
    defaultConfig {
        versionCode 1
        versionName "0.1.0"
    }
}

dependencies {
    testImplementation 'junit:junit:4.13.2'
    testImplementation "org.json:json:20260814"
}
"""


class TFCPS_AndroidTests(unittest.TestCase):

    def test_get_version_code(self) -> None:
        self.assertEqual(1002003, TFCPS_AndroidBuildTools.get_version_code("1.2.3"))
        self.assertEqual(1, TFCPS_AndroidBuildTools.get_version_code("0.0.1"))

    def test_get_version_code_rejects_too_large_parts(self) -> None:
        with self.assertRaises(Exception):
            TFCPS_AndroidBuildTools.get_version_code("1.1000.0")
        with self.assertRaises(Exception):
            TFCPS_AndroidBuildTools.get_version_code("2101.0.0")

    def test_get_version_code_rejects_invalid_version(self) -> None:
        with self.assertRaises(Exception):
            TFCPS_AndroidBuildTools.get_version_code("1.2")

    def test_set_version_in_build_file_content(self) -> None:
        # act
        result = TFCPS_CodeUnitSpecific_Android_Functions.set_version_in_build_file_content(BUILD_FILE_CONTENT, "2.3.4")

        # assert
        self.assertIn("versionCode 2003004\n", result)
        self.assertIn('versionName "2.3.4"\n', result)
        self.assertNotIn("0.1.0", result)

    def test_set_version_in_build_file_content_with_kotlin_assignment_syntax(self) -> None:
        # arrange
        content = 'versionCode = 5\nversionName = "1.0.0"\n'

        # act
        result = TFCPS_CodeUnitSpecific_Android_Functions.set_version_in_build_file_content(content, "1.0.1")

        # assert
        self.assertEqual('versionCode = 1000001\nversionName = "1.0.1"\n', result)

    def test_set_version_in_build_file_content_requires_exactly_one_version(self) -> None:
        with self.assertRaises(Exception):
            TFCPS_CodeUnitSpecific_Android_Functions.set_version_in_build_file_content('versionName "1.0.0"\n', "1.0.1")

    def test_get_dependencies_from_build_file_content(self) -> None:
        # act
        result = {dependency.dependencyname: dependency.current_version for dependency in TFCPS_CodeUnitSpecific_Android_Functions.get_dependencies_from_build_file_content(BUILD_FILE_CONTENT)}

        # assert
        self.assertEqual({
            "junit:junit": "4.13.2",
            "org.json:json": "20260814",
            "com.android.application": "9.1.0",
            "org.cyclonedx.bom": "3.6.1",
        }, result)

    def test_set_dependency_version_of_dependency(self) -> None:
        # act
        result = TFCPS_CodeUnitSpecific_Android_Functions.set_dependency_version_in_build_file_content(BUILD_FILE_CONTENT, "junit:junit", "4.14.0")

        # assert
        self.assertIn("testImplementation 'junit:junit:4.14.0'", result)
        self.assertIn('testImplementation "org.json:json:20260814"', result)

    def test_set_dependency_version_of_plugin(self) -> None:
        # act
        result = TFCPS_CodeUnitSpecific_Android_Functions.set_dependency_version_in_build_file_content(BUILD_FILE_CONTENT, "org.cyclonedx.bom", "3.7.0")

        # assert
        self.assertIn('id("org.cyclonedx.bom") version("3.7.0")', result)
        self.assertIn("id 'com.android.application' version '9.1.0'", result)

    def test_get_group_and_artifact_of_dependency(self) -> None:
        self.assertEqual(("junit", "junit"), TFCPS_CodeUnitSpecific_Android_Functions.get_group_and_artifact_of_dependency("junit:junit"))
        self.assertEqual(("com.android.application", "com.android.application.gradle.plugin"), TFCPS_CodeUnitSpecific_Android_Functions.get_group_and_artifact_of_dependency("com.android.application"))

    def test_normalize_released_version(self) -> None:
        self.assertEqual("1.2.3", TFCPS_CodeUnitSpecific_Android_Functions.normalize_released_version("1.2.3"))
        self.assertEqual("1.2.0", TFCPS_CodeUnitSpecific_Android_Functions.normalize_released_version("1.2"))
        self.assertIsNone(TFCPS_CodeUnitSpecific_Android_Functions.normalize_released_version("1.2.0-alpha01"))
        self.assertIsNone(TFCPS_CodeUnitSpecific_Android_Functions.normalize_released_version("20260814"))

    def test_get_script_which_preserves_exit_code(self) -> None:
        # act
        result = TFCPS_CodeUnitSpecific_Android_Functions.get_script_which_preserves_exit_code(["gradlew", "--console=plain", "verifyRoborazziDebug"], "build/outputs/roborazzi-comparison", "GradleExitCode.txt")

        # assert
        self.assertEqual("mkdir -p build/outputs/roborazzi-comparison; bash gradlew --console=plain verifyRoborazziDebug; echo $? > build/outputs/roborazzi-comparison/GradleExitCode.txt", result)

    def test_get_upload_key_environment_variables_for_runner_resolves_the_upload_key(self) -> None:
        # arrange: the base64-encoding is wrapped, like the base64-tool writes it
        sc = MagicMock(spec=ScriptCollectionCore)
        sc.resolve_environment_variables.return_value = {"Android_Signing_Keystore": "a2V5\nc3RvcmU=", "Android_Signing_StorePassword": "store-password", "Android_Signing_KeyAlias": "upload", "Android_Signing_KeyPassword": "key-password"}

        # act
        result = TFCPS_AndroidBuildTools.get_upload_key_environment_variables_for_runner(sc)

        # assert: the values are resolved like required environment-variables and not only taken from the environment
        self.assertEqual({"SC_ANDROID_SIGNING_KEYSTORE_BASE64": "a2V5c3RvcmU=", "SC_ANDROID_SIGNING_STORE_PASSWORD": "store-password", "SC_ANDROID_SIGNING_KEY_ALIAS": "upload", "SC_ANDROID_SIGNING_KEY_PASSWORD": "key-password"}, result)
        self.assertEqual(["Android_Signing_Keystore", "Android_Signing_StorePassword", "Android_Signing_KeyAlias", "Android_Signing_KeyPassword"], sc.resolve_environment_variables.call_args[0][0])

    def test_get_upload_key_environment_variables_for_runner_fails_if_the_upload_key_can_not_be_resolved(self) -> None:
        # arrange
        sc = MagicMock(spec=ScriptCollectionCore)
        sc.resolve_environment_variables.side_effect = ValueError("The value of the environment-variable 'Android_Signing_Keystore' is unknown.")

        # act & assert
        with self.assertRaises(ValueError):
            TFCPS_AndroidBuildTools.get_upload_key_environment_variables_for_runner(sc)

    def test_get_app_signing_environment_variable_name(self) -> None:
        self.assertEqual("Android_AppSigning_MyApp_Keystore", TFCPS_AndroidBuildTools.get_app_signing_environment_variable_name("MyApp", "Keystore"))
        with self.assertRaises(ValueError):
            TFCPS_AndroidBuildTools.get_app_signing_environment_variable_name("MyApp", "Unknown")

    def test_get_app_signing_environment_variables_for_runner_returns_nothing_without_app_signing_key(self) -> None:
        self.assertEqual({}, TFCPS_AndroidBuildTools.get_app_signing_environment_variables_for_runner({"Android_Signing_Keystore": "a2V5", "Android_AppSigning_OtherApp_Keystore": "a2V5"}, "MyApp"))

    def test_get_app_signing_environment_variables_for_runner_returns_the_app_signing_key(self) -> None:
        # arrange: the names are given upper-cased (like Windows exposes them via os.environ) and the base64-encoding wrapped
        environment = {"ANDROID_APPSIGNING_MYAPP_KEYSTORE": "a2V5\nc3RvcmU=", "ANDROID_APPSIGNING_MYAPP_STOREPASSWORD": "store-password", "ANDROID_APPSIGNING_MYAPP_KEYALIAS": "myapp", "ANDROID_APPSIGNING_MYAPP_KEYPASSWORD": "key-password"}

        # act
        result = TFCPS_AndroidBuildTools.get_app_signing_environment_variables_for_runner(environment, "MyApp")

        # assert
        self.assertEqual({"SC_ANDROID_APP_SIGNING_KEYSTORE_BASE64": "a2V5c3RvcmU=", "SC_ANDROID_APP_SIGNING_STORE_PASSWORD": "store-password", "SC_ANDROID_APP_SIGNING_KEY_ALIAS": "myapp", "SC_ANDROID_APP_SIGNING_KEY_PASSWORD": "key-password"}, result)

    def test_get_app_signing_environment_variables_for_runner_fails_for_a_partially_given_app_signing_key(self) -> None:
        with self.assertRaises(ValueError):
            TFCPS_AndroidBuildTools.get_app_signing_environment_variables_for_runner({"Android_AppSigning_MyApp_Keystore": "a2V5", "Android_AppSigning_MyApp_KeyAlias": "myapp"}, "MyApp")

    def test_get_app_signing_environment_variables_for_runner_fails_for_an_invalid_keystore(self) -> None:
        environment = {"Android_AppSigning_MyApp_Keystore": "not base64!", "Android_AppSigning_MyApp_StorePassword": "a", "Android_AppSigning_MyApp_KeyAlias": "b", "Android_AppSigning_MyApp_KeyPassword": "c"}
        with self.assertRaises(ValueError):
            TFCPS_AndroidBuildTools.get_app_signing_environment_variables_for_runner(environment, "MyApp")

    def test_get_script_which_signs_apk_with_app_signing_key(self) -> None:
        # act
        result = TFCPS_AndroidBuildTools.get_script_which_signs_apk_with_app_signing_key("build/outputs/apk/release")

        # assert: the apk keeps its alignment (reproducible build) and the passwords are not part of the command-line
        self.assertTrue(result.startswith("(set -e; apk_folder=build/outputs/apk/release; "))
        self.assertIn("apksigner\" sign --alignment-preserved --ks \"$app_signing_keystore_file\"", result)
        self.assertIn("--ks-pass env:SC_ANDROID_APP_SIGNING_STORE_PASSWORD --key-pass env:SC_ANDROID_APP_SIGNING_KEY_PASSWORD", result)
        self.assertIn("apksigner\" verify", result)
        self.assertTrue(result.endswith(")"))

    @staticmethod
    def __create_scriptcollectioncore_which_resolves(resolved_values: dict[str, str]) -> MagicMock:
        """Returns a ScriptCollectionCore whose resolve_optional_environment_variables returns the given values."""
        sc = MagicMock(spec=ScriptCollectionCore)
        sc.log = MagicMock(spec=SCLog)
        sc.resolve_optional_environment_variables.return_value = resolved_values
        return sc

    def test_get_productive_build_command_with_app_signing_keeps_the_command_without_app_signing_key(self) -> None:
        # arrange
        sc = TFCPS_AndroidTests.__create_scriptcollectioncore_which_resolves({})

        # act
        build_command, environment_variables = TFCPS_AndroidBuildTools.get_productive_build_command_with_app_signing("bash gradlew assembleRelease", "build/outputs/apk/release", "MyApp", sc)

        # assert
        self.assertEqual("bash gradlew assembleRelease", build_command)
        self.assertEqual({}, environment_variables)
        sc.log.log.assert_called_once()

    def test_get_productive_build_command_with_app_signing_appends_the_signing(self) -> None:
        # arrange
        sc = TFCPS_AndroidTests.__create_scriptcollectioncore_which_resolves({"Android_AppSigning_MyApp_Keystore": "a2V5", "Android_AppSigning_MyApp_StorePassword": "a", "Android_AppSigning_MyApp_KeyAlias": "b", "Android_AppSigning_MyApp_KeyPassword": "c"})

        # act
        build_command, environment_variables = TFCPS_AndroidBuildTools.get_productive_build_command_with_app_signing("bash gradlew assembleRelease", "build/outputs/apk/release", "MyApp", sc)

        # assert: the values are resolved like required environment-variables, but optional
        self.assertEqual("bash gradlew assembleRelease && "+TFCPS_AndroidBuildTools.get_script_which_signs_apk_with_app_signing_key("build/outputs/apk/release"), build_command)
        self.assertEqual("a2V5", environment_variables["SC_ANDROID_APP_SIGNING_KEYSTORE_BASE64"])
        self.assertEqual(["Android_AppSigning_MyApp_Keystore", "Android_AppSigning_MyApp_StorePassword", "Android_AppSigning_MyApp_KeyAlias", "Android_AppSigning_MyApp_KeyPassword"], sc.resolve_optional_environment_variables.call_args[0][0])
