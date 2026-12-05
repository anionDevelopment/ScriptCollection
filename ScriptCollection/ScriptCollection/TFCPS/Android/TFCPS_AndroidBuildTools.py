import os
import re
import shlex
import base64
import binascii
import zipfile
from ...GeneralUtilities import GeneralUtilities
from ...SCLog import LogLevel
from ...ScriptCollectionCore import ScriptCollectionCore


class TFCPS_AndroidBuildTools:
    """Implements what every codeunit-type which builds an android-app on an android-task-runner (see SCTaskRunnerAndroid
    and the remote-build-article in the reference) needs in the same way: the native android-app
    (TFCPS_CodeUnitSpecific_Android) as well as the android-target of a flutter-app (TFCPS_CodeUnitSpecific_Flutter).

    Java-version: the build of an android-app has to be reproducible, so that a store which builds the app itself from
    its sourcecode (for example F-Droid) produces exactly the same app and can therefore publish the app signed by its
    developer. The java-version is part of what decides about the result, so it is not chosen by the machine which builds
    the app but has to be stated by the gradle-project of the app itself, in the file "gradle/gradle-daemon-jvm.properties"
    (for example "toolchainVersion=21"). That is the file in which gradle (from version 8.8 on) states the java-version
    of the gradle-daemon, so gradle itself, this implementation and a store which builds the app all read the same
    statement. There is deliberately no default: an app which does not state its java-version can not be built.
    The runner provides the JDKs of the java-versions listed in supported_java_major_versions in the folders returned by
    get_java_home_on_runner; the build-step of the app gets the stated one as JAVA_HOME (see
    get_environment_variables_for_runner).

    Signing: a productive build is signed with the upload-key of the developer (see
    get_upload_key_environment_variables_for_runner and get_script_which_signs_with_upload_key). The app-bundle is what is
    uploaded to Google Play, so the upload-key is the right key for it. The apk however is what the users install (directly
    or via a store which publishes the apk of the developer, for example F-Droid with a reproducible build), so in a
    productive build it is signed again with the app-signing-key of the app, if that key is given (see
    get_app_signing_environment_variables_for_runner and get_script_which_signs_apk_with_app_signing_key). The
    app-signing-key is the key which decides about the identity of the app on the devices of the users: with Play App
    Signing it is the key Google Play signs the app with, so an app whose own app-signing-key was uploaded to Google Play and
    whose apk is signed with the same key can be updated from both sources. Without that key the apk stays signed with the
    upload-key."""

    # The java-major-versions whose JDK the android-task-runner provides (see the Dockerfile of SCTaskRunnerAndroid).
    supported_java_major_versions: list[str] = ["17", "21", "25"]

    # The file of a gradle-project in which gradle states the java-version of the gradle-daemon, and the property in it
    # which contains that java-version.
    __daemon_jvm_criteria_file_relative_to_gradle_project: str = "gradle/gradle-daemon-jvm.properties"
    __java_version_property_name: str = "toolchainVersion"

    # The environment-variables (of the machine which runs the build, for example the build-pipeline) which contain the
    # upload-key of a productive build, mapped to the environment-variables of the build-step on the runner which
    # receive them. The keystore is given as the base64-encoding of the keystore-file, because an environment-variable
    # can not contain a file.
    __signing_environment_variables: dict[str, str] = {
        "Android_Signing_Keystore": "SC_ANDROID_SIGNING_KEYSTORE_BASE64",
        "Android_Signing_StorePassword": "SC_ANDROID_SIGNING_STORE_PASSWORD",
        "Android_Signing_KeyAlias": "SC_ANDROID_SIGNING_KEY_ALIAS",
        "Android_Signing_KeyPassword": "SC_ANDROID_SIGNING_KEY_PASSWORD",
    }

    # The suffixes of the environment-variables (of the machine which runs the build) which contain the app-signing-key of
    # a codeunit, mapped to the environment-variables of the build-step on the runner which receive them. The complete
    # name of such an environment-variable is "Android_AppSigning_<codeunit-name>_<suffix>" (see
    # get_app_signing_environment_variable_name), because several apps can be built in the same build-pipeline and every
    # app has its own app-signing-key.
    __app_signing_environment_variable_suffixes: dict[str, str] = {
        "Keystore": "SC_ANDROID_APP_SIGNING_KEYSTORE_BASE64",
        "StorePassword": "SC_ANDROID_APP_SIGNING_STORE_PASSWORD",
        "KeyAlias": "SC_ANDROID_APP_SIGNING_KEY_ALIAS",
        "KeyPassword": "SC_ANDROID_APP_SIGNING_KEY_PASSWORD",
    }

    # The name the subject of the debug-certificate of the android-sdk contains ("CN=Android Debug,O=Android,C=US").
    __subject_of_the_debug_certificate: bytes = b"Android Debug"

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_version_code(version: str) -> int:
        """Returns the versionCode for the given version. Android requires that the versionCode of an update is greater
        than the one of the installed app, so it is derived from the version: every part of the version gets 3 digits (for
        example "1.2.3" results in 1002003). The versionCode is part of the app, so deriving it from the version (which is
        part of the repository) also keeps the build reproducible."""
        match = re.match(r"^(\d+)\.(\d+)\.(\d+)$", version)
        GeneralUtilities.assert_condition(match is not None, f'"{version}" is not a version in the format "<major>.<minor>.<patch>".')
        major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
        GeneralUtilities.assert_condition(minor < 1000 and patch < 1000, f'The minor- and the patch-part of the version "{version}" must be less than 1000 to be representable as versionCode.')
        result = major*1000000+minor*1000+patch
        # 2100000000 is the greatest versionCode google-play accepts.
        GeneralUtilities.assert_condition(result <= 2100000000, f'The version "{version}" is too large to be representable as versionCode.')
        return result

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_java_version_file(gradle_project_folder: str) -> str:
        """Returns the file of the given gradle-project which states the java-version its build uses."""
        return os.path.join(gradle_project_folder, TFCPS_AndroidBuildTools.__daemon_jvm_criteria_file_relative_to_gradle_project)

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_java_major_version(gradle_project_folder: str) -> str:
        """Returns the java-major-version (for example "21") which the given gradle-project states in its file
        "gradle/gradle-daemon-jvm.properties". A gradle-project which does not state one, or which states one the
        android-task-runner does not provide, can not be built."""
        java_version_file = TFCPS_AndroidBuildTools.get_java_version_file(gradle_project_folder)
        GeneralUtilities.assert_condition(os.path.isfile(java_version_file), f'The gradle-project "{gradle_project_folder}" does not state the java-version its build uses. Add the file "{java_version_file}" with the content "{TFCPS_AndroidBuildTools.__java_version_property_name}=<java-major-version>", where <java-major-version> is one of {", ".join(TFCPS_AndroidBuildTools.supported_java_major_versions)}. There is no default, because the java-version is part of what makes the build of the app reproducible.')
        return TFCPS_AndroidBuildTools.get_java_major_version_from_content(GeneralUtilities.read_text_from_file(java_version_file), java_version_file)

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_java_major_version_from_content(content: str, java_version_file: str) -> str:
        """Returns the java-major-version which the given content of a file "gradle/gradle-daemon-jvm.properties" states.
        'java_version_file' is only used to name the file in an error-message."""
        values: list[str] = []
        for line in content.splitlines():
            stripped_line = line.strip()
            # A line which is empty or which starts with "#" or "!" is a comment in a properties-file.
            if len(stripped_line) == 0 or stripped_line[0] in ("#", "!"):
                continue
            match = re.fullmatch(r"(?P<name>[^=:\s]+)\s*[=:]\s*(?P<value>.*)", stripped_line)
            if match is not None and match.group("name") == TFCPS_AndroidBuildTools.__java_version_property_name:
                values.append(match.group("value").strip())
        GeneralUtilities.assert_condition(len(values) == 1, f'"{java_version_file}" must contain the property "{TFCPS_AndroidBuildTools.__java_version_property_name}" exactly once, but it contains it {len(values)} time(s).')
        java_major_version = values[0]
        GeneralUtilities.assert_condition(java_major_version in TFCPS_AndroidBuildTools.supported_java_major_versions, f'"{java_version_file}" states the java-version "{java_major_version}", but only the java-major-versions {", ".join(TFCPS_AndroidBuildTools.supported_java_major_versions)} are supported.')
        return java_major_version

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_java_home_on_runner(java_major_version: str) -> str:
        """Returns the folder of the JDK of the given java-major-version on the android-task-runner. These folders are the
        documented interface of SCTaskRunnerAndroid (see its article "Running the runner")."""
        GeneralUtilities.assert_condition(java_major_version in TFCPS_AndroidBuildTools.supported_java_major_versions, f'The java-version "{java_major_version}" is not supported. Supported are the java-major-versions {", ".join(TFCPS_AndroidBuildTools.supported_java_major_versions)}.')
        return f"/usr/local/java/{java_major_version}"

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_environment_variables_for_runner(gradle_project_folder: str) -> dict[str, str]:
        """Returns the environment-variables every build-step of the given gradle-project on the android-task-runner gets:
        JAVA_HOME selects the JDK of the java-version the gradle-project states (see get_java_major_version). Gradle and
        flutter use the JDK which JAVA_HOME points to, and the runner lets "java" in PATH follow JAVA_HOME as well."""
        return {"JAVA_HOME": TFCPS_AndroidBuildTools.get_java_home_on_runner(TFCPS_AndroidBuildTools.get_java_major_version(gradle_project_folder))}

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_signing_environment_variables_for_runner(environment: dict[str, str]) -> dict[str, str]:
        """Returns the environment-variables which give the upload-key to the build-step on the runner, taken from the
        given environment-variables of this machine. The names are compared case-insensitively, because Windows exposes
        the names of environment-variables upper-cased via os.environ."""
        environment_upper = {name.upper(): value for name, value in environment.items()}
        missing_variables = [name for name in TFCPS_AndroidBuildTools.__signing_environment_variables if len((environment_upper.get(name.upper()) or GeneralUtilities.empty_string).strip()) == 0]
        GeneralUtilities.assert_condition(len(missing_variables) == 0, f'A productive build of an android-app is signed with the upload-key, which requires the environment-variable(s) {", ".join(missing_variables)}. "Android_Signing_Keystore" contains the base64-encoding of the keystore-file.')
        result: dict[str, str] = {}
        for name, name_on_runner in TFCPS_AndroidBuildTools.__signing_environment_variables.items():
            result[name_on_runner] = environment_upper[name.upper()]
        result["SC_ANDROID_SIGNING_KEYSTORE_BASE64"] = TFCPS_AndroidBuildTools.__get_keystore_base64(result["SC_ANDROID_SIGNING_KEYSTORE_BASE64"], "Android_Signing_Keystore")
        return result

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_upload_key_environment_variables_for_runner(sc: ScriptCollectionCore) -> dict[str, str]:
        """Returns the environment-variables which give the upload-key to the build-step on the runner (see
        get_signing_environment_variables_for_runner).
        The environment-variables of the upload-key are resolved by ScriptCollectionCore.resolve_environment_variables, so
        they come from the same sources as the required environment-variables of a product and as the app-signing-key (see
        get_productive_build_command_with_app_signing): from the machine-wide environment-variables-configuration-file if
        it defines them, otherwise from the environment. They are required for a productive build, so this fails if one of
        them can not be determined. They are not declared as required environment-variables of a product, because then
        every build of the product - also the one of a developer, which is not signed with the upload-key - would require
        them."""
        upload_key = sc.resolve_environment_variables(list(TFCPS_AndroidBuildTools.__signing_environment_variables), 'the signing of a productive build of an android-app with the upload-key ("Android_Signing_Keystore" contains the base64-encoding of the keystore-file)')
        return TFCPS_AndroidBuildTools.get_signing_environment_variables_for_runner(upload_key)

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_app_signing_environment_variable_name(codeunit_name: str, suffix: str) -> str:
        """Returns the name of the environment-variable which contains the given part (the suffix "Keystore",
        "StorePassword", "KeyAlias" or "KeyPassword") of the app-signing-key of the given codeunit, for example
        "Android_AppSigning_MyApp_Keystore"."""
        GeneralUtilities.assert_condition(suffix in TFCPS_AndroidBuildTools.__app_signing_environment_variable_suffixes, f'"{suffix}" is not a part of an app-signing-key. The parts are {", ".join(TFCPS_AndroidBuildTools.__app_signing_environment_variable_suffixes)}.')
        return f"Android_AppSigning_{codeunit_name}_{suffix}"

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_app_signing_environment_variables_for_runner(environment: dict[str, str], codeunit_name: str) -> dict[str, str]:
        """Returns the environment-variables which give the app-signing-key of the given codeunit to the build-step on the
        runner, taken from the given environment-variables of this machine (see
        get_app_signing_environment_variable_name for their names; "..._Keystore" contains the base64-encoding of the
        keystore-file). The names are compared case-insensitively, because Windows exposes the names of
        environment-variables upper-cased via os.environ.
        The result is empty if none of these environment-variables is set, because the app-signing-key is optional: then
        the apk is not signed with it (see the docstring of this class). If only some of them are set, this fails, because
        that is a mistake in the configuration of the build-pipeline which would otherwise silently result in an apk which
        is not signed with the app-signing-key."""
        environment_upper = {name.upper(): value for name, value in environment.items()}
        values: dict[str, str] = {}
        for suffix in TFCPS_AndroidBuildTools.__app_signing_environment_variable_suffixes:
            name = TFCPS_AndroidBuildTools.get_app_signing_environment_variable_name(codeunit_name, suffix)
            value = (environment_upper.get(name.upper()) or GeneralUtilities.empty_string).strip()
            if len(value) > 0:
                values[suffix] = value
        if len(values) == 0:
            return {}
        missing_variables = [TFCPS_AndroidBuildTools.get_app_signing_environment_variable_name(codeunit_name, suffix) for suffix in TFCPS_AndroidBuildTools.__app_signing_environment_variable_suffixes if suffix not in values]
        GeneralUtilities.assert_condition(len(missing_variables) == 0, f'The app-signing-key of the codeunit "{codeunit_name}" is given only partially: the environment-variable(s) {", ".join(missing_variables)} are missing. Either all or none of the environment-variables "Android_AppSigning_{codeunit_name}_*" have to be set.')
        result: dict[str, str] = {}
        for suffix, name_on_runner in TFCPS_AndroidBuildTools.__app_signing_environment_variable_suffixes.items():
            result[name_on_runner] = values[suffix]
        result["SC_ANDROID_APP_SIGNING_KEYSTORE_BASE64"] = TFCPS_AndroidBuildTools.__get_keystore_base64(result["SC_ANDROID_APP_SIGNING_KEYSTORE_BASE64"], TFCPS_AndroidBuildTools.get_app_signing_environment_variable_name(codeunit_name, "Keystore"))
        return result

    @staticmethod
    @GeneralUtilities.check_arguments
    def __get_keystore_base64(value: str, environment_variable_name: str) -> str:
        """Returns the base64-encoding of a keystore-file which is given by the environment-variable with the given name,
        without the line-breaks a base64-encoding is often wrapped into (for example by the base64-tool), which are not
        part of it. Fails if it is not a valid base64-encoding."""
        keystore_base64 = "".join(value.split())
        try:
            base64.b64decode(keystore_base64, validate=True)
        except binascii.Error as exception:
            raise ValueError(f'The environment-variable "{environment_variable_name}" does not contain a valid base64-encoding of the keystore-file.') from exception
        return keystore_base64

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_script_which_signs_with_upload_key(build_command: str) -> str:
        """Returns the bash-script which runs the given (already shell-quoted) build-command on the runner with the
        upload-key: it writes the keystore (which it gets base64-encoded in an environment-variable) into a temporary
        file outside of the workspace of the job, gives that file to the build via "SC_ANDROID_SIGNING_STORE_FILE" and
        removes it when the script ends, regardless of how it ends."""
        return "set -e; " \
            + 'keystore_file="$(mktemp)"; ' \
            + """trap 'rm -f "$keystore_file"' EXIT; """ \
            + """printf '%s' "$SC_ANDROID_SIGNING_KEYSTORE_BASE64" | base64 -d > "$keystore_file"; """ \
            + "unset SC_ANDROID_SIGNING_KEYSTORE_BASE64; " \
            + 'export SC_ANDROID_SIGNING_STORE_FILE="$keystore_file"; ' \
            + build_command

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_script_which_signs_apk_with_app_signing_key(apk_folder: str) -> str:
        """Returns the bash-command which signs the apk in the given folder (relative to the folder the job runs in; it has
        to contain exactly one apk) on the runner again with the app-signing-key, which it gets by the
        environment-variables of get_app_signing_environment_variables_for_runner. apksigner replaces the existing
        signature (the one of the upload-key) and does not keep signatures of other signers.
        "--alignment-preserved" keeps the alignment of the entries exactly as the android-gradle-plugin wrote it. Without
        it apksigner aligns the entries itself, which can move them; then the content of the apk would differ from the apk a
        store builds from the sourcecode, and a reproducible build would no longer be possible.
        apksigner is taken from the newest build-tools of the android-sdk of the runner: which version signs does not
        affect the content of the apk.
        The command runs in a subshell, so the temporary keystore-file is removed when the signing ends, regardless of how
        it ends, and the job fails if the signing or the verification of the signature fails."""
        return "(set -e; " \
            + f"apk_folder={shlex.quote(apk_folder)}; " \
            + 'apk_files=("$apk_folder"/*.apk); ' \
            + """if [ "${#apk_files[@]}" -ne 1 ] || [ ! -f "${apk_files[0]}" ]; then echo "Expected exactly one apk in $apk_folder, but found: ${apk_files[*]}" >&2; exit 1; fi; """ \
            + 'build_tools_folder="$(ls -d "$ANDROID_HOME"/build-tools/*/ | sort -V | tail -n 1)"; ' \
            + 'app_signing_keystore_file="$(mktemp)"; ' \
            + """trap 'rm -f "$app_signing_keystore_file"' EXIT; """ \
            + """printf '%s' "$SC_ANDROID_APP_SIGNING_KEYSTORE_BASE64" | base64 -d > "$app_signing_keystore_file"; """ \
            + "unset SC_ANDROID_APP_SIGNING_KEYSTORE_BASE64; " \
            + '"${build_tools_folder}apksigner" sign --alignment-preserved --ks "$app_signing_keystore_file" --ks-key-alias "$SC_ANDROID_APP_SIGNING_KEY_ALIAS" --ks-pass env:SC_ANDROID_APP_SIGNING_STORE_PASSWORD --key-pass env:SC_ANDROID_APP_SIGNING_KEY_PASSWORD "${apk_files[0]}"; ' \
            + '"${build_tools_folder}apksigner" verify "${apk_files[0]}")'

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_productive_build_command_with_app_signing(build_command: str, apk_folder: str, codeunit_name: str, sc: ScriptCollectionCore) -> tuple[str, dict[str, str]]:
        """Returns the (already shell-quoted) build-command of a productive build, extended by the signing of the apk in
        'apk_folder' with the app-signing-key of the given codeunit, together with the environment-variables this
        additionally needs on the runner.
        The environment-variables of the app-signing-key (see get_app_signing_environment_variable_name) are resolved by
        ScriptCollectionCore.resolve_optional_environment_variables, so they come from the same sources as the required
        environment-variables of a product (the machine-wide environment-variables-configuration-file, otherwise the
        environment), but they are optional: they are not declared as required, because then every build of the product
        would require them. If the app-signing-key is not given, the build-command is returned unchanged with no additional
        environment-variables, so the apk stays signed with the upload-key; that is logged."""
        names = [TFCPS_AndroidBuildTools.get_app_signing_environment_variable_name(codeunit_name, suffix) for suffix in TFCPS_AndroidBuildTools.__app_signing_environment_variable_suffixes]
        app_signing_key = sc.resolve_optional_environment_variables(names, f'the signing of the apk of the codeunit "{codeunit_name}" with its app-signing-key')
        app_signing_environment_variables = TFCPS_AndroidBuildTools.get_app_signing_environment_variables_for_runner(app_signing_key, codeunit_name)
        if len(app_signing_environment_variables) == 0:
            sc.log.log(f'The apk is not signed with the app-signing-key, because the environment-variables "Android_AppSigning_{codeunit_name}_*" are not defined (neither in the environment-variables-configuration-file nor in the environment). It stays signed with the upload-key.', LogLevel.Information)
            return build_command, {}
        sc.log.log("The apk is signed with the app-signing-key after the build.", LogLevel.Information)
        return build_command+" && "+TFCPS_AndroidBuildTools.get_script_which_signs_apk_with_app_signing_key(apk_folder), app_signing_environment_variables

    @staticmethod
    @GeneralUtilities.check_arguments
    def __get_signature_blocks(signed_file: str) -> list[bytes]:
        """Returns the signature-blocks of a jar-signed file (an app-bundle is jar-signed): the files "META-INF/*.RSA",
        "META-INF/*.DSA" and "META-INF/*.EC", which contain the certificate of the signer."""
        with zipfile.ZipFile(signed_file) as archive:
            return [archive.read(name) for name in archive.namelist() if re.fullmatch(r"META-INF/[^/]+\.(RSA|DSA|EC)", name, re.IGNORECASE)]

    @staticmethod
    @GeneralUtilities.check_arguments
    def is_signed(signed_file: str) -> bool:
        """Whether the given app-bundle is signed."""
        return len(TFCPS_AndroidBuildTools.__get_signature_blocks(signed_file)) > 0

    @staticmethod
    @GeneralUtilities.check_arguments
    def is_signed_with_debug_key(signed_file: str) -> bool:
        """Whether the given app-bundle is signed with the debug-key of an android-sdk. The certificate of that key is
        always issued to "CN=Android Debug,O=Android,C=US", whose name is contained in the signature-block as text."""
        return any(TFCPS_AndroidBuildTools.__subject_of_the_debug_certificate in block for block in TFCPS_AndroidBuildTools.__get_signature_blocks(signed_file))

    @staticmethod
    @GeneralUtilities.check_arguments
    def assert_is_signed_with_upload_key(app_bundle: str, build_file: str) -> None:
        """Verifies that the given app-bundle of a productive build is signed, but not with the debug-key. The app-bundle
        is checked and not the apk, because the app-bundle is always jar-signed while an apk for a newer android-version
        does not have to be. Both are signed by the same signing-config of the release-build-type of 'build_file'."""
        GeneralUtilities.assert_condition(TFCPS_AndroidBuildTools.is_signed(app_bundle), f'The app-bundle "{app_bundle}" is not signed. The release-build-type of "{build_file}" has to use the upload-key which is given by the environment-variables "SC_ANDROID_SIGNING_*" (see the docstring of TFCPS_CodeUnitSpecific_Android_Functions).')
        GeneralUtilities.assert_condition(not TFCPS_AndroidBuildTools.is_signed_with_debug_key(app_bundle), f'The app-bundle "{app_bundle}" is signed with the debug-key, so a store would reject it. The release-build-type of "{build_file}" has to use the upload-key which is given by the environment-variables "SC_ANDROID_SIGNING_*" (see the docstring of TFCPS_CodeUnitSpecific_Android_Functions).')
