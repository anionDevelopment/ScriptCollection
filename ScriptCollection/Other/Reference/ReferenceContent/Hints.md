# Hints

## Requirements

The following requirements from the [tools-list](https://github.com/anionDevelopment/ScriptCollection/blob/main/ScriptCollection/Other/Reference/ReferenceContent/Articles/RequirementsForCommonProjectStructure.md#tools) are required to build and run this code-unit:

- `coverage`
- `docfx`
- `docker`
- `git`
- `python`
- `reportgenerator`
- `scriptcollection`
- `vl2svg`

To create a release the following tools are also required:

- `gh`
- `twine`

## SBOM of node-codeunits

The SBOM of a node-codeunit is written as XML by `cyclonedx-npm`.
Since `@cyclonedx/cyclonedx-npm` 7.0.0 the XML-output requires the npm-package `xmlbuilder2`, which is not installed together with it anymore, so it has to be installed globally as well (a version which the `@cyclonedx/cyclonedx-library` used by `cyclonedx-npm` supports, currently `^3.0.2||^4.0.0`), for example `npm install -g xmlbuilder2@4.1.0`.
Otherwise the build fails with "No XmlStringifier available".

## IDE

The recommended IDE for this code-unit is [Visual Studio Code](https://code.visualstudio.com/).

It is recommended to enable word-wrap.

## Secret-scan of OCI-images

### Why an own scan is required

The secret-scan of the repository-content (betterleaks) can not find secrets which end up in a built image.
There are three independent reasons for that:

1. betterleaks does not look into archives. The image-artifacts are `*.tar`-files, so their content is skipped completely.
2. The default-ruleset detects provider-specific token-formats, but not the credential-shapes which occur when dependencies are installed (basic-auth inside an url, a generic `--password`-argument).
3. A part of the secrets is not a file at all: build-arguments, environment-variables and labels are stored in the image-metadata, not in the repository.

An image is published to a registry.
Everybody who is allowed to pull it can read these secrets - for the metadata not even a pull is necessary, `docker history` is enough.
Therefore the images are scanned separately.

### How a secret gets into an image

There are three ways, which have to be distinguished because they have different consequences:

- **Image-metadata.** A value passed via `--build-arg` is recorded in the `created_by`-entry of every layer built while the argument was in scope (visible as the `|<n> Name=Value …`-prefix), and a value assigned via `ENV` is stored permanently in the image-configuration. Both are part of the image-metadata and are therefore published together with the image.
- **Layer-content.** A file which is written during the image-build stays in its layer. Deleting it in a later instruction does **not** remove it, because the earlier layer remains part of the image. This is what happens when a package-manager writes credentials into a configuration-file (`pip.conf`, `NuGet.Config`, `.npmrc`, `.netrc`) or when a private key is copied into the image.
- **Outside of the image.** The value is also visible in the process-list of the build-host and in the build-log. This is not covered by the scan; it is the reason why secrets should be passed via `RUN --mount=type=secret` instead of `--build-arg`.

### What is scanned

The scan is implemented in `TFCPS_OCIImageSecretScan`.
It exports the image with `docker save` and analyzes the resulting archive:

| Part                                                        | Checked for                                                                                                       |
| ----------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| image-history (`created_by`), environment-variables, labels | private keys, credentials inside an url, assignments whose name indicates a secret (`…Password=…`, `…Token=…`, …) |
| content of the files of every layer                         | private keys, credentials inside an url                                                                           |

The name-based heuristic is deliberately **not** applied to the content of the layer-files: a base-image contains thousands of translation-resources and sample-configurations in which a word like `Password` is a label and not a secret, which would drown the real findings in false positives.

Only files whose name indicates credentials (`*.key`, `*.pfx`, `.npmrc`, `pip.conf`, …) or whose extension indicates configuration are read, and only their first megabyte, so the scan stays fast (a few seconds per gigabyte).

A finding never contains the secret itself, because the findings are written to the build-log: passwords inside an url are masked and an assignment is reported by its name only.

### Allowlisting

Known false positives of the image-scan are declared in `<repository>/.ScriptCollection/SecretScanConfiguration.toml`.
This is a separate file: the `[[allowlists]]`-entries of `<repository>/.betterleaks.toml` only apply to the repository-scan.
The file is optional.

```toml
[[ignoredfindings]]
regexes = ['^file "etc/ssl/private/ssl-cert-snakeoil\.key" in image-layer: contains a private key$']
```

Every entry of `regexes` is a regular expression which is matched against the description of a finding (as it is written to the build-log, without the leading `image "<image>": `), not against a file-path.
A finding names the kind of the finding and, for a file, the path of the file inside the image, so an entry can be restricted to exactly one kind of finding in one file instead of hiding everything an image contains at that path.
A file which can not be parsed or an entry which is not a valid regular expression is ignored with a warning.

### Checking an image manually

`scsearchforsecretsinimage` scans any image which is available in the local docker-instance:

```cmd
scsearchforsecretsinimage -i myimage:1.0.0
scsearchforsecretsinimage -i myimage:1.0.0 -r C:\Repositories\MyProduct
```

The optional `-r` names a repository whose `.ScriptCollection/SecretScanConfiguration.toml` declares the findings which are ignored.

Exit-codes:

| Exit-code | Meaning                                                                                      |
| --------- | -------------------------------------------------------------------------------------------- |
| 0         | no error occurred and no secret was found                                                    |
| 1         | no error occurred and at least one secret was found                                          |
| 2         | an error occurred (for example the image is not available locally), so the result is unknown |

The distinction between 1 and 2 matters: "no secret found" and "the scan could not be performed" must not be treated the same way by a caller.

During `scbuildcodeunits` the same function is called automatically for every image built by a codeunit of the repository; a finding lets the build fail.

## The lock-file of the dependencies of a dotnet-codeunit

Every project of a dotnet-codeunit has one lock-file, `packages.lock.json`, next to its project-file.
It records which version of which package was resolved, including the transitive ones and the hash of each of them.
It belongs into the repository: it is what makes a build reproducible and what makes a changed dependency visible instead of silent.

There is exactly one file per project, and it covers every runtime the codeunit is built for.
That works because the project states its runtimes:

```xml
<TargetFramework>net10.0</TargetFramework>
<RuntimeIdentifiers>linux-x64;linux-arm64;win-x64</RuntimeIdentifiers>
```

The build restores **once**, without naming a runtime, and builds each runtime from that result with `--no-restore`.
A restore which names a runtime (`dotnet restore --runtime <rid>`) narrows the project to that one runtime and contradicts the file, which nuget reports as NU1004 - so do not restore per runtime.
Whether the declaration is present is checked before the build and the format-check of the project-file requires it, so a missing one is reported with the line which has to be added instead of with an error about the assets-file.

Because every restore of the codeunit works this way - the build, the linting, the testcases, the generation of the reference, and an ide which opens the solution - all of them read and write the same file.
There is nothing which has to be kept away from it and no second file under another name.

### When the build fails because of it

The build restores in locked mode as soon as the lock-file of every project of the codeunit exists.
Locked mode means:
resolve exactly what the file states, and fail instead of resolving something else.
Expect these two:

| Error  | What happened                                                                                                                                                        |
| ------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| NU1403 | The content of a package differs from the hash the file records. The same version of the same package delivers something else than it did when the file was written. |
| NU1004 | The dependencies of the project do not match the file anymore: a package-reference was added, removed or changed, or the stated runtimes changed.                    |

NU1403 is the interesting one.
It is not "a dependency was updated" - an update changes the version and therefore the project-file - but "the version which is pinned here delivers other content than before".
Treat it as a finding and not as something to be worked around: it happens when a feed was tampered with, when a package was republished under the same version, or when a package comes from a mirror which delivers something else.
Look at what changed before you update anything.

### How the file is updated

A change of the dependencies is meant to change the file, so the update is part of the change.
Run this in the repository whose dependency was changed:

```cmd
scupdatelockfiles
scupdatelockfiles -r <path-to-the-repository>
```

It restores the solution of every dotnet-codeunit of the repository and writes what was resolved into the lock-file of every project of it.
The same thing for a single codeunit and without the command is:

```cmd
dotnet restore <codeunit>\<codeunit>.sln
```

The diff of the file is what a reviewer reads afterwards: a new version, a new transitive package or a changed hash all appear there.
Commit it together with the changed project-file.

`scupdatedependencies` (`task bud`) does this on its own at the end of updating the dependencies of a dotnet-codeunit, so the file it leaves behind belongs to the commit of that update.
Note that nuget suggests `--force-evaluate` in the text of NU1004; that is only needed for a restore which runs in locked mode anyway, not for the plain restore above.

Three things which are worth knowing:

- **Do not delete the file to make an error go away.** Without it the restore resolves whatever a feed currently
  offers, and the build silently loses the property the file exists for. Update it, or find out why its content does
  not match anymore.
- **The runtimes of a codeunit are stated by its project-files** (RuntimeIdentifiers), and the restore resolves the
  dependencies of exactly those. Changing that declaration therefore changes the lock-file as well and needs the same
  update; a build which finds a project whose runtimes the lock-file does not know reports NU1004.
- **The line-endings of the file follow the repository.** A restore on windows writes it with CRLF while the build
  normalizes it, so the first diff after a manual restore can look like the whole file changed. `git diff
  --ignore-cr-at-eol` shows what actually differs.

## Security-check of a linux-server

`sclinuxserversecuritycheck` checks a linux-server for signs of a compromise or of suspicious activities, for example backdoor-accounts, processes which run from temporary folders or which disguise themselves as kernel-threads, reverse-shells, crypto-miners, persistence in cron, systemd and shell-startup-files, unexpected setuid-files, modified package-files and rootkit-indicators.
It only reads the system and changes nothing (except the optional output-file).
It must be executed as root, because most of the checked information is only readable for root.

```cmd
sclinuxserversecuritycheck
sclinuxserversecuritycheck -o /var/log/securitycheck.log
```

Every finding is printed to stdout as one line, for example `[High] [ProcessesRunningFromTemporaryFolders] Process runs from a temporary folder: ...`.
With `-o` the findings are additionally appended (with timestamp) to the given file.

Exit-codes:

| Exit-code | Meaning                                                                                  |
| --------- | ---------------------------------------------------------------------------------------- |
| 0         | No high-finding.                                                                         |
| 1 - 254   | Amount of high-findings (capped at 254, because exit-codes on linux are limited to 255). |
| 255       | An error occurred in the check itself (the findings of the other checks are printed).    |

A finding is a hint which has to be assessed by a human: also a legitimate configuration can cause a finding (for example a monitoring-container which mounts the root-folder of the host).

To add a check, derive a class from `SecurityCheckBase` (in `LinuxServerSecurityCheck/Checks`), implement `run` using only the read-only methods of `SystemAccessBase` and add an instance to `LinuxServerSecurityChecker.get_default_checks`.
