# Remote-build (operating-system-bound build-steps)

## Overview

Some build-steps can only be produced on a specific operating-system, or require a toolchain (e.g. the Android-SDK/NDK) that is deliberately not part of the general-purpose Debian-build-pipeline-image anymore:

- Flutter `windows`-builds must be built on Windows.
- Flutter `macos`-desktop-builds and `ios`-builds must be built on macOS.
- Flutter `android`-builds (`appbundle` and `apk`) require the Android-SDK/NDK, which lives only in the dedicated
  `SCTaskRunnerAndroid`-image, not in SCBuilder itself.
- All gradle-tasks of a native android-codeunit (`TFCPS_CodeUnitSpecific_Android`: build, linting, testcases) require the
  Android-SDK as well and run on the same runner.

Neither the (Linux) Debian-build-pipeline nor (for macOS/iOS) a Windows-developer-client can produce these.
ScriptCollection therefore delegates such operating-system-/toolchain-bound steps to a **remote task-runner** that provides the required operating-system (or, for Android, the required toolchain inside a Linux-container).

The mechanism is generic and available to every codeunit-type (it lives in `TFCPS_CodeUnitSpecific_Base`, not only in the flutter-codeunit): `self.run_program_on_remote_runner(required_os, program, arguments, working_directory, result_folder, folders_which_are_not_transferred, environment_variables)`.
The actual transport/synchronization is implemented in `TFCPS_RemoteBuild`; the runners are the codeunits `SCTaskRunnerWindows`, `SCTaskRunnerMacOS`, `SCTaskRunnerIOS` and `SCTaskRunnerAndroid` (in the SCBuilder-repository), which each expose an HTTP-server.
`RunnerOperatingSystem.MacOS` and `RunnerOperatingSystem.IOS` are deliberately two separate values (not one shared "macOS" value) so that a macOS-desktop-build and an iOS-build of the same repository can be delegated to two different runners.

Flutter's `linux`-target is *not* part of this mechanism, even though it is also operating-system-bound in the sense that it needs the Linux-desktop-toolchain (clang/cmake/ninja/libgtk-3-dev): the (Linux-based) build-pipeline itself already runs on Linux, it just does not have that toolchain installed directly, so `TFCPS_CodeUnitSpecific_Flutter` instead runs `flutter build linux` in a plain, ad-hoc sibling-container of the `SCBuilder`-image (started and removed just for that one build-step) rather than delegating to a permanently-running task-runner.

## Flow

1. The client packs the **whole repository** (including the `.git`-folder, uncommitted changes and git-ignored files) into
   a tar-archive and sends it to the URL of the runner that provides the required operating-system. ScriptCollection does
   not enforce a scheme: the transfer uses HTTPS only if the configured URL uses it and the runner serves TLS (the runner
   serves plain http when it is started without a certificate, for example behind a TLS-terminating reverse-proxy).
   - git-ignored files and uncommitted changes are included on purpose: they are sometimes required for the build (for
     example signing-certificates for windows-builds). The runner is part of the build-infrastructure and is trusted exactly
     like the machine/container on which `scbuildcodeunits` runs and from which such secrets originate; therefore there is
     **no** secret-exclude-filter.
   - The only exception are the folders which the build-step states as `folders_which_are_not_transferred`: a folder
     which describes the machine the build was started on describes nothing on the runner. A flutter-codeunit states
     the `.dart_tool`-folder of its package this way, because its `package_config.json` holds the folder of every
     package of the app as an absolute path of that machine and the flutter-tool of the runner resolves the packages
     again only when that file is older than `pubspec.yaml` - a transferred one therefore makes the runner compile
     against folders which do not exist there. Such a folder is left out while the archive is packed and is not
     removed from the working-tree of the developer, which a tool of theirs (for example the dart-extension of an ide)
     may fill again at any moment anyway.
   - `run_program_on_remote_runner` additionally leaves out the build-artifacts the codeunit never reads:
     `<repository>/Other/Resources/Artifacts` (the artifacts of the whole product) and `<other codeunit>/Other/Artifacts`
     of every other codeunit. A codeunit uses another codeunit only through its own
     `Other/Resources/DependentCodeUnits`-folder, so nothing on the runner reads them, while they are easily hundreds of
     megabytes (for example exported container-images) and make the submit of the job run into the timeout of the
     request. The artifacts-folder of the codeunit itself is transferred.
2. The runner answers the submit **as soon as the archive has arrived** and does everything else in the job: it extracts
   the archive into a **fresh, empty workspace** (isolation), runs the requested program on its operating-system, and
   returns **only the folder the client stated its result is in** (the client states it as `result_folder` in the description of the job, see `JobSubmissionFormat`).
   - The extraction belongs to the job and not to the submit-request, because extracting the repository of a large
     codeunit takes minutes during which no data flows - the client and a reverse-proxy between them would run into
     their timeouts although the job is being prepared correctly. A client therefore sees a job which is already running
     while its repository is still being extracted, and a failing extraction is a failed job, not a failed request.
3. The client **writes the returned content into that same folder** of the local repository, so the build-step can
   continue with the result as if it had been produced locally. **Nothing is deleted for this** and nothing else of the
   local repository is touched.
4. The client deletes the job on the runner, which **deletes the runner-workspace immediately**, so no repository-content
   remains on the runner.

## Secrets for a build-step (environment-variables of a job)

A build-step can need a secret which must not be part of the transferred repository, for example the key which signs an app for a store.
Such a secret is given to the job as an **environment-variable**: `run_program_on_remote_runner(..., environment_variables)` sends them as part of the description of the job in the body of the submit (see `JobSubmissionFormat`; not as a header, because the size of a header is limited by every server which handles the request, for example by a reverse-proxy in front of the runner, while an environment-variable can contain a whole keystore), and the runner sets them (in addition to its own environment) **only for the program of that job**.

- The values are neither part of the transferred repository nor of the result nor of a log: the runner logs only their names.
- The runner states the names of the environment-variables it applied in the answer of the submit.
  A runner of a version which does not support environment-variables ignores them, so a client refuses such a runner if it sends environment-variables - otherwise the job would run without them (for example an app which is meant to be signed for a store would be built with the debug-key).

### Signing of android-apps

`TFCPS_CodeUnitSpecific_Android` and the `android`-target of `TFCPS_CodeUnitSpecific_Flutter` use this to sign the release-build of a **productive build** (target-environment-type `Productive`) with the upload-key, so that the app-bundle in the artifact `BuildResult_AAB` can be uploaded to Google Play and the apk in the artifact `BuildResult_APK` is signed by the developer (see "Reproducible android-builds"):

| Environment-variable on the machine which builds (for example the build-pipeline) | Content                                                        | Environment-variable for gradle on the runner              |
| --------------------------------------------------------------------------------- | -------------------------------------------------------------- | ---------------------------------------------------------- |
| `Android_Signing_Keystore`                                                        | base64-encoding of the keystore-file (line-breaks are ignored) | `SC_ANDROID_SIGNING_STORE_FILE` (path of a temporary file) |
| `Android_Signing_StorePassword`                                                   | password of the keystore                                       | `SC_ANDROID_SIGNING_STORE_PASSWORD`                        |
| `Android_Signing_KeyAlias`                                                        | alias of the upload-key                                        | `SC_ANDROID_SIGNING_KEY_ALIAS`                             |
| `Android_Signing_KeyPassword`                                                     | password of the upload-key                                     | `SC_ANDROID_SIGNING_KEY_PASSWORD`                          |

- For a productive build all four are required; the build fails if one is missing.
- They are deliberately not declared as required environment-variables of the product (in its `ProductInformation.xml`), because then every build - also the one of a developer, which is not signed with the upload-key - would require them. They are resolved from the same sources by `ScriptCollectionCore.resolve_environment_variables` (see `TFCPS_AndroidBuildTools.get_upload_key_environment_variables_for_runner`): from the machine-wide environment-variables-configuration-file (`<configuration-folder>/TFCPS/EnvironmentVariables.csv`) if it defines them, otherwise from the environment (which is how a build-pipeline provides them from its own secret-store).
- On the runner the keystore is written into a temporary file outside of the workspace of the job, which is removed when gradle ends.
- The `signingConfig` of the release-build-type in the `build.gradle` of the codeunit (for a flutter-codeunit: in `android/app/build.gradle` respectively `build.gradle.kts` of its package) reads the `SC_ANDROID_SIGNING_*`-variables (see the docstring of `TFCPS_CodeUnitSpecific_Android_Functions`).
- After the build it is verified that the app-bundle is signed and that it is not signed with the debug-key.
- Every other build (for example `QualityCheck` on a developer-machine) is signed with the debug-key of the runner, so the app can be built and installed for testing without the upload-key.
- A build-container - the one of a containerized build (`scbuildcodeunits -c`) as well as the job-container of a build-pipeline whose runner mounts the configuration-folder - gets the `TFCPS`-folder of the configuration-folder mounted, so a value which `EnvironmentVariables.csv` defines as `literal` or as `file` with a relative path (a file next to it) is available there as well. A value which is only set in the environment of the host is not forwarded into the build-container, because only required environment-variables are forwarded; a machine which provides the upload-key only that way declares the four `Android_Signing_*`-variables in `<configuration-folder>/TFCPS/AdditionalRequiredEnvironmentVariables.txt`.

The runner has to run a version of ScriptCollection which supports environment-variables of a job (4.4.73 or newer).

#### Signing of the apk with the app-signing-key

The app-bundle is what is uploaded to Google Play, so it is signed with the upload-key.
The apk is what the users install - directly or via a store which publishes the apk of the developer (see "Reproducible android-builds") - so it has to be signed with the **app-signing-key**: the key which decides about the identity of the app on the devices of the users.
With Play App Signing that is the key Google Play signs the app with; if the own app-signing-key was uploaded to Google Play and the apk is signed with the same key, the app can be updated from both sources without reinstalling it.

In a productive build the apk is therefore signed again with the app-signing-key of the codeunit after the build, if it is given by these environment-variables (`<codeunit>` is the name of the codeunit, because every app has its own app-signing-key):

| Environment-variable on the machine which builds (for example the build-pipeline) | Content                                                        |
| --------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| `Android_AppSigning_<codeunit>_Keystore`                                          | base64-encoding of the keystore-file (line-breaks are ignored) |
| `Android_AppSigning_<codeunit>_StorePassword`                                     | password of the keystore                                       |
| `Android_AppSigning_<codeunit>_KeyAlias`                                          | alias of the app-signing-key                                   |
| `Android_AppSigning_<codeunit>_KeyPassword`                                       | password of the app-signing-key                                |

- They are optional and therefore not declared as required environment-variables (which would make every build of the product require them), but they are resolved from the same sources by `ScriptCollectionCore.resolve_optional_environment_variables`: from the machine-wide environment-variables-configuration-file (`<configuration-folder>/TFCPS/EnvironmentVariables.csv`) if it defines them, otherwise from the environment (which is how a build-pipeline provides them).
- If none of them is defined, the apk stays signed with the upload-key, which is logged. If only some of them are defined, the build fails, because that is a mistake in the configuration.
- The apk is signed by `apksigner` of the newest android-build-tools of the runner, in the same job as the build. `apksigner` replaces the signature of the upload-key and is called with `--alignment-preserved`, so the content of the apk stays exactly as the android-gradle-plugin built it (otherwise a reproducible build would no longer be possible). Afterwards the signature is verified by `apksigner verify`.
- On the runner the keystore is written into a temporary file outside of the workspace of the job, which is removed when the signing ends; the passwords are given to `apksigner` as environment-variables and not as part of the command-line.
- A containerized build (`scbuildcodeunits -c`) gets the `TFCPS`-folder of the configuration-folder mounted, so a value which `EnvironmentVariables.csv` defines as `literal` or as `file` with a relative path (a file next to it) is available there as well. A value which is only set in the environment of the host is not forwarded into the build-container, because only required environment-variables are forwarded.
- `TFCPS_AndroidApkSignature.assert_is_signed_with_certificate` verifies that an apk is signed with exactly the certificate of a given SHA-256-fingerprint (the format of `AllowedAPKSigningKeys` of F-Droid). It is not used by the build yet.

## Java-version of android-builds

Every build-step of an android-app on the android-runner (all gradle-tasks of a `TFCPS_CodeUnitSpecific_Android`-codeunit, the `android`-target of a `TFCPS_CodeUnitSpecific_Flutter`-codeunit) runs with the java-version the gradle-project of the app states.
It is stated in the file `gradle/gradle-daemon-jvm.properties` of the gradle-project - for a native android-codeunit `<codeunit>/<codeunit>/gradle/gradle-daemon-jvm.properties`, for a flutter-codeunit `android/gradle/gradle-daemon-jvm.properties` inside its package:

```properties
toolchainVersion=21
```

- Supported are the java-major-versions `17`, `21` and `25`, which are the JDKs the `SCTaskRunnerAndroid`-image provides in `/usr/local/java/<major>`.
- The statement is **required**. There is no default, because the java-version is part of what decides about the result of the build (see "Reproducible android-builds"). A build of an app which does not state it, which states it more than once or which states an unsupported version fails before anything is sent to a runner.
- The job gets `JAVA_HOME=/usr/local/java/<major>` as environment-variable (see "Secrets for a build-step"), so gradle and flutter use that JDK, and the runner lets `java` in `PATH` follow `JAVA_HOME`.
- `gradle/gradle-daemon-jvm.properties` is the file in which gradle itself (version 8.8 or newer) states the java-version of the gradle-daemon (it can be generated by `gradlew updateDaemonJvm --jvm-version=21`). Gradle, ScriptCollection and a store which builds the app from its sourcecode therefore all read the same statement.

## Reproducible android-builds

A store which builds an app from its sourcecode itself - for example F-Droid - can publish the apk signed by the developer instead of one signed by the store, if its own build of a version is identical to the apk of the developer apart from the signature ("reproducible build").
The android-builds of ScriptCollection are made for that:

- The apk in the artifact `BuildResult_APK` is built the way such a store builds it: by `gradlew assembleRelease` for a native android-codeunit and by `flutter build apk --release` (universal apk, not split per ABI) for a flutter-codeunit. It is not derived from the app-bundle.
- The java-version is stated by the app (see "Java-version of android-builds"), the gradle-version by its gradle-wrapper and the versions of the plugins and dependencies by its build-files.
- The versionCode is derived from the version of the codeunit and written into the repository by the common tasks (`<major>*1000000+<minor>*1000+<patch>`, for example `1.3.0` results in `1003000`): into the `build.gradle` of a native android-codeunit and as build-number into the `pubspec.yaml` of a flutter-package which contains an android-project (`version: 1.3.0+1003000`). A store which builds the app from its sourcecode therefore gets the same versionCode from the tagged commit.
- A flutter-app states the exact flutter-version it is built with in the `environment`-section of the `pubspec.yaml` of its package (`flutter: "3.47.4"`, not a range). This is **required**, there is no default. The android-build fails before it starts if the runner has another flutter-version, and flutter itself checks the statement as well (`flutter pub get` fails with another flutter-version), also in the build of a store.
- A productive build signs the apk with the app-signing-key of the developer, if it is given (see "Signing of the apk with the app-signing-key"). Use a key which never changes for that: a store which publishes the apk of the developer accepts only updates signed with the same key.

What the app and the recipe of the store additionally have to fulfill (not verified by ScriptCollection):

- The recipe of the store has to use the same versions: the same java-major-version (for example by installing the JDK of the version from `gradle/gradle-daemon-jvm.properties`), for a flutter-app the flutter-version of its `pubspec.yaml`, and the same android-build-tools and android-NDK.
- The universal apk of a flutter-app requires a recipe which builds a universal apk as well (see the finding `OTH-6`).
  The JDK of `SCTaskRunnerAndroid` is an Eclipse-Temurin-build while the build-server of F-Droid uses the openjdk of Debian; whether they produce identical class-files is assumed for the same major-version, but not guaranteed.
- The app must not put anything into its build which differs from build to build: no build-timestamp, no git-commit-id which is not part of the version, no absolute path of the build-machine.
  Native code (NDK/CMake) is especially sensitive to the latter, because the runner builds every job in a different workspace-folder.
- The app should disable the dependency-metadata which the android-gradle-plugin otherwise puts into an apk and an app-bundle (`android { dependenciesInfo { includeInApk = false; includeInBundle = false } }`): it is encrypted for Google and is rejected by F-Droid.
- Whether two builds are identical can be checked with `apksigcopier compare` (compares two apks ignoring their signatures) or `diffoscope`.

## Which error reaches the client

A runner separates a build which does not work from a runner which does not work:

- **The build fails** (the app does not compile, a test fails, whatever the delegated program reports): that is what the
  client asked for, so its **complete output** is transferred and printed, and the job ends with the exitcode of that
  program.
- **The runner itself fails** (it can not extract the transferred repository, can not start the program, or any other
  unexpected error): the client gets the statement that the runner failed plus an **error-id**, and a request which fails
  this way is answered with **500** without details. The details - stacktraces and paths inside the runner - are written
  to the log of the runner only, under that same error-id, because they state something about the internals of that
  runner which the one who waits for the build can not act on.

## What an interrupted connection to a runner means

A job runs on the runner independently of the connection to the client: an interrupted connection does not stop the build, and a runner states the result of every job it ran in its own log, also when no client is waiting for it any more.

The client therefore distinguishes two things while it waits for a job:

- The runner **answered** - including with an error-status. That is a defined answer and is reported immediately.
- The runner **could not be reached** (the connection was refused, reset or its answer was cut off). Requests which
  concern a job that already exists are then repeated for at most **five minutes**, because the build they belong to is
  still producing a result in the meantime. Submitting a job is never repeated: that would start a second build.

An interruption which lasts longer ends the build with the statement that its result is unknown here and that it may still be running on the runner.
A runner which is restarted meanwhile does not know the job any more (a runner holds its jobs in memory only), which the client reports as exactly that instead of as an unspecific `404`.

A connection counts as interrupted when it transports nothing for **five minutes**.
The exception is fetching the result:
the runner packs the complete build-output of the codeunit before it sends the first byte of it, so nothing is transported while that runs, and the client waits **an hour** for that one request.
This has to stay above the read-timeout of a reverse-proxy in front of a runner, so that its gateway-timeout - a defined answer - arrives instead of the client giving up on the connection first.

## Why only the result-folder comes back

A build-step produces its result in a folder which the code that delegates it already knows - a flutter-windows-build in `build/windows/x64/runner/Release`, a flutter-android-build in `build/app/outputs` (which contains the app-bundle and the apk), and so on; that is the folder the artifacts are copied from afterwards.
Everything else which changed in the workspace of the runner is not a result:

- **State of that machine**: `local.properties` pointing at the SDK-path of the runner, `.dart_tool`-files containing its
  absolute paths, caches. Written into the repository of a developer, these are wrong there.
- **Content the client sent itself**, unchanged - there is no point in sending it back.

The earlier behavior (replacing the whole codeunit-folder with the one of the runner) additionally **deleted** the local codeunit-folder first.
That destroys everything of that codeunit which is not part of the answer of the runner, including files which are not in git and can therefore not be restored, and on Windows it can not even complete: the build-script of the codeunit runs in a folder below the codeunit, a folder a process runs in can not be removed there, so the deletion fails in the middle and leaves the codeunit incomplete.

## Why windows-, macos-, ios- and android-builds use a runner

The flutter-codeunit delegates `windows`-, `macos`-, `ios`- and `android`-builds to a runner - even a windows-build started on a Windows-developer-client is delegated to the Windows-runner if a Windows-runner is configured.
The reason is **uniform builds**:
every build of a given target is produced in the same, defined environment, independent of which developer-machine or pipeline triggered it.
This avoids subtle differences between locally-built and pipeline-built artifacts.
For `android` there is the additional reason that the Android-SDK/NDK is not installed anywhere except on the Android-runner.

The one exception is the `windows`-target: if none of the configured runners provides Windows (which includes that no runner is configured at all; a runner for another operating-system, for example an Android-runner, can not build the windows-target), the process itself runs on Windows (a build in a container never does) and the local prerequisites are available (`flutter` and a Visual-Studio-installation with the C++-toolchain, detected via `vswhere`), the windows-target is built locally instead, with a warning that this build is not produced in the uniform environment of a runner.
Otherwise a windows-build without a configured Windows-runner fails like the other targets.

## Runner-configuration (client-side)

The client needs the URL and basic-auth-credentials of the runners.
Two sources are supported (analogous to how custom NuGet-sources for C#-dependencies are configured):

1. **`~/.ScriptCollection/TFCPS/Runner.csv`** (primarily for developer-clients): one line per runner in the format
   `url;user;password`.
2. **Environment-variables** (primarily for the build-pipeline): `Runner_<name>_URL`, `Runner_<name>_Username` and
   `Runner_<name>_Password`.

If neither source defines a runner, the remote-build fails with an error (except for the local windows-build described above).
The configuration does not state which runner provides which operating-system; instead each configured runner is queried (via its `GET /os`-endpoint) and the one matching the required operating-system is used.

## Runners

The runners are the codeunits `SCTaskRunnerWindows`, `SCTaskRunnerMacOS`, `SCTaskRunnerIOS` and `SCTaskRunnerAndroid` in the SCBuilder-repository.
`SCTaskRunnerWindows`, `SCTaskRunnerMacOS` and `SCTaskRunnerIOS` run natively on a Windows- respectively macOS-host (there are no macOS-containers, and the native toolchains - Visual Studio, Xcode - are required).
`SCTaskRunnerAndroid` runs as a **container** instead - unlike a Windows- or macOS-toolchain, the Android-SDK/NDK works inside a Linux-container, so it is delivered as a permanently-running container-image (analogous in spirit to how SCGitHubRunner is a permanently-running container) instead of a native installation.
All of them share the same server-logic, which lives in `ScriptCollection.TFCPS.SCTaskRunnerServer`.

### Metrics

Every runner provides the endpoint `GET /metrics`, which returns the metrics of the runner in the text-based exposition-format of Prometheus.
Like every other endpoint it requires the basic-auth-credentials of the runner.
It contains only the amount of jobs which are currently running, without any detail about these jobs:

```text
# HELP sctaskrunner_running_jobs Amount of jobs which are currently running on this runner.
# TYPE sctaskrunner_running_jobs gauge
sctaskrunner_running_jobs 2
```

A job counts as running from its submit until its program has ended, which includes the extraction of its repository.
