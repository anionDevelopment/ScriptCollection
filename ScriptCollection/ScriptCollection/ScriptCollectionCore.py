from datetime import timedelta, datetime
from functools import cmp_to_key
import ast
import json
import binascii
import filecmp
import hashlib
import multiprocessing
import time
from io import BytesIO
import itertools
import copy
import zipfile
import math
import base64
import os
from html.parser import HTMLParser
from queue import Queue
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET
from pathlib import Path
from subprocess import Popen
import re
import shutil
import socket
from typing import IO
import fnmatch
import uuid
import io
import requests
import ntplib
import yaml
import qrcode
import pycdlib
import send2trash
from pypdf import PdfReader, PdfWriter
from PIL import Image
from packaging.version import Version
from .CSVFormatter import CSVFormatter
from .GeneralUtilities import GeneralUtilities,Platform
from .ProgramRunnerBase import ProgramRunnerBase
from .ProgramRunnerPopen import ProgramRunnerPopen
from .SCLog import SCLog, LogLevel
from .XliffHelper import XliffHelper
from .TranslationPlaceholders import TranslationPlaceholders
from .XliffPlaceholders import XliffPlaceholders
from .Markdown.MarkdownFormatter import MarkdownFormatter

version = "5.1.16"
__version__ = version

class VSCodeWorkspaceShellTask:
    label:str = None
    description:str = None  #nullable
    work_dir:str = None  #nullable
    command:str = None
    aliases:list[str] = None
    allow_custom_arguments:bool = None

    def __init__(self,label:str,description:str,work_dir:str,command:str,aliases:list[str],allow_custom_arguments:bool):
        GeneralUtilities.assert_not_null(label,"label")
        self.label=label
        self.description=description
        self.work_dir=work_dir
        GeneralUtilities.assert_not_null(command,"command")
        self.command=command
        GeneralUtilities.assert_not_null(aliases,"aliases")
        self.aliases=aliases
        GeneralUtilities.assert_not_null(allow_custom_arguments,"allow_custom_arguments")
        self.allow_custom_arguments=allow_custom_arguments


    def serialize_for_vscode(self)->str:
        aliases=",".join([f"\"{GeneralUtilities.escape_json_string_value(alias)}\"" for alias in self.aliases])

        cwd:str=None
        if self.work_dir is None:
            cwd=GeneralUtilities.empty_string
        else:
            cwd=f"\"cwd\": \"{GeneralUtilities.escape_json_string_value(self.work_dir)}\""

        desc:str=None
        if self.description is None:
            desc=GeneralUtilities.empty_string
        else:
            desc=f"\"description\": \"{GeneralUtilities.escape_json_string_value(self.description)}\","

        result=f"""        {{
                "label": "{GeneralUtilities.escape_json_string_value(self.label)}",
                "command": "{GeneralUtilities.escape_json_string_value(self.command)}",
                "type": "shell",
                "options": {{
                    {cwd}
                }},
                "aliases": [
                    {aliases}
                ],
                {desc}
                "allowcustomarguments": {str(self.allow_custom_arguments).lower()}
            }}"""
        return result

class VSCodeWorkspaceMariaDBConnection:
    name:str = None
    previewLimit:int=50
    server:str = None
    port:int = None
    database:str = None
    username:str = None
    password:str = None
    
    def __init__(self,name:str,server,port,database,username,password):
        GeneralUtilities.assert_not_null(name,"name")
        self.name=name
        GeneralUtilities.assert_not_null(server,"server")
        self.server=server
        GeneralUtilities.assert_not_null(port,"port")
        self.port=port
        GeneralUtilities.assert_not_null(database,"database")
        self.database=database
        GeneralUtilities.assert_not_null(username,"username")
        self.username=username
        GeneralUtilities.assert_not_null(password,"password")
        self.password=password

    def serialize_for_vscode(self)->str:
        result=f"""        {{
                        "name": "{GeneralUtilities.escape_json_string_value(self.name)}",
                        "mysqlOptions": {{
                            "authProtocol": "default",
                            "enableSsl": "Disabled"
                        }},
                        "previewLimit": {self.previewLimit},
                        "server": "{GeneralUtilities.escape_json_string_value(self.server)}",
                        "port": {self.port},
                        "driver": "MySQL",
                        "database": "{GeneralUtilities.escape_json_string_value(self.database)}",
                        "username": "{GeneralUtilities.escape_json_string_value(self.username)}",
                        "password": "{GeneralUtilities.escape_json_string_value(self.password)}"
                    }}
"""
        return result


class VSCodeWorkspaceMongoDBConnection:
    name:str = None
    connection_string:str = None

    def __init__(self,name:str,connection_string:str):
        GeneralUtilities.assert_not_null(name,"name")
        self.name=name
        GeneralUtilities.assert_not_null(connection_string,"connection_string")
        self.connection_string=connection_string

    def serialize_for_vscode(self)->str:
        result=f"""                    {{
                        "name": "{GeneralUtilities.escape_json_string_value(self.name)}",
                        "connectionString": "{GeneralUtilities.escape_json_string_value(self.connection_string)}"
                    }}
"""
        return result
    
class ProjectServerIssueSummary:
    number:int = None
    title:str = None
    state:str = None  # "open" or "closed"
    tags:list[str] = None  # the labels of the issue

    def __init__(self,number:int,title:str,state:str,tags:list[str]):
        self.number=number
        self.title=title
        self.state=state
        self.tags=tags


class ProjectServerIssueComment:
    author:str = None  #nullable
    body:str = None
    created_at:str = None  #nullable

    def __init__(self,author:str,body:str,created_at:str):
        self.author=author
        self.body=body
        self.created_at=created_at


class ProjectServerIssue:
    summary:ProjectServerIssueSummary = None
    description:str = None  #nullable (the body of the issue)
    comments:list[ProjectServerIssueComment] = None

    def __init__(self,summary:ProjectServerIssueSummary,description:str,comments:list[ProjectServerIssueComment]):
        self.summary=summary
        self.description=description
        self.comments=comments

class TranslationState:
    Initial:int = 0
    Translated:int = 1
    Reviewed:int = 2
    Final:int = 3

class ScriptCollectionCore:

    # The purpose of this property is to use it when testing your code which uses scriptcollection for external program-calls.
    # Do not change this value for productive environments.
    mock_program_calls: bool = False#TODO remove this variable. When someone wants to mock program-calls then the ProgramRunnerMock can be used instead
    # The purpose of this property is to use it when testing your code which uses scriptcollection for external program-calls.
    execute_program_really_if_no_mock_call_is_defined: bool = False
    __mocked_program_calls: list = None
    program_runner: ProgramRunnerBase = None
    call_program_runner_directly: bool = None
    log: SCLog = None
    # Magic string which can be used inside the arguments of run_command_in_folder. Every occurrence of it will be replaced by the (resolved) actual_folder.
    run_command_in_folder_actual_folder_placeholder: str = "{actual_folder}"
    # Minimal SCBuilder-version which is required by the build-pipeline and by the build of codeunits.
    minimal_required_scbuilder_version: Version = Version("1.2.21")
    # The bytes with which a file starts when it was written with a utf8-byte-order-mark. See normalize_invisible_characters.
    __utf8_byte_order_mark: bytes = b"\xef\xbb\xbf"
    # Base-url of the GitHub-REST-API. This is an internal constant on purpose and deliberately not exposed as a parameter of the GitHub-functions.
    __github_api_base_url: str = "https://api.github.com"

    # The maximal amount of seconds the reader-threads get to transfer the remaining pipe-content into their queue after
    # the process itself terminated. This is only relevant if a grandchild-process inherited the pipes and keeps them
    # open, because in that case the reader-threads never reach the end of their pipe. See __read_popen_pipes.
    __pipe_drain_grace_period_in_seconds: float = 10

    # Whether the login to the registries which are defined for this machine was already done. See login_to_defined_docker_registries.
    __already_logged_in_to_defined_docker_registries: bool = None

    # Kinds which are allowed in the environment-variables-configuration-file (see get_environment_variables_configuration_file).
    __allowed_environment_variable_kinds: list[str] = ["literal", "hostenvvariable", "file"]

    # Indicators which occur in the error-message of a failed program-call when the call failed because an operation ran into a timeout. See __error_is_timeout_error.
    __timeout_error_indicators: list[str] = ["timeout", "timed out", "context deadline exceeded"]

    def __init__(self):
        self.program_runner = ProgramRunnerPopen()
        self.call_program_runner_directly = None
        self.__mocked_program_calls = list[ScriptCollectionCore.__MockProgramCall]()
        self.log = SCLog(None, LogLevel.Warning, False)
        self.__already_logged_in_to_defined_docker_registries = False

    @staticmethod
    @GeneralUtilities.check_arguments
    def get_scriptcollection_version() -> str:
        return __version__

    @GeneralUtilities.check_arguments
    def get_scriptcollection_configuration_folder(self)->str:
        return GeneralUtilities.get_scriptcollection_configuration_folder()

    def get_global_cache_folder(self)->str:
        result = os.path.join(GeneralUtilities.get_scriptcollection_configuration_folder(), "GlobalCache")
        result=GeneralUtilities.normalize_path(result)
        GeneralUtilities.ensure_directory_exists(result)
        return result

    @GeneralUtilities.check_arguments
    def get_tfcps_configuration_folder_in_container(self)->str:
        """Returns the folder inside a build-container to which the host mounts the 'TFCPS'-folder of its configuration-folder (see
        TFCPS_CodeUnit_BuildCodeUnits.__run_scriptcollection_executable_in_container). It is an own path (and not the
        configuration-folder of the container-user) because the home-folder inside the container depends on the user the
        image runs as, while this path is defined by the mount and is therefore identical for both sides.
        The whole folder (and not only EnvironmentVariables.csv in it) is the unit which is mounted, because a value of that file can
        point to a secret-file next to it ('file'-kind with a relative path, which is the recommended form): without the surrounding
        folder such a value could not be resolved inside the container."""
        return "/Workspace/ScriptCollectionConfiguration/TFCPS"

    @GeneralUtilities.check_arguments
    def get_environment_variables_file_in_container(self)->str:
        """Returns the environment-variables-configuration-file inside the folder the host mounts into a build-container
        (see get_tfcps_configuration_folder_in_container)."""
        return os.path.join(self.get_tfcps_configuration_folder_in_container(),"EnvironmentVariables.csv")

    @GeneralUtilities.check_arguments
    def get_tfcps_configuration_folder(self)->str:
        """Returns the 'TFCPS'-folder of the configuration-folder of the current user. It contains the environment-variables-configuration-file
        and the secret-files and custom scripts which belong to it. This is the folder of the machine on which a command was started, so it
        is also the folder which is mounted into a build-container (see get_tfcps_configuration_folder_in_container)."""
        return os.path.join(self.get_scriptcollection_configuration_folder(),"TFCPS")

    @GeneralUtilities.check_arguments
    def get_environment_variables_configuration_file(self)->str:
        """Returns the environment-variables-configuration-file in the configuration-folder of the current user. This is the file of the
        machine on which a command was started, so it is also the file which is mounted into a build-container (in contrast to
        get_global_environment_variables_configuration_file, which inside a container resolves to that mount instead). The file defines
        where the values of the required environment-variables of a product (see TFCPS_Tools_General.get_required_environment_variables)
        and of the OCI-registry-credentials (see get_docker_registry_credentials_from_environment_variables) come from."""
        return os.path.join(self.get_tfcps_configuration_folder(),"EnvironmentVariables.csv")

    def __get_global_environment_variables_configuration_file(self)->str:
        """Returns the machine-wide environment-variables-configuration-file. The file which the host mounted into a build-container has
        precedence over the file in the configuration-folder of the current user: in a container that configuration-folder belongs to the
        container-user and therefore never contains the configuration of the machine on which the build was started."""
        mounted_file=self.get_environment_variables_file_in_container()
        if os.path.isfile(mounted_file):
            return mounted_file
        return self.get_environment_variables_configuration_file()

    def __read_environment_variables_configuration_file(self,configuration_file:str)->dict[str,tuple[str,str]]:
        """Reads the environment-variables-configuration-file (columns 'EnvVariableName;Kind;Value') and returns a mapping of the name of
        the variable to its kind and its value. The file is optional: if it does not exist, nothing is defined by it and all values have
        to come from the environment."""
        result: dict[str, tuple[str, str]] = {}
        if not os.path.isfile(configuration_file):
            return result
        for entry in GeneralUtilities.read_csv_file(configuration_file, True):
            GeneralUtilities.assert_condition(2 < len(entry), f"Invalid line in '{configuration_file}': every line must have the 3 columns 'EnvVariableName;Kind;Value' but '{';'.join(entry)}' has {len(entry)}.")
            #the value itself may contain the separator-character (for example in a literal value), so everything behind the second column belongs to the value.
            result[entry[0]] = (entry[1], ";".join(entry[2:]))
        return result

    def __resolve_environment_variable_value(self,env_variable_name:str,entry:tuple[str,str],configuration_file:str)->str:
        """Resolves the value of an entry of the environment-variables-configuration-file. 'Kind' is one of 'literal' (the value is used
        as-is), 'hostenvvariable' (the value is the name of an environment-variable which must be set on the current system) or 'file'
        (the value is a path - '~' is expanded, a relative path is resolved against the configuration-folder - to a text-file whose
        content, without surrounding whitespace, is used). A relative path is the recommended form for a secret-file, because it also
        resolves correctly when the configuration-folder is mounted into a build-container."""
        kind, value = entry
        GeneralUtilities.assert_condition(kind in ScriptCollectionCore.__allowed_environment_variable_kinds, f"Unknown kind '{kind}' for environment-variable '{env_variable_name}' defined in '{configuration_file}'. Allowed values are: {', '.join(ScriptCollectionCore.__allowed_environment_variable_kinds)}.")
        if kind == "literal":
            return value
        if kind == "hostenvvariable":
            resolved_value = os.environ.get(value)
            GeneralUtilities.assert_condition(resolved_value is not None, f"The environment-variable '{env_variable_name}' defined in '{configuration_file}' is supposed to be taken from the environment-variable '{value}', but that environment-variable is not set.")
            return resolved_value
        value_file = GeneralUtilities.resolve_relative_path(os.path.expanduser(value), os.path.dirname(configuration_file))
        GeneralUtilities.assert_file_exists(value_file, f"The environment-variable '{env_variable_name}' defined in '{configuration_file}' is supposed to be taken from the file '{value_file}', but that file does not exist.")
        return GeneralUtilities.read_text_from_file(value_file).strip()

    @GeneralUtilities.check_arguments
    def resolve_environment_variables(self,environment_variable_names:list[str],required_by:str)->dict[str,str]:
        """Resolves the value of every given environment-variable. A value comes from one of two sources:
        - the machine-wide environment-variables-configuration-file (see get_environment_variables_configuration_file /
          get_environment_variables_file_in_container), if the variable is defined there.
        - the environment of the current process otherwise. This is how a build-pipeline provides a value from its own secret-store.
        The configuration-file has precedence, so a resolved value does not depend on what happens to be set in the environment of the
        caller. That precedence only applies as long as the source which the file names is actually available here: a 'file'-entry which
        points outside the configuration-folder (a secret-file of the host) and a 'hostenvvariable'-entry both name something which exists
        on the machine the command was started on but not inside a build-container, which only gets the configuration-file itself. In that
        case the value is taken from the environment instead, because that is where the host put the value it resolved before it started
        the container (see TFCPS_CodeUnit_BuildCodeUnits.__run_scriptcollection_executable_in_container, which forwards every required
        variable by name). Without that fallback, making the configuration-file visible inside a container would break exactly those
        entries which only the host can resolve.
        If a value can not be determined in either way the resolution fails with a message which names both possibilities.
        This function centralizes the resolution so every caller (the required environment-variables of a product as well as the
        OCI-registry-credentials, see get_docker_registry_credentials_from_environment_variables) obtains identical values instead of
        re-implementing the resolution-logic. 'required_by' names the thing which needs the values and is used in the error-message when a
        value can not be determined."""
        result: dict[str, str] = {}
        configuration_file: str = self.__get_global_environment_variables_configuration_file()
        entries: dict[str, tuple[str, str]] = self.__read_environment_variables_configuration_file(configuration_file)
        for environment_variable_name in environment_variable_names:
            value_from_environment: str = os.environ.get(environment_variable_name)
            if environment_variable_name in entries:
                try:
                    result[environment_variable_name] = self.__resolve_environment_variable_value(environment_variable_name, entries[environment_variable_name], configuration_file)
                    continue
                except Exception as exception:
                    GeneralUtilities.assert_condition(GeneralUtilities.string_has_content(value_from_environment), f"The value of the environment-variable '{environment_variable_name}' which is required by {required_by} can not be determined: '{configuration_file}' defines where it comes from, but that source is not available here ({GeneralUtilities.exception_to_str(exception)}), and the variable is not set in the environment either.")
                    self.log.log(f"The value of the environment-variable '{environment_variable_name}' is taken from the environment because the source which '{configuration_file}' defines for it is not available here.", LogLevel.Debug)
                    result[environment_variable_name] = value_from_environment
            else:
                GeneralUtilities.assert_condition(GeneralUtilities.string_has_content(value_from_environment), f"The value of the environment-variable '{environment_variable_name}' which is required by {required_by} is unknown: it is not defined in '{configuration_file}' and it is not set in the environment. Add a line '{environment_variable_name};<kind>;<value>' to that file (allowed kinds are: {', '.join(ScriptCollectionCore.__allowed_environment_variable_kinds)}) or provide the value as an environment-variable, which is how a build-pipeline usually provides it.")
                result[environment_variable_name] = value_from_environment
        return result

    @GeneralUtilities.check_arguments
    def resolve_optional_environment_variables(self,environment_variable_names:list[str],required_by:str)->dict[str,str]:
        """Resolves the value of every given environment-variable which is defined, and omits the others: a variable is defined if the
        machine-wide environment-variables-configuration-file defines it or if it is set (with content) in the environment of the current
        process. This is for values which a feature uses only if they are given (for example the app-signing-key of an android-app, see
        TFCPS_AndroidBuildTools.get_productive_build_command_with_app_signing), so they are not declared as required environment-variables
        of a product (which would make every build of the product require them) but still come from the same sources.
        A defined variable is resolved exactly like by resolve_environment_variables, so it fails if the configuration-file defines it but
        its source is not available and the environment does not contain it either: the file states that the value exists, so it must not
        be omitted silently."""
        configuration_file: str = self.__get_global_environment_variables_configuration_file()
        entries: dict[str, tuple[str, str]] = self.__read_environment_variables_configuration_file(configuration_file)
        defined_environment_variable_names = [name for name in environment_variable_names if name in entries or GeneralUtilities.string_has_content(os.environ.get(name))]
        return self.resolve_environment_variables(defined_environment_variable_names, required_by)

    @GeneralUtilities.check_arguments
    def get_environment_variables_from_configuration_file(self,required_by:str)->dict[str,str]:
        """Resolves the value of every environment-variable which is defined in the machine-wide environment-variables-configuration-file
        (see get_environment_variables_configuration_file / get_environment_variables_file_in_container). The values are resolved by
        resolve_environment_variables, so they are identical to the ones a codeunit-build uses. If the file does not exist, nothing is
        defined by it and the result is empty.
        This is used to start a tool (for example the dotnet-cli) with the configured environment-variables when the caller does not know
        which of them the tool needs, so that the tool works independent of what is set in the shell it was started from.
        'required_by' names the thing which needs the values and is used in the error-message when a value can not be determined."""
        configuration_file: str = self.__get_global_environment_variables_configuration_file()
        environment_variable_names: list[str] = list(self.__read_environment_variables_configuration_file(configuration_file).keys())
        if len(environment_variable_names) == 0:
            return {}
        return self.resolve_environment_variables(environment_variable_names, required_by)

    @GeneralUtilities.check_arguments
    def resolve_environment_variable(self,environment_variable_name:str,required_by:str)->str:
        """Resolves the value of a single environment-variable, see resolve_environment_variables."""
        return self.resolve_environment_variables([environment_variable_name], required_by)[environment_variable_name]

    def __get_defined_oci_registry_names(self)->list[str]:
        """Returns the names of the OCI-registries for which an 'OCIRegistry_<name>_Address' is declared, either in the
        environment-variables-configuration-file or in the environment of the current process (which is how a build-pipeline typically
        provides it). '<name>' is chosen freely when the registry is declared; it only groups its Address/Username/Password together. Only
        the names are collected here (cheaply, without resolving any value), so that resolving them further down does not read a secret
        which is unrelated to an actually declared registry.
        The configuration-file is scanned before the environment and a name found in both is kept with the casing of the
        configuration-file: on Windows, os.environ normalizes a variable-name to uppercase as soon as it is set, so without this the same
        registry declared in both places would be treated as two different registries (its 'OCIRegistry_<name>_Username/_Password' would
        then be looked up with the mismatching, uppercased name and therefore be resolved from the environment instead of the file, which
        would silently contradict the configuration-file's precedence)."""
        address_variable_pattern = re.compile(r"^OCIRegistry_(.+)_Address$", re.IGNORECASE)
        names_by_lowercase_name: dict[str,str] = {}
        configuration_file = self.__get_global_environment_variables_configuration_file()
        if os.path.isfile(configuration_file):
            for entry in GeneralUtilities.read_csv_file(configuration_file, True):
                match = address_variable_pattern.match(entry[0])
                if match is not None:
                    names_by_lowercase_name.setdefault(match.group(1).lower(), match.group(1))
        for environment_variable_name in os.environ.keys():
            match = address_variable_pattern.match(environment_variable_name)
            if match is not None:
                names_by_lowercase_name.setdefault(match.group(1).lower(), match.group(1))
        return sorted(names_by_lowercase_name.values(), key=str.lower)

    def __load_credentials_if_required_and_available(self,registry_url:str,registry_username:str,registry_password:str)->tuple[str,str]:
        """Returns the credentials for the given registry: the ones which were passed by the caller, or - if the caller passed none - the
        ones which are declared for this registry on this machine (see get_docker_registry_credentials_from_environment_variables). The
        last matching entry is used, because the entries are ordered by increasing precedence."""
        if registry_url.startswith("https://"):
            registry_url=registry_url[len("https://"):]
        if registry_password is None:
            for registry,username,password in self.get_docker_registry_credentials_from_environment_variables():
                if registry_url==registry and (registry_username is None or username==registry_username):
                    registry_username=username
                    registry_password=password
        else:
            GeneralUtilities.assert_not_null(registry_username)
        return (registry_username,registry_password)

    @GeneralUtilities.check_arguments
    def get_docker_registry_credentials_from_environment_variables(self)->list[tuple[str,str,str]]:
        """Returns the credentials of every OCI-registry which is declared on this machine, as tuples of registry-address, username and
        password. A registry named '<name>' is declared by the three values 'OCIRegistry_<name>_Address',
        'OCIRegistry_<name>_Username' and 'OCIRegistry_<name>_Password'; '<name>' is chosen freely and only groups the three values
        together. Every value is resolved the same way as a required environment-variable of a product (see
        resolve_environment_variable): from the environment-variables-configuration-file if it is defined there, from the environment of
        the current process otherwise. This is the only place where OCI-registry-credentials are configured - there is deliberately no
        separate credentials-file, so that a build-pipeline which makes the configuration-folder available to the build (see
        BuildRunnerConfiguration.md) does not need a second, registry-specific mount.
        The names of the environment-variables are treated case-insensitively because they are not case-sensitive on all operating-systems.
        A registry-address may be declared with or without the scheme 'https://'; the scheme is removed because docker expects the address
        of a registry without it.
        A registry whose values can not be resolved in the current environment (for example because its password is declared as a
        'hostenvvariable' which is only set on the developer-machine, or because it is declared without credentials at all) is skipped
        with a warning instead of letting the whole build fail: the registries are machine-wide, so a declaration which is unusable here
        typically belongs to a different environment and must not break a build which does not even need that registry. The consequence of
        a skipped registry is the documented one - its images are taken from the fallback-registry - and the warning names the reason."""
        result: list[tuple[str,str,str]] = []
        for registry_name in self.__get_defined_oci_registry_names():
            required_by = f"the OCI-registry \"{registry_name}\""
            try:
                address: str = self.resolve_environment_variable(f"OCIRegistry_{registry_name}_Address", required_by).strip()
                if address.startswith("https://"):
                    address = address[len("https://"):]
                username: str = self.resolve_environment_variable(f"OCIRegistry_{registry_name}_Username", required_by)
                password: str = self.resolve_environment_variable(f"OCIRegistry_{registry_name}_Password", required_by)
            except Exception as exception:
                self.log.log(f"The OCI-registry \"{registry_name}\" is declared but can not be used in this environment, so its images will be taken from the fallback-registry. Reason: {GeneralUtilities.exception_to_str(exception)}", LogLevel.Warning)
                continue
            result.append((address, username, password))
        result.sort()#sorted so the order (and therefore the log-output) is deterministic
        return result

    def registry_contains_image(self,registry_url:str,image:str,registry_username:str,registry_password:str)->bool:
        """This function assumes that the registry is a custom deployed docker-registry (see https://hub.docker.com/_/registry )"""
        try:
            if "/" in image:
                image=image.rsplit("/", 1)[-1]
            registry_username,registry_password=self.__load_credentials_if_required_and_available(registry_url,registry_username,registry_password)
            catalog_url = f"{registry_url}/v2/_catalog"
            response = requests.get(catalog_url, auth=(registry_username, registry_password),timeout=20)
            response.raise_for_status() # check if statuscode = 200
            data = response.json()
            # expected: {"repositories": ["nginx", "myapp"]}
            images = data.get("repositories", [])
            if not (image in images):
                return False
        
            if len(self.__get_tags_of_image_from_registry(registry_url,image,registry_username,registry_password))<1:
                return False
            
            return True
        except Exception:
            return False
    
    def docker_platform_to_slug(self,platform_value: Platform) -> str:
        if platform_value == Platform.Linux_AMD64:
            return "linux-amd64"
        elif platform_value == Platform.Linux_ARM64:
            return "linux-arm64"
        raise ValueError(f"Unsupported platform: {platform_value}")

    @GeneralUtilities.check_arguments
    def add_image_to_custom_docker_image_registry(
        self,
        remote_hub: str,
        imagename_on_remote_hub: str,
        own_registry_address: str,
        imagename_on_own_registry: str,
        tag: str,
        registry_username: str,
        registry_password: str,
        platforms: list[str],
    ) -> None:
        """Copies the image with the given tag from the remote hub into the own registry.
        platforms (for example ["linux/amd64", "linux/arm64"]) restricts the platforms of the image in the own registry; platforms which the
        source-image does not provide are ignored, but at least one of them must be provided. If platforms is None then all platforms are copied.
        If the tag already exists in the own registry then it is replaced."""
        registry_username, registry_password = self.__load_credentials_if_required_and_available(remote_hub, registry_username, registry_password)
        source_address = f"{remote_hub}/{imagename_on_remote_hub}:{tag}"
        target_address = f"{own_registry_address}/{imagename_on_own_registry}:{tag}"
        arguments = ["buildx", "imagetools", "create", "--tag", target_address]
        if platforms is not None:
            GeneralUtilities.assert_condition(0 < len(platforms), f"Empty platform-list given for image {source_address}.")
            for platform in platforms:
                arguments.extend(["--platform", platform])
        arguments.append(source_address)
        self.run_program_argsasarray("docker", arguments, print_errors_as_information=True)#this does pull and push for each platform. docker writes the progress-output of the pull to std-err, so it must not be treated as error.


    def get_tags_of_images_from_registry(self,registry_base_url:str,image:str,registry_username:str,registry_password:str)->list[str]:
        """registry_base_url must be in the format 'https://myregistry.example.com'
        This function assumes that the registry is a custom deployed docker-registry (see https://hub.docker.com/_/registry )"""
        registry_username,registry_password=self.__load_credentials_if_required_and_available(registry_base_url,registry_username,registry_password)
        if "/" in image:
            image=image.rsplit("/", 1)[-1]
        if not self.registry_contains_image(registry_base_url,image,registry_username,registry_password):
            return []
        return self.__get_tags_of_image_from_registry(registry_base_url,image,registry_username,registry_password)

    def __get_tags_of_image_from_registry(self,registry_base_url:str,image:str,registry_username:str,registry_password:str)->list[str]:
        tags_url = f"{registry_base_url}/v2/{image}/tags/list"
        response = requests.get(tags_url, auth=(registry_username, registry_password),timeout=20)
        response.raise_for_status() # check if statuscode = 200
        data=response.json()
        # expected: {"name":"myapp","tags":["1.2.22","1.2.21","1.2.20"]}
        tags = data.get("tags", [])
        return tags
    
    def registry_contains_image_with_tag(self,registry_url:str,image:str,tag:str,registry_username:str,registry_password:str)->bool:
        """This function assumes that the registry is a custom deployed docker-registry (see https://hub.docker.com/_/registry )"""
        registry_username,registry_password=self.__load_credentials_if_required_and_available(registry_url,registry_username,registry_password)
        if "/" in image:
            image=image.rsplit("/", 1)[-1]
        tags=self.get_tags_of_images_from_registry(registry_url,image,registry_username,registry_password)
        if tags is None:
            return False
        else:
            result = tag in tags 
            return result
    
    @staticmethod
    @GeneralUtilities.check_arguments
    def __error_is_timeout_error(exception: Exception) -> bool:
        """Returns True if and only if the message of the given exception indicates that the failed operation ran into a timeout."""
        message = str(exception).lower()
        return any(indicator in message for indicator in ScriptCollectionCore.__timeout_error_indicators)

    @GeneralUtilities.check_arguments
    def __run_openssl(self, arguments: list[str], folder: str) -> None:
        # Passwords are passed to openssl as "pass:<password>", so they are masked for the log and for the message of an exception.
        arguments_for_log = ["pass:***" if argument.startswith("pass:") else argument for argument in arguments]
        self.run_program_argsasarray("openssl", arguments, folder, arguments_for_log=arguments_for_log)

    @GeneralUtilities.check_arguments
    def docker_login(self, registry: str, username: str, password: str) -> None:
        """Logs in to the given docker-registry.
        The password is passed via the standard-input ("--password-stdin") so that it is not visible in the argument-list of the process."""
        self.run_program_argsasarray("docker", ["login", registry, "--username", username, "--password-stdin"], print_live_output=self.log.loglevel == LogLevel.Debug, stdin_input=password)

    @GeneralUtilities.check_arguments
    def docker_login_with_retry(self, registry: str, username: str, password: str, amount_of_attempts: int = 5) -> None:
        """Does the same as docker_login but retries the login if it failed due to a timeout.
        A timeout (for example a tls-handshake-timeout, whose duration is hardcoded in the docker-daemon and therefore not configurable) occurs
        sporadically when the registry or the connection to it is temporarily slow, so in this case a further attempt can succeed. Errors with a
        permanent cause like wrong credentials would fail again in every further attempt, so only timeout-errors are retried."""
        GeneralUtilities.retry_action_if(lambda: self.docker_login(registry, username, password), ScriptCollectionCore.__error_is_timeout_error, amount_of_attempts)

    def login_to_defined_docker_registries(self)->None:
        """Logs in to every registry for which credentials are available on this machine (see get_docker_registry_credentials_from_environment_variables).
        The login is only executed once per instance: the credentials do not change while a process runs, and the login has to be
        ensured by everything which accesses a registry, so without this the same logins would be executed over and over again."""
        if self.__already_logged_in_to_defined_docker_registries:
            return
        self.__already_logged_in_to_defined_docker_registries=True
        registries=self.get_docker_registry_credentials_from_environment_variables()
        if len(registries)==0:
            self.log.log("No docker registry credentials defined. Skipping docker login.",LogLevel.Debug)
        else:
            for registry,username,password in registries:
                self.docker_login_with_retry(registry,username,password)

    @staticmethod
    @GeneralUtilities.check_arguments
    def split_image_address_and_tag(image_with_tag: str) -> tuple[str, str]:
        """Splits an image-address which contains a tag into the address and the tag.
        Example: "myregistry.example.com:5000/debian:12" is split into ("myregistry.example.com:5000/debian", "12").
        If the given address does not contain a tag then "latest" is returned as tag, which is the tag docker assumes in this case too."""
        last_colon_index = image_with_tag.rfind(":")
        last_slash_index = image_with_tag.rfind("/")
        if last_colon_index == -1 or last_colon_index < last_slash_index:
            # There is no tag at all. (A colon which occurs before the last slash belongs to the port of the registry-address and is not a tag-separator.)
            return (image_with_tag, "latest")
        return (image_with_tag[:last_colon_index], image_with_tag[last_colon_index+1:])

    @GeneralUtilities.check_arguments
    def local_docker_image_exists(self, image: str, tag: str) -> bool:
        """Returns True if and only if the image is already available with this tag in the local image-store of the docker-daemon."""
        program_result = self.run_program("docker", f"image inspect {image}:{tag}", throw_exception_if_exitcode_is_not_zero=False)
        return program_result[0] == 0

    @GeneralUtilities.check_arguments
    def image_is_available_in_registry(self, image: str, tag: str) -> bool:
        """Returns True if and only if the image is available with this tag in the registry it addresses, using the credentials the
        docker-client of the current process has (see login_to_defined_docker_registries).
        'image' must be the image-address without tag, for example "myregistry.example.com/debian".
        Only the manifest of the image is inspected, so the check costs one request to the registry and does not download the image.
        The possible reasons why an image is not available (the registry is not reachable, the image does not exist there, the
        credentials are missing or do not permit the access) are not distinguished: in all of these cases the image can not be pulled
        from this address, which is what the caller has to know."""
        program_result = self.run_program("docker", f"buildx imagetools inspect {image}:{tag}", throw_exception_if_exitcode_is_not_zero=False, print_errors_as_information=True, print_live_output=self.log.loglevel == LogLevel.Debug)
        return program_result[0] == 0

    @GeneralUtilities.check_arguments
    def docker_pull(self, image: str, tag: str, force: bool = False) -> None:
        """Ensures that the image is available with this tag in the local image-store of the docker-daemon.
        'image' must be the image-address without tag, for example "myregistry.example.com/debian".
        Commands like "docker run" or "docker compose up" download a missing image implicitly, but docker writes the
        progress-output of such a download to std-err, which would then be logged as error although nothing failed.
        Therefore the download is done explicitly by this function, which treats the output of the pull as information,
        so the surrounding commands can be executed with the usual error-handling.
        By default the image is only pulled if it is not already available locally with this tag. This is exactly the
        behavior of the implicit download (docker only downloads a missing image), so an unavailable registry does not
        break a process which can also be executed with the already available image.
        If 'force' is True then the image is pulled in any case, which is required to update a locally available image
        whose tag was moved in the registry (for example "latest") and which therefore lets the pull fail if the
        registry is not available."""
        image_with_tag = f"{image}:{tag}"
        if not force and self.local_docker_image_exists(image, tag):
            self.log.log(f"Image \"{image_with_tag}\" is already available locally and therefore does not have to be pulled.", LogLevel.Debug)
            return
        #the image can be located in a registry which is not publicly readable, so the login to the registries which are defined for this
        #machine is done before the pull. Without it the pull of such an image fails with "no basic auth credentials" respectively "401
        #Unauthorized", even though the credentials are configured.
        self.login_to_defined_docker_registries()
        self.log.log(f"Pull image \"{image_with_tag}\"...")
        self.run_program_with_retry("docker", f"pull {image_with_tag}", print_errors_as_information=True, print_live_output=self.log.loglevel == LogLevel.Debug)

    @GeneralUtilities.check_arguments
    def docker_compose_pull(self, folder: str, compose_arguments: str, ignore_pull_failures: bool) -> None:
        """Pulls the images which are used by a docker-compose-file explicitly, so that the commands which use them
        (for example "compose up") do not have to download them implicitly. See docker_pull for the reason.
        'compose_arguments' must contain all arguments which have to be passed before the "pull"-verb,
        for example "compose -f docker-compose.yml -p myproject --env-file Parameters.env".
        'ignore_pull_failures' must be True if the compose-file also contains images which are built locally
        (and therefore do not exist in a registry), because pulling such an image always fails.
        Only the images which are not already available locally are pulled ("--policy missing"). This is the
        same behavior as docker_pull has by default, so an image which is available locally but not (anymore)
        available in its registry does not break a process which can also be executed with the local image."""
        argument = f"{compose_arguments} pull --quiet --policy missing"
        if ignore_pull_failures:
            argument = argument+" --ignore-pull-failures"
        self.run_program_with_retry("docker", argument, folder, print_errors_as_information=True, print_live_output=self.log.loglevel == LogLevel.Debug)


    @GeneralUtilities.check_arguments
    def get_issues_of_github_repository(self, owner: str, repository: str, github_token: str = None) -> list[ProjectServerIssueSummary]:
        """Retrieves all issues (open and closed) of the given GitHub-repository and returns for each issue its number, title, state and tags.
        Use 'get_github_issue_details' to retrieve the full details (description, comments) of a specific issue.
        'github_token' is optional but recommended: without it only public repositories are accessible and a low unauthenticated rate-limit applies.
        This function only returns the retrieved data; it does not modify anything."""
        headers = self.__get_github_api_headers(github_token)
        result: list[ProjectServerIssueSummary] = []
        issues_url = f"{self.__github_api_base_url}/repos/{owner}/{repository}/issues"
        # 'state=all' returns open and closed issues. GitHub returns pull-requests on this endpoint too; they are filtered out below.
        raw_issues = self.__get_all_github_pages(issues_url, {"state": "all", "per_page": "100"}, headers)
        for raw_issue in raw_issues:
            if "pull_request" in raw_issue:  # this entry is a pull-request, not an issue
                continue
            tags = [label["name"] for label in raw_issue.get("labels", [])]
            result.append(ProjectServerIssueSummary(raw_issue["number"], raw_issue["title"], raw_issue["state"], tags))
        return result

    @GeneralUtilities.check_arguments
    def get_github_issue_details(self, owner: str, repository: str, issue_number: int, github_token: str = None) -> ProjectServerIssue:
        """Retrieves the full details of a single issue of the given GitHub-repository:
        title, description (body), comments, state ('open' or 'closed') and tags (labels).
        'github_token' is optional but recommended: without it only public repositories are accessible and a low unauthenticated rate-limit applies.
        This function only returns the retrieved data; it does not modify anything."""
        headers = self.__get_github_api_headers(github_token)
        issue_url = f"{self.__github_api_base_url}/repos/{owner}/{repository}/issues/{issue_number}"
        response = requests.get(issue_url, headers=headers, timeout=30)
        response.raise_for_status()  # check if statuscode = 200
        raw_issue = response.json()
        tags = [label["name"] for label in raw_issue.get("labels", [])]
        summary = ProjectServerIssueSummary(raw_issue["number"], raw_issue["title"], raw_issue["state"], tags)
        comments: list[ProjectServerIssueComment] = []
        if raw_issue.get("comments", 0) > 0:
            raw_comments = self.__get_all_github_pages(raw_issue["comments_url"], {"per_page": "100"}, headers)
            for raw_comment in raw_comments:
                author = raw_comment["user"]["login"] if raw_comment.get("user") is not None else None
                comments.append(ProjectServerIssueComment(author, raw_comment.get("body"), raw_comment.get("created_at")))
        return ProjectServerIssue(summary, raw_issue.get("body"), comments)

    @GeneralUtilities.check_arguments
    def __get_github_api_headers(self, github_token: str) -> dict:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if GeneralUtilities.string_has_content(github_token):
            headers["Authorization"] = f"Bearer {github_token}"
        return headers

    @GeneralUtilities.check_arguments
    def __get_all_github_pages(self, url: str, query_parameters: dict, headers: dict) -> list:
        """Requests all pages of a paginated GitHub-API-endpoint (following the 'Link'-header) and returns the concatenated result-items."""
        result: list = []
        next_url = url
        next_parameters = query_parameters
        while next_url is not None:
            response = requests.get(next_url, params=next_parameters, headers=headers, timeout=30)
            response.raise_for_status()  # check if statuscode = 200
            result.extend(response.json())
            # follow the pagination using the 'Link'-header ( https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api ).
            next_url = None
            next_parameters = None  # the 'next'-url from the Link-header already contains all required query-parameters
            link_header = response.headers.get("Link")
            if link_header is not None:
                for link in link_header.split(","):
                    parts = link.split(";")
                    if len(parts) >= 2 and 'rel="next"' in parts[1]:
                        next_url = parts[0].strip().lstrip("<").rstrip(">")
        return result

    @GeneralUtilities.check_arguments
    def python_file_has_errors(self, file: str, working_directory: str, treat_warnings_as_errors: bool = True, display_file: str = None) -> tuple[bool, list[str]]:
        errors = list()
        if display_file is None:
            display_file = file
        filename = os.path.relpath(file, working_directory)
        if treat_warnings_as_errors:
            errorsonly_argument = GeneralUtilities.empty_string
        else:
            errorsonly_argument = " --errors-only"
        (exit_code, stdout, stderr, _) = self.run_program("pylint", filename + errorsonly_argument, working_directory, throw_exception_if_exitcode_is_not_zero=False)
        if (exit_code != 0):
            errors.append(f"Linting-issues of {display_file}:")
            errors.append(f"Pylint-exitcode: {exit_code}")
            for line in GeneralUtilities.string_to_lines(stdout): 
                errors.append(line)
            for line in GeneralUtilities.string_to_lines(stderr):
                errors.append(line)
            return (True, errors)

        return (False, errors)

    @GeneralUtilities.check_arguments
    def replace_version_in_dockerfile_file(self, dockerfile: str, new_version_value: str) -> None:
        GeneralUtilities.write_text_to_file(dockerfile, re.sub("ARG Version=\"\\d+\\.\\d+\\.\\d+\"", f"ARG Version=\"{new_version_value}\"", GeneralUtilities.read_text_from_file(dockerfile)))

    @GeneralUtilities.check_arguments
    def replace_version_in_python_file(self, file: str, new_version_value: str):
        GeneralUtilities.write_text_to_file(file, re.sub("version = \"\\d+\\.\\d+\\.\\d+\"", f"version = \"{new_version_value}\"", GeneralUtilities.read_text_from_file(file)))

    @GeneralUtilities.check_arguments
    def replace_version_in_ini_file(self, file: str, new_version_value: str):
        GeneralUtilities.write_text_to_file(file, re.sub("version = \\\"?\\d+\\.\\d+\\.\\d+\\\"?", f"version = \"{new_version_value}\"", GeneralUtilities.read_text_from_file(file)))

    @GeneralUtilities.check_arguments
    def replace_version_in_nuspec_file(self, nuspec_file: str, new_version: str) -> None:
        # TODO use XSLT instead
        versionregex = "\\d+\\.\\d+\\.\\d+"
        versiononlyregex = f"^{versionregex}$"
        pattern = re.compile(versiononlyregex)
        if pattern.match(new_version):
            #the tag can be prefixed (for example "<ns0:version>") because the nuspec-namespace can be declared with a prefix instead of being declared as default-namespace.
            version_tag_regex = f"(<(?:[\\w.-]+:)?version>){versionregex}(<\\/(?:[\\w.-]+:)?version>)"
            GeneralUtilities.write_text_to_file(nuspec_file, re.sub(version_tag_regex, lambda match: match.group(1)+new_version+match.group(2), GeneralUtilities.read_text_from_file(nuspec_file)))
        else:
            raise ValueError(f"Version '{new_version}' does not match version-regex '{versiononlyregex}'")

    @GeneralUtilities.check_arguments
    def replace_version_in_csproj_file(self, csproj_file: str, current_version: str):
        versionregex = "\\d+\\.\\d+\\.\\d+"
        versiononlyregex = f"^{versionregex}$"
        pattern = re.compile(versiononlyregex)
        if pattern.match(current_version):
            for tag in ["Version", "AssemblyVersion", "FileVersion"]:
                GeneralUtilities.write_text_to_file(csproj_file, re.sub(f"<{tag}>{versionregex}(.\\d+)?<\\/{tag}>", f"<{tag}>{current_version}</{tag}>", GeneralUtilities.read_text_from_file(csproj_file)))
        else:
            raise ValueError(f"Version '{current_version}' does not match version-regex '{versiononlyregex}'")

    @GeneralUtilities.check_arguments
    def push_nuget_build_artifact(self, nupkg_file: str, registry_address: str, api_key: str = None):
        # dotnet reads the NuGet-configuration of the working-directory and of all of its parent-folders. The build-artifact usually lies
        # inside a repository, and a NuGet.config of that repository which contains "<clear />" would hide the package-sources which are
        # registered in the user-level-configuration, so that a source given by its name would be reported as invalid. Therefore the push is
        # done from the temp-folder, where only the user-level- and the machine-wide-configuration apply.
        absolute_nupkg_file = os.path.abspath(nupkg_file)
        arguments = ["nuget", "push", absolute_nupkg_file, "--force-english-output", "--source", registry_address]
        arguments_for_log = list(arguments)
        if api_key is not None:
            arguments = arguments + ["--api-key", api_key]
            arguments_for_log = arguments_for_log + ["--api-key", "***"]
        self.run_program_argsasarray("dotnet", arguments, GeneralUtilities.get_temp_folder(), arguments_for_log=arguments_for_log)

    @GeneralUtilities.check_arguments
    def dotnet_build(self, folder: str, projectname: str, configuration: str):
        self.run_program("dotnet", f"clean -c {configuration}", folder)
        self.run_program("dotnet", f"build {projectname}/{projectname}.csproj -c {configuration}", folder)

    @GeneralUtilities.check_arguments
    def find_file_by_extension(self, folder: str, extension_without_dot: str):
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        result = [file for file in self.list_content(folder, True, False, False) if file.endswith(f".{extension_without_dot}")]
        result_length = len(result)
        if result_length == 0:
            raise FileNotFoundError(f"No file available in folder '{folder}' with extension '{extension_without_dot}'.")
        if result_length == 1:
            return result[0]
        else:
            raise ValueError(f"Multiple values available in folder '{folder}' with extension '{extension_without_dot}'.")

    @GeneralUtilities.check_arguments
    def find_last_file_by_extension(self, folder: str, extension_without_dot: str) -> str:
        files: list[str] = GeneralUtilities.get_direct_files_of_folder(folder)
        possible_results: list[str] = []
        for file in files:
            if file.endswith(f".{extension_without_dot}"):
                possible_results.append(file)
        result_length = len(possible_results)
        if result_length == 0:
            raise FileNotFoundError(f"No file available in folder '{folder}' with extension '{extension_without_dot}'.")
        else:
            return possible_results[-1]

    @GeneralUtilities.check_arguments
    def commit_is_signed_by_key(self, repository_folder: str, revision_identifier: str, key: str) -> bool:
        self.is_git_or_bare_git_repository(repository_folder)
        result = self.run_program("git", f"verify-commit {revision_identifier}", repository_folder, throw_exception_if_exitcode_is_not_zero=False)
        if (result[0] != 0):
            return False
        # "git verify-commit" writes the output of gpg to stderr.
        gpg_output_lines = result[2].splitlines()
        if (not GeneralUtilities.contains_line(gpg_output_lines, f"gpg\\:\\ using\\ [A-Za-z0-9]+\\ key\\ [A-Za-z0-9]+{re.escape(key)}")):
            # TODO check whether this works on machines where gpg is installed in another language than english
            return False
        if (not GeneralUtilities.contains_line(gpg_output_lines, "gpg\\:\\ Good\\ signature\\ from")):
            # TODO check whether this works on machines where gpg is installed in another language than english
            return False
        return True

    @GeneralUtilities.check_arguments
    def get_parent_commit_ids_of_commit(self, repository_folder: str, commit_id: str) -> str:
        self.is_git_or_bare_git_repository(repository_folder)
        return self.run_program_argsasarray("git", ["log", "--pretty=%P", "-n", "1", commit_id], repository_folder, throw_exception_if_exitcode_is_not_zero=True)[1].replace("\r", GeneralUtilities.empty_string).replace("\n", GeneralUtilities.empty_string).split(" ")


    @GeneralUtilities.check_arguments
    def get_commit_ids_between_dates(self, repository_folder: str, since: datetime, until: datetime, ignore_commits_which_are_not_in_history_of_head: bool = True) -> None:
        self.is_git_or_bare_git_repository(repository_folder)
        since_as_string = self.__datetime_to_string_for_git(since)
        until_as_string = self.__datetime_to_string_for_git(until)
        result = filter(lambda line: not GeneralUtilities.string_is_none_or_whitespace(line), self.run_program_argsasarray("git", ["log", f"--since={since_as_string}", f"--until={until_as_string}", "--pretty=format:%H", "--no-patch"], repository_folder, throw_exception_if_exitcode_is_not_zero=True)[1].replace("\r", GeneralUtilities.empty_string).split("\n"))
        if ignore_commits_which_are_not_in_history_of_head:
            result = [commit_id for commit_id in result if self.git_commit_is_ancestor(repository_folder, commit_id)]
        return result

    @GeneralUtilities.check_arguments
    def __datetime_to_string_for_git(self, datetime_object: datetime) -> str:
        return datetime_object.strftime('%Y-%m-%d %H:%M:%S')

    @GeneralUtilities.check_arguments
    def git_commit_is_ancestor(self, repository_folder: str,  ancestor: str, descendant: str = "HEAD") -> bool:
        self.is_git_or_bare_git_repository(repository_folder)
        result = self.run_program_argsasarray("git", ["merge-base", "--is-ancestor", ancestor, descendant], repository_folder, throw_exception_if_exitcode_is_not_zero=False)
        exit_code = result[0]
        if exit_code == 0:
            return True
        elif exit_code == 1:
            return False
        else:
            raise ValueError(f'Can not calculate if {ancestor} is an ancestor of {descendant} in repository {repository_folder}. Output of "{repository_folder}> git merge-base --is-ancestor {ancestor} {descendant}": Exitcode: {exit_code}; StdOut: {result[1]}; StdErr: {result[2]}.')

    @GeneralUtilities.check_arguments
    def __git_changes_helper(self, repository_folder: str, arguments_as_array: list[str]) -> bool:
        self.assert_is_git_repository(repository_folder)
        lines = GeneralUtilities.string_to_lines(self.run_program_argsasarray("git", arguments_as_array, repository_folder, throw_exception_if_exitcode_is_not_zero=True)[1], False)
        for line in lines:
            if GeneralUtilities.string_has_content(line):
                return True
        return False

    @GeneralUtilities.check_arguments
    def git_repository_has_new_untracked_files(self, repository_folder: str):
        self.assert_is_git_repository(repository_folder)
        return self.__git_changes_helper(repository_folder, ["ls-files", "--exclude-standard", "--others"])

    @GeneralUtilities.check_arguments
    def git_repository_has_unstaged_changes_of_tracked_files(self, repository_folder: str):
        self.assert_is_git_repository(repository_folder)
        return self.__git_changes_helper(repository_folder, ["--no-pager", "diff"])

    @GeneralUtilities.check_arguments
    def git_repository_has_staged_changes(self, repository_folder: str):
        self.assert_is_git_repository(repository_folder)
        return self.__git_changes_helper(repository_folder, ["--no-pager", "diff", "--cached"])

    @GeneralUtilities.check_arguments
    def git_repository_has_uncommitted_changes(self, repository_folder: str) -> bool:
        self.assert_is_git_repository(repository_folder)
        if (self.git_repository_has_unstaged_changes(repository_folder)):
            return True
        if (self.git_repository_has_staged_changes(repository_folder)):
            return True
        return False

    @GeneralUtilities.check_arguments
    def git_repository_has_unstaged_changes(self, repository_folder: str) -> bool:
        self.assert_is_git_repository(repository_folder)
        if (self.git_repository_has_unstaged_changes_of_tracked_files(repository_folder)):
            return True
        if (self.git_repository_has_new_untracked_files(repository_folder)):
            return True
        return False

    @GeneralUtilities.check_arguments
    def git_get_commit_id(self, repository_folder: str, rev: str = "HEAD") -> str:
        self.is_git_or_bare_git_repository(repository_folder)
        # Append "^{commit}" so that annotated tags are dereferenced to the commit they point to instead of returning the SHA of the tag-object itself.
        result: tuple[int, str, str, int] = self.run_program_argsasarray("git", ["rev-parse", "--verify", f"{rev}^{{commit}}"], repository_folder, throw_exception_if_exitcode_is_not_zero=True)
        return result[1].replace('\n', '')

    @GeneralUtilities.check_arguments
    def git_get_commit_date(self, repository_folder: str, rev: str = "HEAD") -> datetime:
        self.is_git_or_bare_git_repository(repository_folder)
        result: tuple[int, str, str, int] = self.run_program_argsasarray("git", ["log","-1","--format=%ci", rev], repository_folder, throw_exception_if_exitcode_is_not_zero=True)
        date_as_string = result[1].replace('\n', '')
        result = datetime.strptime(date_as_string, '%Y-%m-%d %H:%M:%S %z')
        return result

    @GeneralUtilities.check_arguments
    def git_fetch_with_retry(self, folder: str, remotename: str = "--all", amount_of_attempts: int = 5) -> None:
        GeneralUtilities.retry_action(lambda: self.git_fetch(folder, remotename), amount_of_attempts)

    @GeneralUtilities.check_arguments
    def git_fetch(self, folder: str, remotename: str = "--all") -> None:
        self.assert_is_git_repository(folder)
        self.run_program_argsasarray("git", ["fetch", remotename, "--tags", "--prune"], folder, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_fetch_in_bare_repository(self, folder: str, remotename, localbranch: str, remotebranch: str) -> None:
        self.assert_is_git_repository(folder)
        self.run_program_argsasarray("git", ["fetch", remotename, f"{remotebranch}:{localbranch}"], folder, throw_exception_if_exitcode_is_not_zero=True)

    def branch_exists(self, folder: str, branchname: str) -> bool:
        self.assert_is_git_repository(folder)
        result = self.run_program_argsasarray("git", ["rev-parse", "--verify", branchname], folder, throw_exception_if_exitcode_is_not_zero=False)
        return result[0] == 0

    @GeneralUtilities.check_arguments
    def git_remove_branch(self, folder: str, branchname: str) -> None:
        self.assert_is_git_repository(folder)
        self.run_program("git", f"branch -D {branchname}", folder, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_remove_remote_branch(self, folder: str, remotename: str, branchname: str) -> None:
        self.assert_is_git_repository(folder)
        self.run_program_argsasarray("git", ["push", remotename, "--delete", branchname], folder, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_create_branch(self, folder: str, new_branch_name: str, base: str = "HEAD", checkout: bool = True) -> None:
        self.assert_is_git_repository(folder)
        if checkout:
            args = ["checkout", "-b", new_branch_name, base]
        else:
            args = ["branch", new_branch_name, base]
        self.run_program_argsasarray("git", args, folder, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_push_with_retry(self, folder: str, remotename: str, localbranchname: str, remotebranchname: str, forcepush: bool = False, pushalltags: bool = True, verbosity: LogLevel = LogLevel.Quiet, amount_of_attempts: int = 5) -> None:
        GeneralUtilities.retry_action(lambda: self.git_push(folder, remotename, localbranchname, remotebranchname, forcepush, pushalltags, verbosity), amount_of_attempts)

    @GeneralUtilities.check_arguments
    def git_branch_is_pushable(self, folder: str, remote: str, localbranchname: str, remotebranchname: str) -> bool:
        """Fetches remote and returns whether pushing localbranchname to remotebranchname would advance (fast-forward) the remote-branch.
        Returns True if the remote-branch does not exist yet or is strictly behind the local-branch.
        Returns False if the remote-branch already contains the current commit (is equal to the local-branch), is ahead of it or
        diverged from it, in which case a push would do nothing useful and a normal push would even fail with a non-fast-forward-error."""
        self.is_git_or_bare_git_repository(folder)
        self.git_fetch(folder, remote)
        remote_ref = f"{remote}/{remotebranchname}"
        if not self.branch_exists(folder, remote_ref):
            return True
        remote_is_ancestor_of_local = self.git_commit_is_ancestor(folder, remote_ref, localbranchname)
        local_is_ancestor_of_remote = self.git_commit_is_ancestor(folder, localbranchname, remote_ref)
        return remote_is_ancestor_of_local and not local_is_ancestor_of_remote

    @GeneralUtilities.check_arguments
    def git_push(self, folder: str, remotename: str, localbranchname: str, remotebranchname: str, forcepush: bool = False, pushalltags: bool = True, verbosity: LogLevel = LogLevel.Quiet,recurse_submodules:bool=False) -> None:
        """Pushes localbranchname to remotebranchname on the given remote (with pushalltags also all tags).
        Without forcepush (and if folder is not a bare repository) the push is skipped (only logged on debug-level) when the
        remote-branch is not strictly behind the local-branch, i.e. when it is equal, ahead or diverged (see git_branch_is_pushable),
        because a push would then fail with a non-fast-forward-error or would have nothing to do. In that case the tags are not pushed
        either. Note that this check fetches from the remote. Raises a ValueError if the push itself fails."""
        self.is_git_or_bare_git_repository(folder)
        if not forcepush and not self.is_bare_git_repository(folder):
            # If the remote-branch already contains the current commit or is ahead of the local-branch there is nothing to push and a
            # normal push would fail with a non-fast-forward-error. In that case do nothing. (Skipped for bare-repositories because
            # git_fetch does not support them.)
            if not self.git_branch_is_pushable(folder, remotename, localbranchname, remotebranchname):
                self.log.log(f"Skip pushing '{localbranchname}' to '{remotebranchname}' on '{remotename}' in '{folder}' because the remote-branch is not behind the local-branch.", LogLevel.Debug)
                return
        argument = ["push"]
        if recurse_submodules:
            argument = argument + ["--recurse-submodules=on-demand"]
        argument = argument + [remotename, f"{localbranchname}:{remotebranchname}"]
        if (forcepush):
            argument.append("--force")
        if (pushalltags):
            argument.append("--tags")
        self.run_program_argsasarray("git", argument, folder, throw_exception_if_exitcode_is_not_zero=True, print_errors_as_information=True)

    @GeneralUtilities.check_arguments
    def git_pull_with_retry(self, folder: str, remote: str, localbranchname: str, remotebranchname: str, force: bool = False, amount_of_attempts: int = 5) -> None:
        GeneralUtilities.retry_action(lambda: self.git_pull(folder, remote, localbranchname, remotebranchname, force), amount_of_attempts)

    @GeneralUtilities.check_arguments
    def git_branch_is_pullable(self, folder: str, remote: str, localbranchname: str, remotebranchname: str) -> bool:
        """Fetches remote and returns whether pulling remotebranchname into localbranchname would advance (fast-forward) the local-branch.
        Returns True if the local-branch is behind the remote-branch (or equal to it).
        Returns False if the local-branch is ahead of the remote-branch (or diverged from it), in which case a pull would do nothing useful and a normal pull would even fail with a non-fast-forward-error."""
        self.is_git_or_bare_git_repository(folder)
        self.git_fetch(folder, remote)
        return self.git_commit_is_ancestor(folder, localbranchname, f"{remote}/{remotebranchname}")

    @GeneralUtilities.check_arguments
    def git_pull(self, folder: str, remote: str, localbranchname: str, remotebranchname: str, force: bool = False) -> None:
        self.is_git_or_bare_git_repository(folder)
        if not force and not self.is_bare_git_repository(folder):
            # If the local-branch is already up-to-date with or ahead of the remote-branch there is nothing to pull and a normal
            # pull would fail with a non-fast-forward-error. In that case do nothing. (Skipped for bare-repositories because
            # those have no working-tree to update and git_fetch does not support them.)
            if not self.git_branch_is_pullable(folder, remote, localbranchname, remotebranchname):
                self.log.log(f"Skip pulling '{remotebranchname}' from '{remote}' into '{localbranchname}' in '{folder}' because the local-branch is not behind the remote-branch.", LogLevel.Debug)
                return
        argument = f"pull {remote} {remotebranchname}:{localbranchname}"
        if force:
            argument = f"{argument} --force"
        self.run_program("git", argument, folder, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_list_remote_branches(self, folder: str, remote: str, fetch: bool) -> list[str]:
        self.is_git_or_bare_git_repository(folder)
        if fetch:
            self.git_fetch(folder, remote)
        run_program_result = self.run_program("git", f"branch -rl {remote}/*", folder, throw_exception_if_exitcode_is_not_zero=True)
        output = GeneralUtilities.string_to_lines(run_program_result[1])
        result = list[str]()
        for item in output:
            striped_item = item.strip()
            if GeneralUtilities.string_has_content(striped_item):
                branch: str = None
                if " " in striped_item:
                    branch = striped_item.split(" ")[0]
                else:
                    branch = striped_item
                branchname = branch[len(remote)+1:]
                if branchname != "HEAD":
                    result.append(branchname)
        return result

    @GeneralUtilities.check_arguments
    def git_clone(self, clone_target_folder: str, remote_repository_path: str, include_submodules: bool = True, mirror: bool = False) -> None:
        if (os.path.isdir(clone_target_folder)):
            raise ValueError(f"Can not clone repository. Target folder '{clone_target_folder}' already exists as folder.")
        else:
            args = ["clone", remote_repository_path, clone_target_folder]
            if include_submodules:
                args.append("--recurse-submodules")
                args.append("--remote-submodules")
            if mirror:
                args.append("--mirror")
            self.run_program_argsasarray("git", args, os.getcwd(), throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_get_all_remote_names(self, directory: str) -> list[str]:
        self.is_git_or_bare_git_repository(directory)
        result = GeneralUtilities.string_to_lines(self.run_program_argsasarray("git", ["remote"], directory, throw_exception_if_exitcode_is_not_zero=True)[1], False)
        return result

    @GeneralUtilities.check_arguments
    def git_get_remote_url(self, directory: str, remote_name: str) -> str:
        self.is_git_or_bare_git_repository(directory)
        result = GeneralUtilities.string_to_lines(self.run_program_argsasarray("git", ["remote", "get-url", remote_name], directory, throw_exception_if_exitcode_is_not_zero=True)[1], False)
        return result[0].replace('\n', '')

    @GeneralUtilities.check_arguments
    def repository_has_remote_with_specific_name(self, directory: str, remote_name: str) -> bool:
        self.is_git_or_bare_git_repository(directory)
        return remote_name in self.git_get_all_remote_names(directory)

    @GeneralUtilities.check_arguments
    def git_add_or_set_remote_address(self, directory: str, remote_name: str, remote_address: str) -> None:
        self.assert_is_git_repository(directory)
        if (self.repository_has_remote_with_specific_name(directory, remote_name)):
            self.run_program_argsasarray("git", ['remote', 'set-url', remote_name, remote_address], directory, throw_exception_if_exitcode_is_not_zero=True)
        else:
            self.run_program_argsasarray("git", ['remote', 'add', remote_name, remote_address], directory, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_stage_all_changes(self, directory: str) -> None:
        self.assert_is_git_repository(directory)
        self.run_program_argsasarray("git", ["add", "-A"], directory, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_unstage_all_changes(self, directory: str) -> None:
        self.assert_is_git_repository(directory)
        self.run_program_argsasarray("git", ["reset"], directory, throw_exception_if_exitcode_is_not_zero=True)
        # TODO ensure this will also be done for submodules

    @GeneralUtilities.check_arguments
    def git_stage_file(self, directory: str, file: str) -> None:
        self.assert_is_git_repository(directory)
        self.run_program_argsasarray("git", ['stage', file], directory, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_unstage_file(self, directory: str, file: str) -> None:
        self.assert_is_git_repository(directory)
        self.run_program_argsasarray("git", ['reset', file], directory, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_discard_unstaged_changes_of_file(self, directory: str, file: str) -> None:
        """Caution: This method works really only for 'changed' files yet. So this method does not work properly for new or renamed files."""
        self.assert_is_git_repository(directory)
        self.run_program_argsasarray("git", ['checkout', file], directory, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_discard_all_unstaged_changes(self, directory: str) -> None:
        """Caution: This function executes 'git clean -df'. This can delete files which maybe should not be deleted. Be aware of that."""
        self.assert_is_git_repository(directory)
        self.run_program_argsasarray("git", ['clean', '-df'], directory, throw_exception_if_exitcode_is_not_zero=True)
        self.run_program_argsasarray("git", ['checkout', '.'], directory, throw_exception_if_exitcode_is_not_zero=True)
        # TODO ensure this will also be done for submodules

    @GeneralUtilities.check_arguments
    def git_commit(self, directory: str, message: str = "Saved changes.", author_name: str = None, author_email: str = None, stage_all_changes: bool = True, no_changes_behavior: int = 0,commit_message_body:str=None) -> str:
        """no_changes_behavior=0 => No commit; no_changes_behavior=1 => Commit anyway; no_changes_behavior=2 => Exception"""
        self.assert_is_git_repository(directory)
        author_name = GeneralUtilities.str_none_safe(author_name).strip()
        author_email = GeneralUtilities.str_none_safe(author_email).strip()
        argument = ['commit', '--quiet', '--allow-empty', '--message', message]
        if commit_message_body is not None:
            argument.extend(['--message', commit_message_body])
        if (GeneralUtilities.string_has_content(author_name)):
            argument.append(f'--author={author_name} <{author_email}>')
        git_repository_has_uncommitted_changes = self.git_repository_has_uncommitted_changes(directory)

        if git_repository_has_uncommitted_changes:
            do_commit = True
            if stage_all_changes:
                self.git_stage_all_changes(directory)
        else:
            if no_changes_behavior == 0:
                self.log.log(f"Commit '{message}' will not be done because there are no changes to commit in repository '{directory}'", LogLevel.Debug)
                do_commit = False
            elif no_changes_behavior == 1:
                self.log.log(f"There are no changes to commit in repository '{directory}'. Commit '{message}' will be done anyway.", LogLevel.Debug)
                do_commit = True
            elif no_changes_behavior == 2:
                raise RuntimeError(f"There are no changes to commit in repository '{directory}'. Commit '{message}' will not be done.")
            else:
                raise ValueError(f"Unknown value for no_changes_behavior: {GeneralUtilities.str_none_safe(no_changes_behavior)}")

        if do_commit:
            self.log.log(f"Commit changes in '{directory}'", LogLevel.Information)
            self.run_program_argsasarray("git", argument, directory, throw_exception_if_exitcode_is_not_zero=True)

        return self.git_get_commit_id(directory)
    
    def search_repository_folder(self,some_file_in_repository:str)->str:
        current_path:str=os.path.dirname(some_file_in_repository)
        while True:
            if self.is_git_repository(current_path):
                return current_path
            parent_path:str=GeneralUtilities.resolve_relative_path("..",current_path)
            if parent_path==current_path:
                break
            current_path=parent_path
        raise ValueError(f"Can not find git-repository for folder \"{some_file_in_repository}\".")
    

    @GeneralUtilities.check_arguments
    def git_create_tag(self, directory: str, target_for_tag: str, tag: str, sign: bool = False, message: str = None) -> None:
        self.is_git_or_bare_git_repository(directory)
        argument = ["tag", tag, target_for_tag]
        if sign:
            if message is None:
                message = f"Created {target_for_tag}"
            argument.extend(["-s", '-m', message])
        self.run_program_argsasarray("git", argument, directory, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_delete_tag(self, directory: str, tag: str) -> None:
        self.is_git_or_bare_git_repository(directory)
        self.run_program_argsasarray("git", ["tag", "--delete", tag], directory, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_checkout(self, directory: str, rev: str, undo_all_changes_after_checkout: bool = True, assert_no_uncommitted_changes: bool = True) -> None:
        self.assert_is_git_repository(directory)
        if assert_no_uncommitted_changes:
            GeneralUtilities.assert_condition(not self.git_repository_has_uncommitted_changes(directory), f"Repository \"{directory}\" has uncommitted changes.")
        self.run_program_argsasarray("git", ["checkout", rev], directory, throw_exception_if_exitcode_is_not_zero=True)
        self.run_program_argsasarray("git", ["submodule", "update", "--recursive"], directory, throw_exception_if_exitcode_is_not_zero=True)
        commit_id=self.git_get_commit_id(directory,"HEAD")
        self.log.log(f"Checked out {commit_id} in \"{directory}\".", LogLevel.Debug)
        if undo_all_changes_after_checkout:
            self.git_undo_all_changes(directory)

    @GeneralUtilities.check_arguments
    def merge_repository(self, repository_folder: str, remote: str, branch: str):
        GeneralUtilities.assert_condition(not self.git_repository_has_uncommitted_changes(repository_folder),f"Can not merge. There are uncommitted changes in \"{repository_folder}\".")
        is_pullable: bool = self.git_branch_is_pullable(repository_folder, remote, branch, branch)
        if is_pullable:
            self.git_pull(repository_folder, remote, branch, branch)
            uncommitted_changes = self.git_repository_has_uncommitted_changes(repository_folder)
            GeneralUtilities.assert_condition(not uncommitted_changes, f"Pulling remote \"{remote}\" in \"{repository_folder}\" caused new uncommitted files.")
        self.git_checkout(repository_folder, branch)
        self.git_merge(repository_folder, f"{remote}/{branch}", branch)
        self.git_push_with_retry(repository_folder, remote, branch, branch)
        self.git_checkout(repository_folder, branch)
        #TODO optional: check for merge conflicts and if there is one merge conflict print a warning

    @GeneralUtilities.check_arguments
    def git_merge_abort(self, directory: str) -> None:
        self.assert_is_git_repository(directory)
        self.run_program_argsasarray("git", ["merge", "--abort"], directory, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_merge(self, directory: str, sourcebranch: str, targetbranch: str, fastforward: bool = True, commit: bool = True, commit_message: str = None, undo_all_changes_after_checkout: bool = True, assert_no_uncommitted_changes: bool = True) -> str:
        self.assert_is_git_repository(directory)
        self.git_checkout(directory, targetbranch, undo_all_changes_after_checkout, assert_no_uncommitted_changes)
        args = ["merge"]
        if not commit:
            args.append("--no-commit")
        if not fastforward:
            args.append("--no-ff")
        if commit_message is not None:
            args.append("-m")
            args.append(commit_message)
        args.append(sourcebranch)
        self.run_program_argsasarray("git", args, directory, throw_exception_if_exitcode_is_not_zero=True)
        self.run_program_argsasarray("git", ["submodule", "update"], directory, throw_exception_if_exitcode_is_not_zero=True)
        return self.git_get_commit_id(directory)

    @GeneralUtilities.check_arguments
    def git_undo_all_changes(self, directory: str) -> None:
        """Caution: This function executes 'git clean -df'. This can delete files which maybe should not be deleted. Be aware of that."""
        self.assert_is_git_repository(directory)
        self.git_unstage_all_changes(directory)
        self.git_discard_all_unstaged_changes(directory)

    @GeneralUtilities.check_arguments
    def git_fetch_or_clone_all_in_directory(self, source_directory: str, target_directory: str) -> None:
        for subfolder in GeneralUtilities.get_direct_folders_of_folder(source_directory):
            foldername = os.path.basename(subfolder)
            if self.is_git_repository(subfolder):
                source_repository = subfolder
                target_repository = os.path.join(target_directory, foldername)
                if os.path.isdir(target_repository):
                    # fetch
                    self.git_fetch(target_repository)
                else:
                    # clone
                    self.git_clone(target_repository, source_repository, include_submodules=True, mirror=True)

    def get_git_submodules(self, directory: str) -> list[str]:
        self.is_git_or_bare_git_repository(directory)
        e = self.run_program("git", "submodule status", directory)
        result = []
        for submodule_line in GeneralUtilities.string_to_lines(e[1], False, True):
            result.append(submodule_line.split(' ')[1])
        return result

    @GeneralUtilities.check_arguments
    def file_is_git_ignored(self, file_in_repository: str, repositorybasefolder: str) -> None:
        self.is_git_or_bare_git_repository(repositorybasefolder)
        exit_code = self.run_program_argsasarray("git", ['check-ignore', file_in_repository], repositorybasefolder, throw_exception_if_exitcode_is_not_zero=False)[0]
        if (exit_code == 0):
            return True
        if (exit_code == 1):
            return False
        raise ValueError(f"Unable to calculate whether '{file_in_repository}' in repository '{repositorybasefolder}' is ignored due to git-exitcode {exit_code}.")

    @GeneralUtilities.check_arguments
    def get_not_git_ignored_files_of_folder(self, folder: str, file_extension: str = None) -> list[str]:
        """Returns the absolute paths of all files inside 'folder' (which must lie within a git-repository)
        that are not git-ignored, i.e. tracked files and untracked-but-not-ignored files; git-ignored content
        like 'node_modules', 'bin' or 'obj' is excluded. When 'file_extension' is set (e.g. '.cs') only files
        with that extension are returned."""
        if not os.path.isdir(folder):
            return []
        # Run git from within 'folder' so the listing is limited to that subtree. "--cached" lists tracked
        # files, "--others" untracked ones and "--exclude-standard" drops git-ignored files. "core.quotePath=false"
        # keeps non-ascii paths unquoted. The resulting paths are relative to 'folder'.
        lines = GeneralUtilities.string_to_lines(self.run_program_argsasarray("git", ["-c", "core.quotePath=false", "ls-files", "--cached", "--others", "--exclude-standard"], folder, throw_exception_if_exitcode_is_not_zero=True)[1], False)
        result: list[str] = []
        # A set is used for the duplicate-check because a lookup in the result-list would make this quadratic, which is too slow for repositories with a lot of files.
        already_added: set[str] = set()
        for line in lines:
            if not GeneralUtilities.string_has_content(line):
                continue
            absolute_path = GeneralUtilities.resolve_relative_path(line.strip(), folder)
            if file_extension is not None and not absolute_path.endswith(file_extension):
                continue
            if not os.path.isfile(absolute_path):  # a tracked-but-deleted file would still be listed by "--cached"
                continue
            if absolute_path not in already_added:
                already_added.add(absolute_path)
                result.append(absolute_path)
        return result

    @GeneralUtilities.check_arguments
    def git_discard_all_changes(self, repository: str) -> None:
        self.assert_is_git_repository(repository)
        self.run_program_argsasarray("git", ["reset", "HEAD", "."], repository, throw_exception_if_exitcode_is_not_zero=True)
        self.run_program_argsasarray("git", ["checkout", "."], repository, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_get_current_branch_name(self, repository: str) -> str:
        self.assert_is_git_repository(repository)
        result = self.run_program_argsasarray("git", ["rev-parse", "--abbrev-ref", "HEAD"], repository, throw_exception_if_exitcode_is_not_zero=True)
        return result[1].replace("\r", GeneralUtilities.empty_string).replace("\n", GeneralUtilities.empty_string)

    @GeneralUtilities.check_arguments
    def git_get_outermost_superproject_working_tree(self, repository: str) -> str:
        """Returns the working-tree of the outermost repository which contains the given repository as (possibly nested) submodule.
        If the given repository is not a submodule, the repository itself is returned.
        This is the smallest folder which contains the real git-folder of a submodule (which is located in the git-folder of its superproject)."""
        self.assert_is_git_repository(repository)
        result: str = repository
        while True:
            stdout: str = self.run_program_argsasarray("git", ["rev-parse", "--show-superproject-working-tree"], result, throw_exception_if_exitcode_is_not_zero=True)[1]
            superproject: str = stdout.replace("\r", GeneralUtilities.empty_string).replace("\n", GeneralUtilities.empty_string)
            if not GeneralUtilities.string_has_content(superproject):
                return os.path.normpath(result)
            result = superproject

    @GeneralUtilities.check_arguments
    def git_set_local_configuration_value(self, repository: str, key: str, value: str) -> None:
        """Sets a git-configuration-value in the local configuration of the given repository (does not modify the global or system configuration)."""
        self.assert_is_git_repository(repository)
        self.run_program_argsasarray("git", ["config", "--local", key, value], repository, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def git_get_commitid_of_tag(self, repository: str, tag: str) -> str:
        self.is_git_or_bare_git_repository(repository)
        stdout = self.run_program_argsasarray("git", ["rev-list", "-n", "1", tag], repository)
        result = stdout[1].replace("\r", GeneralUtilities.empty_string).replace("\n", GeneralUtilities.empty_string)
        return result

    @GeneralUtilities.check_arguments
    def git_get_tags(self, repository: str) -> list[str]:
        self.is_git_or_bare_git_repository(repository)
        tags = [line.replace("\r", GeneralUtilities.empty_string) for line in self.run_program_argsasarray(
            "git", ["tag"], repository)[1].split("\n") if len(line) > 0]
        return tags

    @GeneralUtilities.check_arguments
    def git_move_tags_to_another_branch(self, repository: str, tag_source_branch: str, tag_target_branch: str, sign: bool = False, message: str = None) -> None:
        self.is_git_or_bare_git_repository(repository)
        tags = self.git_get_tags(repository)
        tags_count = len(tags)
        counter = 0
        for tag in tags:
            counter = counter+1
            self.log.log(f"Process tag {counter}/{tags_count}.", LogLevel.Information)
            # tag is on source-branch
            if self.git_commit_is_ancestor(repository, tag, tag_source_branch):
                commit_id_old = self.git_get_commit_id(repository, tag)
                commit_date: datetime = self.git_get_commit_date(repository, commit_id_old)
                date_as_string = self.__datetime_to_string_for_git(commit_date)
                search_commit_result = self.run_program_argsasarray("git", ["log", f'--after="{date_as_string}"', f'--before="{date_as_string}"', "--pretty=format:%H", tag_target_branch], repository, throw_exception_if_exitcode_is_not_zero=False)
                if search_commit_result[0] != 0 or not GeneralUtilities.string_has_nonwhitespace_content(search_commit_result[1]):
                    raise ValueError(f"Can not calculate corresponding commit for tag '{tag}'.")
                commit_id_new = search_commit_result[1]
                self.git_delete_tag(repository, tag)
                self.git_create_tag(repository, commit_id_new, tag, sign, message)

    @GeneralUtilities.check_arguments
    def get_current_git_commit_has_tag(self, repository_folder: str) -> bool:
        # Returns whether the currently checked-out commit (HEAD) itself has a tag.
        # "git tag --points-at HEAD" lists all tags (annotated and lightweight) that point exactly at HEAD;
        # this is not the same as "a tag is reachable from HEAD" (for that see get_latest_git_tag/git_repository_has_tags).
        self.is_git_or_bare_git_repository(repository_folder)
        result = self.run_program_argsasarray("git", ["tag", "--points-at", "HEAD"], repository_folder, throw_exception_if_exitcode_is_not_zero=False)
        return result[0] == 0 and GeneralUtilities.string_has_content(result[1])

    @GeneralUtilities.check_arguments
    def git_repository_has_tags(self, repository_folder: str) -> bool:
        # Returns whether the repository contains at least one tag (regardless of the currently checked-out commit).
        self.is_git_or_bare_git_repository(repository_folder)
        result = self.run_program_argsasarray("git", ["tag"], repository_folder, throw_exception_if_exitcode_is_not_zero=False)
        return result[0] == 0 and GeneralUtilities.string_has_content(result[1])

    @GeneralUtilities.check_arguments
    def get_latest_git_tag(self, repository_folder: str) -> str:
        self.is_git_or_bare_git_repository(repository_folder)
        result = self.run_program_argsasarray("git", ["describe", "--tags", "--abbrev=0"], repository_folder)
        result = result[1].replace("\r", GeneralUtilities.empty_string).replace("\n", GeneralUtilities.empty_string)
        return result

    @GeneralUtilities.check_arguments
    def get_staged_or_committed_git_ignored_files(self, repository_folder: str) -> list[str]:
        self.assert_is_git_repository(repository_folder)
        temp_result = self.run_program_argsasarray("git", ["ls-files", "-i", "-c", "--exclude-standard"], repository_folder)
        temp_result = temp_result[1].replace("\r", GeneralUtilities.empty_string)
        result = [line for line in temp_result.split("\n") if len(line) > 0]
        return result

    @GeneralUtilities.check_arguments
    def git_repository_has_commits(self, repository_folder: str) -> bool:
        self.assert_is_git_repository(repository_folder)
        return self.run_program_argsasarray("git", ["rev-parse", "--verify", "HEAD"], repository_folder, throw_exception_if_exitcode_is_not_zero=False)[0] == 0

    @GeneralUtilities.check_arguments
    def run_git_command_in_repository_and_submodules(self, repository_folder: str, arguments: list[str],print_live_output:bool) -> None:
        GeneralUtilities.assert_condition(self.is_git_or_bare_git_repository(repository_folder),f"\"{repository_folder}\" is not a git-repository.")
        self.log.log("Run \"git "+" ".join(arguments)+f"\" in {repository_folder} and its submodules...",LogLevel.Debug)
        self.run_program_argsasarray("git", arguments, repository_folder,print_live_output=print_live_output)
        if not self.is_bare_git_repository(repository_folder) and 0<len(self.get_git_submodules(repository_folder)):
            self.run_program_argsasarray("git", ["submodule", "foreach", "--recursive", "git"]+arguments, repository_folder,print_live_output=print_live_output)

    @GeneralUtilities.check_arguments
    def export_filemetadata(self, folder: str, target_file: str, encoding: str = "utf-8", filter_function=None) -> None:
        folder = GeneralUtilities.resolve_relative_path_from_current_working_directory(folder)
        lines = list()
        path_prefix = len(folder)+1
        items = dict()
        for item in GeneralUtilities.get_all_folders_of_folder(folder):
            items[item] = "d"
        for item in GeneralUtilities.get_all_files_of_folder(folder):
            items[item] = "f"
        for file_or_folder, item_type in items.items():
            truncated_file = file_or_folder[path_prefix:]
            if (filter_function is None or filter_function(folder, truncated_file)):
                owner_and_permission = self.get_file_owner_and_file_permission(file_or_folder)
                user = owner_and_permission[0]
                permissions = owner_and_permission[1]
                lines.append(f"{truncated_file};{item_type};{user};{permissions}")
        lines = sorted(lines, key=str.casefold)
        with open(target_file, "w", encoding=encoding) as file_object:
            file_object.write("\n".join(lines))

    @GeneralUtilities.check_arguments
    def escape_git_repositories_in_folder(self, folder: str) -> dict[str, str]:
        return self.__escape_git_repositories_in_folder_internal(folder, dict[str, str]())

    @GeneralUtilities.check_arguments
    def __escape_git_repositories_in_folder_internal(self, folder: str, renamed_items: dict[str, str]) -> dict[str, str]:
        for file in GeneralUtilities.get_direct_files_of_folder(folder):
            filename = os.path.basename(file)
            if ".git" in filename:
                new_name = filename.replace(".git", ".gitx")
                target = os.path.join(folder, new_name)
                os.rename(file, target)
                renamed_items[target] = file
        for subfolder in GeneralUtilities.get_direct_folders_of_folder(folder):
            foldername = os.path.basename(subfolder)
            if ".git" in foldername:
                new_name = foldername.replace(".git", ".gitx")
                subfolder2 = os.path.join(str(Path(subfolder).parent), new_name)
                os.rename(subfolder, subfolder2)
                renamed_items[subfolder2] = subfolder
            else:
                subfolder2 = subfolder
            self.__escape_git_repositories_in_folder_internal(subfolder2, renamed_items)
        return renamed_items

    @GeneralUtilities.check_arguments
    def deescape_git_repositories_in_folder(self, renamed_items: dict[str, str]):
        for renamed_item, original_name in renamed_items.items():
            os.rename(renamed_item, original_name)

    @GeneralUtilities.check_arguments
    def is_git_repository(self, folder: str) -> bool:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        folder=folder.replace("\\","/")
        if folder.endswith("/"):
            folder = folder[:-1]
        if not self.is_folder(folder):
            raise ValueError(f"Folder '{folder}' does not exist.")
        git_folder_path = f"{folder}/.git"
        return self.is_folder(git_folder_path) or self.is_file(git_folder_path)

    @GeneralUtilities.check_arguments
    def is_bare_git_repository(self, folder: str) -> bool:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        if folder.endswith("/") or folder.endswith("\\"):
            folder = folder[:-1]
        if not self.is_folder(folder):
            raise ValueError(f"Folder '{folder}' does not exist.")
        return folder.endswith(".git")

    @GeneralUtilities.check_arguments
    def is_git_or_bare_git_repository(self, folder: str) -> bool:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        return self.is_git_repository(folder) or self.is_bare_git_repository(folder)

    @GeneralUtilities.check_arguments
    def assert_is_git_repository(self, folder: str) -> str:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        GeneralUtilities.assert_condition(self.is_git_repository(folder), f"'{folder}' is not a git-repository.")

    @GeneralUtilities.check_arguments
    def convert_git_repository_to_bare_repository(self, repository_folder: str):
        repository_folder = repository_folder.replace("\\", "/")
        self.assert_is_git_repository(repository_folder)
        git_folder = repository_folder + "/.git"
        if not self.is_folder(git_folder):
            raise ValueError(f"Converting '{repository_folder}' to a bare repository is not possible. The folder '{git_folder}' does not exist. Converting is currently only supported when the git-folder is a direct folder in a repository and not a reference to another location.")
        target_folder: str = repository_folder + ".git"
        GeneralUtilities.ensure_directory_exists(target_folder)
        GeneralUtilities.move_content_of_folder(git_folder, target_folder)
        GeneralUtilities.ensure_directory_does_not_exist(repository_folder)
        self.run_program_argsasarray("git", ["config", "--bool", "core.bare", "true"], target_folder)

    @GeneralUtilities.check_arguments
    def assert_no_uncommitted_changes(self, repository_folder: str,custom_message:str=None) -> None:
        if self.git_repository_has_uncommitted_changes(repository_folder):
            diff_result = self.run_program("git", "diff HEAD", repository_folder, throw_exception_if_exitcode_is_not_zero=False)
            # "git diff HEAD" only shows changes of tracked files; list the untracked files separately so they are shown here too.
            untracked_files_result = self.run_program_argsasarray("git", ["ls-files", "--exclude-standard", "--others"], repository_folder, throw_exception_if_exitcode_is_not_zero=False)
            GeneralUtilities.write_message_to_stderr(f"Uncommitted changes in '{repository_folder}':")
            if GeneralUtilities.string_has_content(diff_result[1]):
                GeneralUtilities.write_message_to_stderr(diff_result[1])
            if GeneralUtilities.string_has_content(untracked_files_result[1]):
                GeneralUtilities.write_message_to_stderr("Untracked files:")
                GeneralUtilities.write_message_to_stderr(untracked_files_result[1])
            if custom_message:
                raise ValueError(f"Repository '{repository_folder}' has uncommitted changes: "+custom_message)
            else:
                raise ValueError(f"Repository '{repository_folder}' has uncommitted changes.")

    @GeneralUtilities.check_arguments
    def list_content(self, path: str, include_files: bool, include_folder: bool, printonlynamewithoutpath: bool) -> list[str]:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        result: list[str] = []
        if self.program_runner.will_be_executed_locally():
            if include_files:
                result = result + GeneralUtilities.get_direct_files_of_folder(path)
            if include_folder:
                result = result + GeneralUtilities.get_direct_folders_of_folder(path)
        else:
            arguments = ["--path", path]
            if not include_files:
                arguments = arguments+["--excludefiles"]
            if not include_folder:
                arguments = arguments+["--excludedirectories"]
            if printonlynamewithoutpath:
                arguments = arguments+["--printonlynamewithoutpath"]
            exit_code, stdout, stderr, _ = self.run_program_argsasarray("sclistfoldercontent", arguments, throw_exception_if_exitcode_is_not_zero=False)
            if exit_code == 0:
                for line in stdout.split("\n"):
                    normalized_line = line.replace("\r", "")
                    result.append(normalized_line)
            else:
                raise ValueError(f"Fatal error occurred while listing the content of folder '{path}'. Exitcode: {exit_code}, StdErr: '{stderr}'")
        result = [item for item in result if GeneralUtilities.string_has_nonwhitespace_content(item)]
        return result

    @GeneralUtilities.check_arguments
    def is_file(self, path: str) -> bool:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        if self.program_runner.will_be_executed_locally():
            return os.path.isfile(path)  # works only locally, but much more performant than always running an external program
        else:
            exit_code, _, stderr, _ = self.run_program_argsasarray("scfileexists", ["--path", path], throw_exception_if_exitcode_is_not_zero=False)  # works platform-indepent
            if exit_code == 0:
                return True
            elif exit_code == 1:
                raise ValueError(f"Not calculable whether file '{path}' exists. StdErr: '{stderr}'")
            elif exit_code == 2:
                return False
            raise ValueError(f"Fatal error occurred while checking whether file '{path}' exists. StdErr: '{stderr}'")

    @GeneralUtilities.check_arguments
    def get_size(self, path: str) -> int:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        if self.program_runner.will_be_executed_locally():
            return os.path.getsize(path)  # works only locally, but much more performant than always running an external program
        else:
            exit_code, stdout, stderr, _ = self.run_program_argsasarray("scgetsize", ["--path", path], throw_exception_if_exitcode_is_not_zero=False)  # works platform-indepent
            if exit_code == 0:
                return int(stdout.replace("\r","").replace("\n","").strip())
            else:
                raise ValueError(f"Fatal error occurred while checking whether file '{path}' exists. StdErr: '{stderr}'")

    @GeneralUtilities.check_arguments
    def is_folder(self, path: str) -> bool:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        if self.program_runner.will_be_executed_locally():  # works only locally, but much more performant than always running an external program
            return os.path.isdir(path)
        else:
            exit_code, _, stderr, _ = self.run_program_argsasarray("scfolderexists", ["--path", path], throw_exception_if_exitcode_is_not_zero=False)  # works platform-indepent
            if exit_code == 0:
                return True
            elif exit_code == 1:
                raise ValueError(f"Not calculable whether folder '{path}' exists. StdErr: '{stderr}'")
            elif exit_code == 2:
                return False
            raise ValueError(f"Fatal error occurred while checking whether folder '{path}' exists. StdErr: '{stderr}'")



    @GeneralUtilities.check_arguments
    def set_file_content(self, path: str, content: str, encoding: str = "utf-8") -> None:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        if self.program_runner.will_be_executed_locally():
            GeneralUtilities.write_text_to_file(path, content, encoding)
        else:
            content_bytes = content.encode('utf-8')
            base64_bytes = base64.b64encode(content_bytes)
            base64_string = base64_bytes.decode('utf-8')
            self.run_program_argsasarray("scsetcontentoffile", ["--path", path, "--argumentisinbase64", "--content", base64_string])  # works platform-independent

    @GeneralUtilities.check_arguments
    def file_contains_content(self, path: str, content: str, treat_content_as_regex: bool = False, case_sensitive: bool = True, encoding: str = "utf-8") -> bool:
        """Returns True if `content` appears in the file at `path`. With treat_content_as_regex=True
        the search is done via re.search, otherwise plain substring containment is checked."""
        GeneralUtilities.assert_file_exists(path)
        file_content = GeneralUtilities.read_text_from_file(path, encoding)
        if treat_content_as_regex:
            flags = 0 if case_sensitive else re.IGNORECASE
            return re.search(content, file_content, flags) is not None
        if case_sensitive:
            return content in file_content
        return content.lower() in file_content.lower()

    @GeneralUtilities.check_arguments
    def remove(self, path: str) -> None:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        if self.program_runner.will_be_executed_locally():  # works only locally, but much more performant than always running an external program
            if os.path.isdir(path):
                GeneralUtilities.ensure_directory_does_not_exist(path)
            if os.path.isfile(path):
                GeneralUtilities.ensure_file_does_not_exist(path)
        else:
            if self.is_file(path):
                exit_code, stdout, stderr, _ = self.run_program_argsasarray("scremovefile", ["--path", path], throw_exception_if_exitcode_is_not_zero=False)  # works platform-indepent
                if exit_code != 0:
                    raise ValueError(f"Fatal error occurred while removing file '{path}'; Exitcode: '{exit_code}'; StdOut: '{stdout}'. StdErr: '{stderr}'")
            if self.is_folder(path):
                exit_code, stdout, stderr, _ = self.run_program_argsasarray("scremovefolder", ["--path", path], throw_exception_if_exitcode_is_not_zero=False)  # works platform-indepent
                if exit_code != 0:
                    raise ValueError(f"Fatal error occurred while removing folder '{path}'; Exitcode: '{exit_code}'; StdOut: '{stdout}'. StdErr: '{stderr}'")

    @GeneralUtilities.check_arguments
    def rename(self,  source: str, target: str) -> None:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        if self.program_runner.will_be_executed_locally():  # works only locally, but much more performant than always running an external program
            os.rename(source, target)
        else:
            exit_code, stdout, stderr, _ = self.run_program_argsasarray("screname", ["--source", source, "--target", target], throw_exception_if_exitcode_is_not_zero=False)  # works platform-indepent
            if exit_code != 0:
                raise ValueError(f"Fatal error occurred while renaming '{source}' to '{target}'; Exitcode: '{exit_code}'; StdOut: '{stdout}'. StdErr: '{stderr}'")

    @GeneralUtilities.check_arguments
    def copy(self, source: str, target: str) -> None:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        if self.program_runner.will_be_executed_locally():  # works only locally, but much more performant than always running an external program
            if os.path.isfile(target) or os.path.isdir(target):
                raise ValueError(f"Can not copy to '{target}' because the target already exists.")
            if os.path.isfile(source):
                shutil.copyfile(source, target)
            elif os.path.isdir(source):
                GeneralUtilities.ensure_directory_exists(target)
                GeneralUtilities.copy_content_of_folder(source, target)
            else:
                raise ValueError(f"'{source}' can not be copied because the path does not exist.")
        else:
            exit_code, stdout, stderr, _ = self.run_program_argsasarray("sccopy", ["--source", source, "--target", target], throw_exception_if_exitcode_is_not_zero=False)  # works platform-indepent
            if exit_code != 0:
                raise ValueError(f"Fatal error occurred while copying '{source}' to '{target}'; Exitcode: '{exit_code}'; StdOut: '{stdout}'. StdErr: '{stderr}'")

    @GeneralUtilities.check_arguments
    def get_file_content(self, file: str, encoding: str = "utf-8", from_line: int = None, to_line: int = None) -> str:
        """Returns the content of the file. With from_line and/or to_line (both 1-based and inclusive) the returned
        content can be restricted to a range of lines."""
        content = GeneralUtilities.read_text_from_file(file, encoding)
        if from_line is None and to_line is None:
            return content
        lines = content.splitlines()
        start_index = 0 if from_line is None else max(from_line - 1, 0)
        end_index = len(lines) if to_line is None else min(to_line, len(lines))
        return "\n".join(lines[start_index:end_index])

    @GeneralUtilities.check_arguments
    def create_skill(self, skill_name: str, description: str, repository_folder: str = None, tags: list[str] = None, priority: str = None, triggers: list[str] = None) -> str:
        """Generates a skill-folder ('skills/<skill_name>/' with a lightweight 'skill.json' and a lazy-loaded 'detail.md').
        The skill is created in the given repository-folder, or - if none is given - in the current working-directory when
        that is a git-repository, otherwise in the user's ScriptCollection-configuration-folder. Returns the skill-folder."""
        if tags is None:
            tags = []
        if triggers is None:
            triggers = []
        if priority is None:
            priority = "medium"
        if repository_folder is not None:
            base_folder = repository_folder
        elif self.is_git_repository(os.getcwd()):
            base_folder = os.getcwd()
        else:
            base_folder = GeneralUtilities.get_scriptcollection_configuration_folder()
        skill_folder = os.path.join(base_folder, "skills", skill_name)
        GeneralUtilities.ensure_directory_exists(skill_folder)
        skill_definition = {
            "name": skill_name,
            "description": description,
            "triggers": triggers,
            "tags": tags,
            "priority": priority,
        }
        GeneralUtilities.write_text_to_file(os.path.join(skill_folder, "skill.json"), json.dumps(skill_definition, indent=2))
        detail_file = os.path.join(skill_folder, "detail.md")
        detail_content = f"# {skill_name}\n\n{description}\n\n## Details\n\n<!-- Add the detailed (lazy-loaded) instructions for this skill here. -->\n"
        GeneralUtilities.write_text_to_file(detail_file, detail_content)
        return skill_folder

    @GeneralUtilities.check_arguments
    def create_file(self, path: str, error_if_already_exists: bool, create_necessary_folder: bool) -> None:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        if self.program_runner.will_be_executed_locally():
            if not os.path.isabs(path):
                path = os.path.join(os.getcwd(), path)

            if os.path.isfile(path) and error_if_already_exists:
                raise ValueError(f"File '{path}' already exists.")

            # TODO maybe it should be checked if there is a folder with the same path which already exists.

            folder = os.path.dirname(path)

            if not os.path.isdir(folder):
                if create_necessary_folder:
                    GeneralUtilities.ensure_directory_exists(folder)  # TODO check if this also creates nested folders if required
                else:
                    raise ValueError(f"Folder '{folder}' does not exist.")

            GeneralUtilities.ensure_file_exists(path)
        else:
            arguments = ["--path", path]

            if error_if_already_exists:
                arguments = arguments+["--errorwhenexists"]

            if create_necessary_folder:
                arguments = arguments+["--createnecessaryfolder"]

            exit_code, stdout, stderr, _ = self.run_program_argsasarray("sccreatefile", arguments, throw_exception_if_exitcode_is_not_zero=False)  # works platform-indepent
            if exit_code != 0:
                raise ValueError(f"Fatal error occurred while creating file '{path}'; Exitcode: '{exit_code}'; StdOut: '{stdout}'. StdErr: '{stderr}'")

    @GeneralUtilities.check_arguments
    def create_folder(self, path: str, error_if_already_exists: bool, create_necessary_folder: bool) -> None:
        """This function works platform-independent also for non-local-executions if the ScriptCollection commandline-commands are available as global command on the target-system."""
        if self.program_runner.will_be_executed_locally():
            if not os.path.isabs(path):
                path = os.path.join(os.getcwd(), path)

            if os.path.isdir(path) and error_if_already_exists:
                raise ValueError(f"Folder '{path}' already exists.")

            # TODO maybe it should be checked if there is a file with the same path which already exists.

            folder = os.path.dirname(path)

            if not os.path.isdir(folder):
                if create_necessary_folder:
                    GeneralUtilities.ensure_directory_exists(folder)  # TODO check if this also creates nested folders if required
                else:
                    raise ValueError(f"Folder '{folder}' does not exist.")

            GeneralUtilities.ensure_directory_exists(path)
        else:
            arguments = ["--path", path]

            if error_if_already_exists:
                arguments = arguments+["--errorwhenexists"]

            if create_necessary_folder:
                arguments = arguments+["--createnecessaryfolder"]

            exit_code, stdout, stderr, _ = self.run_program_argsasarray("sccreatefolder", arguments, throw_exception_if_exitcode_is_not_zero=False)  # works platform-indepent
            if exit_code != 0:
                raise ValueError(f"Fatal error occurred while creating folder '{path}'; Exitcode: '{exit_code}'; StdOut: '{stdout}'. StdErr: '{stderr}'")

    @GeneralUtilities.check_arguments
    def __sort_fmd(self, line: str):
        parts: list = line.split(";")
        filetype: str = parts[1]
        if filetype == "d":
            return -1
        if filetype == "f":
            return 1
        return 0

    @GeneralUtilities.check_arguments
    def restore_filemetadata(self, folder: str, source_file: str, strict=False, encoding: str = "utf-8", create_folder_is_not_exist: bool = True) -> None:
        lines = GeneralUtilities.read_lines_from_file(source_file, encoding)
        lines.sort(key=self.__sort_fmd)
        for line in lines:
            parts: list = line.split(";")
            full_path_of_file_or_folder: str = os.path.join(folder, parts[0])
            filetype: str = parts[1]
            user: str = parts[2]
            permissions: str = parts[3]
            if filetype == "d" and create_folder_is_not_exist and not os.path.isdir(full_path_of_file_or_folder):
                GeneralUtilities.ensure_directory_exists(full_path_of_file_or_folder)
            if (filetype == "f" and os.path.isfile(full_path_of_file_or_folder)) or (filetype == "d" and os.path.isdir(full_path_of_file_or_folder)):
                self.set_owner(full_path_of_file_or_folder, user, os.name != 'nt')
                self.set_permission(full_path_of_file_or_folder, permissions)
            else:
                if strict:
                    if filetype == "f":
                        filetype_full = "File"
                    elif filetype == "d":
                        filetype_full = "Directory"
                    else:
                        raise ValueError(f"Unknown filetype: {GeneralUtilities.str_none_safe(filetype)}")
                    raise ValueError(f"{filetype_full} '{full_path_of_file_or_folder}' does not exist")

    @GeneralUtilities.check_arguments
    def __calculate_length_in_seconds(self, filename: str, folder: str) -> float:
        argument = ['-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', filename]
        result = self.run_program_argsasarray("ffprobe", argument, folder, throw_exception_if_exitcode_is_not_zero=True)
        return float(result[1].replace('\n', ''))

    @GeneralUtilities.check_arguments
    def __create_thumbnails(self, filename: str, fps: str, folder: str, tempname_for_thumbnails: str) -> list[str]:
        argument = ['-i', filename, '-r', fps, '-vf', 'scale=-1:120', '-vcodec', 'png', f'{tempname_for_thumbnails}-%002d.png']
        self.run_program_argsasarray("ffmpeg", argument, folder, throw_exception_if_exitcode_is_not_zero=True)
        files = GeneralUtilities.get_direct_files_of_folder(folder)
        result: list[str] = []
        regex = "^"+re.escape(tempname_for_thumbnails)+"\\-\\d+\\.png$"
        regex_for_files = re.compile(regex)
        for file in files:
            filename = os.path.basename(file)
            if regex_for_files.match(filename):
                result.append(file)
        GeneralUtilities.assert_condition(0 < len(result), "No thumbnail-files found.")
        return result

    @GeneralUtilities.check_arguments
    def __create_thumbnail(self, outputfilename: str, folder: str, length_in_seconds: float, tempname_for_thumbnails: str, amount_of_images: int) -> None:
        duration = timedelta(seconds=length_in_seconds)
        info = GeneralUtilities.timedelta_to_simple_string(duration)
        next_square_number = GeneralUtilities.get_next_square_number(amount_of_images)
        root = math.sqrt(next_square_number)
        rows: int = root  # 5
        columns: int = root  # math.ceil(amount_of_images/rows)
        argument = ['-title', f'"{outputfilename} ({info})"', '-tile', f'{rows}x{columns}', f'{tempname_for_thumbnails}*.png', f'{outputfilename}.png']
        self.run_program_argsasarray("montage", argument, folder, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def __create_thumbnail2(self, outputfilename: str, folder: str, length_in_seconds: float, rows: int, columns: int, tempname_for_thumbnails: str, amount_of_images: int) -> None:
        duration = timedelta(seconds=length_in_seconds)
        info = GeneralUtilities.timedelta_to_simple_string(duration)
        argument = ['-title', f'"{outputfilename} ({info})"', '-tile', f'{rows}x{columns}', f'{tempname_for_thumbnails}*.png', f'{outputfilename}.png']
        self.run_program_argsasarray("montage", argument, folder, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def __roundup(self, x: float, places: int) -> int:
        d = 10 ** places
        if x < 0:
            return math.floor(x * d) / d
        else:
            return math.ceil(x * d) / d

    @GeneralUtilities.check_arguments
    def generate_thumbnail(self, file: str, frames_per_second: float, tempname_for_thumbnails: str = None, hook=None) -> None:
        if tempname_for_thumbnails is None:
            tempname_for_thumbnails = "t_"+str(uuid.uuid4())

        file = GeneralUtilities.resolve_relative_path_from_current_working_directory(file)
        filename = os.path.basename(file)
        folder = os.path.dirname(file)
        filename_without_extension = Path(file).stem
        preview_files: list[str] = []
        try:
            length_in_seconds = self.__calculate_length_in_seconds(filename, folder)
            # frames per second, example: frames_per_second="20fps" => 20 frames per second
            frames_per_second = self.__roundup(float(frames_per_second[:-3]), 2)
            frames_per_second_as_string = str(frames_per_second)
            preview_files = self.__create_thumbnails(filename, frames_per_second_as_string, folder, tempname_for_thumbnails)
            if hook is not None:
                hook(file, preview_files)
            actual_amount_of_previewframes = len(preview_files)
            self.__create_thumbnail(filename_without_extension, folder, length_in_seconds, tempname_for_thumbnails, actual_amount_of_previewframes)
        finally:
            for thumbnail_to_delete in preview_files:
                os.remove(thumbnail_to_delete)

    @GeneralUtilities.check_arguments
    def generate_thumbnail_by_amount_of_pictures(self, file: str, amount_of_columns: int, amount_of_rows: int, tempname_for_thumbnails: str = None, hook=None) -> None:
        if tempname_for_thumbnails is None:
            tempname_for_thumbnails = "t_"+str(uuid.uuid4())

        file = GeneralUtilities.resolve_relative_path_from_current_working_directory(file)
        filename = os.path.basename(file)
        folder = os.path.dirname(file)
        filename_without_extension = Path(file).stem
        preview_files: list[str] = []
        try:
            length_in_seconds = self.__calculate_length_in_seconds(filename, folder)
            amount_of_previewframes = int(amount_of_columns*amount_of_rows)
            frames_per_second_as_string = f"{amount_of_previewframes-2}/{length_in_seconds}"
            preview_files = self.__create_thumbnails(filename, frames_per_second_as_string, folder, tempname_for_thumbnails)
            if hook is not None:
                hook(file, preview_files)
            actual_amount_of_previewframes = len(preview_files)
            self.__create_thumbnail2(filename_without_extension, folder, length_in_seconds, amount_of_rows, amount_of_columns, tempname_for_thumbnails, actual_amount_of_previewframes)
        finally:
            for thumbnail_to_delete in preview_files:
                os.remove(thumbnail_to_delete)

    @GeneralUtilities.check_arguments
    def start_rtsp_test_stream(self, target_address: str, additional_text: str = None, width: int = 640, height: int = 480, frames_per_second: int = 10, font_file: str = None, working_directory: str = None, background_color: str = "black") -> int:
        """Starts a video-stream which shows a number that is counted up once per second and publishes it to the
given rtsp-address. Returns the process-id of the running ffmpeg, which can be passed to
GeneralUtilities.kill_process to stop the stream again.

The purpose of this stream is to be a reproducible replacement for a real camera in testcases: the picture
depends only on how long the stream is running, so a screenshot which is taken after 1.5 seconds always shows
the same number as a screenshot which is taken after 1.5 seconds in another run.

The address has to point to a running rtsp-server (mediamtx, for example) which accepts the publishing of a
stream; ffmpeg does not open a port by itself.

:param target_address: The rtsp-address to publish to, for example "rtsp://localhost:8554/teststream".
:param additional_text: An optional text which is shown below the number. Useful to tell two streams apart.
                        Only letters, digits and spaces are allowed: everything else would have to be escaped
                        for the filter-syntax of ffmpeg, and a stream which only exists for testcases does not
                        need a text which requires that.
:param font_file: The font which is used. When it is not given then a font of the operating-system is used.
:param background_color: The color of the background, in the notation ffmpeg uses for a color (a name like
                         "black" or "blue", or "0xRRGGBB", or "#RRGGBB").
"""
        GeneralUtilities.assert_condition(target_address.startswith("rtsp://"), f"'{target_address}' is not a rtsp-address.")
        argument: list[str] = self.__get_arguments_for_test_stream(additional_text, width, height, frames_per_second, font_file, background_color) + [
            "-f", "rtsp",
            # Tcp instead of udp, because udp loses pictures under load, which would make a screenshot show
            # something else than the number which belongs to the moment it was taken.
            "-rtsp_transport", "tcp",
            target_address]
        return self.run_program_argsasarray_async("ffmpeg", argument, working_directory, title=f"RTSP-test-stream ({target_address})")

    @GeneralUtilities.check_arguments
    def create_test_stream_video(self, target_file: str, duration_in_seconds: int, additional_text: str = None, width: int = 640, height: int = 480, frames_per_second: int = 10, font_file: str = None, working_directory: str = None, background_color: str = "black") -> None:
        """Writes a video-file which shows the same picture as start_rtsp_test_stream, but into a file instead of
to a rtsp-address and as fast as possible instead of in realtime.

This exists to be able to create the expected pictures of a testcase without recording a stream: the pictures
are the same, so a picture of this file can be used as the baseline for a picture of a recorded stream.

:param target_file: The video-file which is written.
:param duration_in_seconds: How long the video is. The number is counted up once per second, so a video of ten
                            seconds contains the numbers 0 to 9.
:param background_color: The color of the background. It has to be the one the stream is started with, otherwise
                         a picture of this file does not show the same as a picture of that stream.
"""
        argument: list[str] = self.__get_arguments_for_test_stream(additional_text, width, height, frames_per_second, font_file, background_color, realtime=False) + [
            "-t", str(duration_in_seconds),
            "-y", target_file]
        self.run_program_argsasarray("ffmpeg", argument, working_directory, throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def __get_arguments_for_test_stream(self, additional_text: str, width: int, height: int, frames_per_second: int, font_file: str, background_color: str, realtime: bool = True) -> list[str]:
        """Returns the ffmpeg-arguments which produce the picture of a test-stream. The picture is defined here
only once, so that the video which is used as the expected result really shows the same as the stream."""
        if additional_text is not None:
            GeneralUtilities.assert_condition(re.fullmatch("[a-zA-Z0-9 ]+", additional_text) is not None, f"The additional text must consist of letters, digits and spaces only, but it is '{additional_text}'.")
        # The color is put into the description of the lavfi-source, whose parts are separated by colons, so a
        # value which contains one would not be a color anymore but an additional option of that source.
        GeneralUtilities.assert_condition(re.fullmatch("[a-zA-Z0-9#]+", background_color) is not None, f"The background-color must consist of letters, digits and the number-sign only, but it is '{background_color}'.")
        if font_file is None:
            font_file = self.__get_font_file_for_drawing_text()
        # "%{eif:t:d}" is the amount of seconds the stream is running, rounded down to an integer, so the number
        # changes exactly once per second. The colons of it have to be escaped, because the filter-syntax of
        # ffmpeg uses the colon as the separator between two options.
        escaped_font_file = font_file.replace("\\", "/").replace(":", "\\:")
        text_filters: list[str] = [f"drawtext=fontfile='{escaped_font_file}':text='%{{eif\\:t\\:d}}':fontsize={int(height/4)}:fontcolor=white:x=(w-text_w)/2:y=(h-text_h)/2"]
        if additional_text is not None:
            text_filters.append(f"drawtext=fontfile='{escaped_font_file}':text='{additional_text}':fontsize={int(height/12)}:fontcolor=white:x=(w-text_w)/2:y=h*3/4")
        result: list[str] = []
        if realtime:
            # "-re" makes ffmpeg send the pictures in realtime instead of as fast as it can, which is what a
            # camera does and what makes the number correspond to the elapsed time.
            result.append("-re")
        result = result + [
            "-f", "lavfi",
            "-i", f"color=c={background_color}:s={width}x{height}:r={frames_per_second}",
            "-vf", ",".join(text_filters),
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-tune", "zerolatency",
            # Without this the stream is not playable by every client, because they expect a chroma-subsampling
            # which the default of libx264 does not use for this input.
            "-pix_fmt", "yuv420p",
            # One keyframe per second, so a client which connects in between shows a picture immediately.
            "-g", str(frames_per_second)]
        return result

    @GeneralUtilities.check_arguments
    def __get_font_file_for_drawing_text(self) -> str:
        """Returns a font-file of the operating-system. A font-file is used instead of a font-name because
resolving a name requires fontconfig, which does not exist on every system ffmpeg runs on."""
        candidates: list[str] = [
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/TTF/DejaVuSans.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf"]
        for candidate in candidates:
            if os.path.isfile(candidate):
                return candidate
        raise ValueError(f"No font-file was found. Pass one explicitly. Checked: {', '.join(candidates)}")

    @GeneralUtilities.check_arguments
    def extract_pdf_pages(self, file: str, from_page: int, to_page: int, outputfile: str) -> None:
        pdf_reader: PdfReader = PdfReader(file)
        pdf_writer: PdfWriter = PdfWriter()
        start = from_page
        end = to_page
        while start <= end:
            pdf_writer.add_page(pdf_reader.pages[start-1])
            start += 1
        with open(outputfile, 'wb') as out:
            pdf_writer.write(out)

    @GeneralUtilities.check_arguments
    def merge_pdf_files(self, files: list[str], outputfile: str) -> None:
        # TODO add wildcard-option
        pdfFileMerger: PdfWriter = PdfWriter()
        for file in files:
            with open(file, "rb") as f:
                pdfFileMerger.append(f)
        with open(outputfile, "wb") as output:
            pdfFileMerger.write(output)
            pdfFileMerger.close()

    @GeneralUtilities.check_arguments
    def show_missing_files(self, folderA: str, folderB: str):
        for file in GeneralUtilities.get_missing_files(folderA, folderB):
            GeneralUtilities.write_message_to_stdout(file)

    @GeneralUtilities.check_arguments
    def createEmptyFileWithSpecificSize(self, name: str, size_string: str) -> int:
        if size_string.isdigit():
            size = int(size_string)
        else:
            if len(size_string) >= 3:
                if (size_string.endswith("kb")):
                    size = int(size_string[:-2]) * pow(10, 3)
                elif (size_string.endswith("mb")):
                    size = int(size_string[:-2]) * pow(10, 6)
                elif (size_string.endswith("gb")):
                    size = int(size_string[:-2]) * pow(10, 9)
                elif (size_string.endswith("kib")):
                    size = int(size_string[:-3]) * pow(2, 10)
                elif (size_string.endswith("mib")):
                    size = int(size_string[:-3]) * pow(2, 20)
                elif (size_string.endswith("gib")):
                    size = int(size_string[:-3]) * pow(2, 30)
                else:
                    self.log.log("Wrong format", LogLevel.Error)
                    return 1
            else:
                self.log.log("Wrong format", LogLevel.Error)
                return 1
        with open(name, "wb") as f:
            f.seek(size-1)
            f.write(b"\0")
        return 0

    @GeneralUtilities.check_arguments
    def create_hash_of_folder(self, folder: str) -> str:
        hasher = hashlib.sha256()
        hasher.update(os.path.basename(folder).encode())
        root = Path(folder)

        for file in sorted(root.rglob("*")):
            if file.is_file():
                relative_path =GeneralUtilities.normalize_path(file.relative_to(root).as_posix())
                hasher.update(relative_path.encode())
                with file.open("rb") as f:
                    while chunk := f.read(8192):
                        hasher.update(chunk)

        return hasher.hexdigest()

    @GeneralUtilities.check_arguments
    def createSimpleMergeWithoutRelease(self, repository: str, sourcebranch: str, targetbranch: str, remotename: str, remove_source_branch: bool) -> None:
        commitid = self.git_merge(repository, sourcebranch, targetbranch, False, True)
        self.git_merge(repository, targetbranch, sourcebranch, True, True)
        created_version = self.get_semver_version(repository)
        self.git_create_tag(repository, commitid, f"v{created_version}", True)
        self.git_push(repository, remotename, targetbranch, targetbranch, False, True)
        if (GeneralUtilities.string_has_nonwhitespace_content(remotename)):
            self.git_push(repository, remotename, sourcebranch, sourcebranch, False, True)
        if (remove_source_branch):
            self.git_remove_branch(repository, sourcebranch)

    @GeneralUtilities.check_arguments
    def organize_lines_in_file(self, file: str, encoding: str="utf-8", sort: bool = False, remove_duplicated_lines: bool = False, ignore_first_line: bool = False, remove_empty_lines: bool = True, ignored_start_character: list = list()):
        GeneralUtilities.assert_file_exists(file)

        # read file
        lines = GeneralUtilities.read_lines_from_file(file, encoding)
        if (len(lines) == 0):
            return

        # store first line if desired
        if (ignore_first_line):
            first_line = lines.pop(0)

        # remove empty lines if desired
        if remove_empty_lines:
            temp = lines
            lines = []
            for line in temp:
                if (not (GeneralUtilities.string_is_none_or_whitespace(line))):
                    lines.append(line)

        # remove duplicated lines if desired
        if remove_duplicated_lines:
            lines = GeneralUtilities.remove_duplicates(lines)

        # sort lines if desired
        if sort:
            lines = sorted(lines, key=lambda singleline: self.__adapt_line_for_sorting(singleline, ignored_start_character))

        # reinsert first line if required
        if ignore_first_line:
            lines.insert(0, first_line)

        # write result to file
        GeneralUtilities.write_lines_to_file(file, lines, encoding)


    @GeneralUtilities.check_arguments
    def __adapt_line_for_sorting(self, line: str, ignored_start_characters: list):
        result = line.lower()
        while len(result) > 0 and result[0] in ignored_start_characters:
            result = result[1:]
        return result

    @GeneralUtilities.check_arguments
    def generateSnkFiles(self, outputfolder, keysize=4096, amountofkeys=10) -> int:
        GeneralUtilities.ensure_directory_exists(outputfolder)
        for _ in range(amountofkeys):
            file = os.path.join(outputfolder, str(uuid.uuid4())+".snk")
            argument = f"-k {keysize} {file}"
            self.run_program("sn", argument, outputfolder)

    @GeneralUtilities.check_arguments
    def __merge_files(self, sourcefile: str, targetfile: str) -> None:
        with open(sourcefile, "rb") as f:
            source_data = f.read()
        with open(targetfile, "ab") as fout:
            merge_separator = [0x0A]
            fout.write(bytes(merge_separator))
            fout.write(source_data)

    @GeneralUtilities.check_arguments
    def __process_file(self, file: str, substringInFilename: str, newSubstringInFilename: str, conflictResolveMode: str) -> None:
        new_filename = os.path.join(os.path.dirname(file), os.path.basename(file).replace(substringInFilename, newSubstringInFilename))
        if file != new_filename:
            if os.path.isfile(new_filename):
                if filecmp.cmp(file, new_filename):
                    send2trash.send2trash(file)
                else:
                    if conflictResolveMode == "ignore":
                        pass
                    elif conflictResolveMode == "preservenewest":
                        if (os.path.getmtime(file) - os.path.getmtime(new_filename) > 0):
                            send2trash.send2trash(file)
                        else:
                            send2trash.send2trash(new_filename)
                            os.rename(file, new_filename)
                    elif (conflictResolveMode == "merge"):
                        self.__merge_files(file, new_filename)
                        send2trash.send2trash(file)
                    else:
                        raise ValueError('Unknown conflict resolve mode')
            else:
                os.rename(file, new_filename)

    @GeneralUtilities.check_arguments
    def replaceSubstringsInFilenames(self, folder: str, substringInFilename: str, newSubstringInFilename: str, conflictResolveMode: str) -> None:
        for file in GeneralUtilities.absolute_file_paths(folder):
            self.__process_file(file, substringInFilename, newSubstringInFilename, conflictResolveMode)

    @GeneralUtilities.check_arguments
    def __check_file(self, file: str, searchstring: str) -> None:
        bytes_ascii = bytes(searchstring, "ascii")
        # often called "unicode-encoding"
        bytes_utf16 = bytes(searchstring, "utf-16")
        bytes_utf8 = bytes(searchstring, "utf-8")
        with open(file, mode='rb') as file_object:
            content = file_object.read()
            if bytes_ascii in content:
                GeneralUtilities.write_message_to_stdout(file)
            elif bytes_utf16 in content:
                GeneralUtilities.write_message_to_stdout(file)
            elif bytes_utf8 in content:
                GeneralUtilities.write_message_to_stdout(file)

    @GeneralUtilities.check_arguments
    def searchInFiles(self, folder: str, searchstring: str) -> None:
        for file in GeneralUtilities.absolute_file_paths(folder):
            self.__check_file(file, searchstring)

    @GeneralUtilities.check_arguments
    def get_string_as_qr_code(self,string: str) -> None:
        qr = qrcode.QRCode()
        qr.add_data(string)
        f = io.StringIO()
        qr.print_ascii(out=f)
        f.seek(0)
        return f.read()

    @GeneralUtilities.check_arguments
    def __print_qr_code_by_csv_line(self, displayname: str, website: str, emailaddress: str, key: str, period: str) -> None:
        qrcode_content = f"otpauth://totp/{website}:{emailaddress}?secret={key}&issuer={displayname}&period={period}"
        GeneralUtilities.write_message_to_stdout(f"{displayname} ({emailaddress}):")
        GeneralUtilities.write_message_to_stdout(qrcode_content)
        GeneralUtilities.write_message_to_stdout(self.get_string_as_qr_code(qrcode_content))

    @GeneralUtilities.check_arguments
    def show2FAAsQRCode(self, csvfile: str) -> None:
        lines = GeneralUtilities.read_csv_file(csvfile, True)
        lines.sort(key=lambda items: ''.join(items).lower())
        for line in lines:
            self.__print_qr_code_by_csv_line(line[0], line[1], line[2], line[3], line[4])
            GeneralUtilities.write_message_to_stdout(GeneralUtilities.get_longline())

    @GeneralUtilities.check_arguments
    def calculateBitcoinBlockHash(self, block_version_number: str, previousblockhash: str, transactionsmerkleroot: str, timestamp: str, target: str, nonce: str) -> str:
        # Example-values:
        # block_version_number: "00000020"
        # previousblockhash: "66720b99e07d284bd4fe67ff8c49a5db1dd8514fcdab61000000000000000000"
        # transactionsmerkleroot: "7829844f4c3a41a537b3131ca992643eaa9d093b2383e4cdc060ad7dc5481187"
        # timestamp: "51eb505a"
        # target: "c1910018"
        # nonce: "de19b302"
        header = str(block_version_number + previousblockhash + transactionsmerkleroot + timestamp + target + nonce)
        return binascii.hexlify(hashlib.sha256(hashlib.sha256(binascii.unhexlify(header)).digest()).digest()[::-1]).decode('utf-8')

    @GeneralUtilities.check_arguments
    def changeHashOfProgram(self, inputfile: str) -> None:
        valuetoappend = str(uuid.uuid4())

        outputfile = inputfile + '.modified'

        shutil.copy2(inputfile, outputfile)
        with open(outputfile, 'a', encoding="utf-8") as file:
            # TODO use rcedit for .exe-files instead of appending valuetoappend ( https://github.com/electron/rcedit/ )
            # background: you can retrieve the "original-filename" from the .exe-file like discussed here:
            # https://security.stackexchange.com/questions/210843/ is-it-possible-to-change-original-filename-of-an-exe
            # so removing the original filename with rcedit is probably a better way to make it more difficult to detect the programname.
            # this would obviously also change the hashvalue of the program so appending a whitespace is not required anymore.
            file.write(valuetoappend)

    @GeneralUtilities.check_arguments
    def __adjust_folder_name(self, folder: str) -> str:
        result = os.path.dirname(folder).replace("\\", "/")
        if result == "/":
            return GeneralUtilities.empty_string
        else:
            return result

    @GeneralUtilities.check_arguments
    def __create_iso(self, folder, iso_file) -> None:
        created_directories = []
        files_directory = "FILES"
        iso = pycdlib.PyCdlib()
        iso.new()
        files_directory = files_directory.upper()
        iso.add_directory("/" + files_directory)
        created_directories.append("/" + files_directory)
        for root, _, files in os.walk(folder):
            for file in files:
                full_path = os.path.join(root, file)
                with open(full_path, "rb") as file_stream:
                    content = file_stream.read()
                    path_in_iso = '/' + files_directory + \
                        self.__adjust_folder_name(full_path[len(folder)::1]).upper()
                    if path_in_iso not in created_directories:
                        iso.add_directory(path_in_iso)
                        created_directories.append(path_in_iso)
                    iso.add_fp(BytesIO(content), len(content), path_in_iso + '/' + file.upper() + ';1')
        iso.write(iso_file)
        iso.close()

    @GeneralUtilities.check_arguments
    def createISOFileWithObfuscatedFiles(self, inputfolder: str, outputfile: str, printtableheadline, createisofile, extensions) -> None:
        if (os.path.isdir(inputfolder)):
            namemappingfile = "name_map.csv"
            files_directory = inputfolder
            files_directory_obf = f"{files_directory}_Obfuscated"
            self.obfuscateFilesFolder(
                inputfolder, printtableheadline, namemappingfile, extensions)
            os.rename(namemappingfile, os.path.join(
                files_directory_obf, namemappingfile))
            if createisofile:
                self.__create_iso(files_directory_obf, outputfile)
                shutil.rmtree(files_directory_obf)
        else:
            raise ValueError(f"Directory not found: '{inputfolder}'")

    @GeneralUtilities.check_arguments
    def filenameObfuscator(self, inputfolder: str, printtableheadline, namemappingfile: str, extensions: str) -> None:
        obfuscate_all_files = extensions == "*"
        if (obfuscate_all_files):
            obfuscate_file_extensions = None
        else:
            obfuscate_file_extensions = extensions.split(",")
        if (os.path.isdir(inputfolder)):
            printtableheadline = GeneralUtilities.string_to_boolean(
                printtableheadline)
            files = []
            if not os.path.isfile(namemappingfile):
                with open(namemappingfile, "a", encoding="utf-8"):
                    pass
            if printtableheadline:
                GeneralUtilities.append_line_to_file(
                    namemappingfile, "Original filename;new filename;SHA2-hash of file")
            for file in GeneralUtilities.absolute_file_paths(inputfolder):
                if os.path.isfile(os.path.join(inputfolder, file)):
                    if obfuscate_all_files or self.__extension_matches(file, obfuscate_file_extensions):
                        files.append(file)
            for file in files:
                hash_value = GeneralUtilities.get_sha256_of_file(file)
                extension = Path(file).suffix
                new_file_name_without_path = str(uuid.uuid4())[0:8] + extension
                new_file_name = os.path.join(
                    os.path.dirname(file), new_file_name_without_path)
                os.rename(file, new_file_name)
                GeneralUtilities.append_line_to_file(namemappingfile, os.path.basename(file) + ";" + new_file_name_without_path + ";" + hash_value)
        else:
            raise ValueError(f"Directory not found: '{inputfolder}'")

    @GeneralUtilities.check_arguments
    def __extension_matches(self, file: str, obfuscate_file_extensions) -> bool:
        for extension in obfuscate_file_extensions:
            if file.lower().endswith("."+extension.lower()):
                return True
        return False


    @GeneralUtilities.check_arguments
    def obfuscateFilesFolder(self, inputfolder: str, printtableheadline, namemappingfile: str, extensions: str) -> None:
        obfuscate_all_files = extensions == "*"
        if (obfuscate_all_files):
            obfuscate_file_extensions = None
        else:
            if "," in extensions:
                obfuscate_file_extensions = extensions.split(",")
            else:
                obfuscate_file_extensions = [extensions]
        newd = inputfolder+"_Obfuscated"
        shutil.copytree(inputfolder, newd)
        inputfolder = newd
        if (os.path.isdir(inputfolder)):
            for file in GeneralUtilities.absolute_file_paths(inputfolder):
                if obfuscate_all_files or self.__extension_matches(file, obfuscate_file_extensions):
                    self.changeHashOfProgram(file)
                    os.remove(file)
                    os.rename(file + ".modified", file)
            self.filenameObfuscator(inputfolder, printtableheadline, namemappingfile, extensions)
        else:
            raise ValueError(f"Directory not found: '{inputfolder}'")

    @GeneralUtilities.check_arguments
    def get_services_from_yaml_file(self, yaml_file: str) -> list[str]:
        with open(yaml_file, encoding="utf-8") as stream:
            loaded = yaml.safe_load(stream)
            services = loaded["services"]
            result = list(services.keys())
            return result

    @GeneralUtilities.check_arguments
    def kill_docker_container(self, container_name: str) -> None:
        self.run_program("docker", f"container rm -f {container_name}")

    @GeneralUtilities.check_arguments
    def get_latest_apt_package_version_in_debian(self, image: str,package:str) -> str:
        #docker run --rm -it debian bash -c "apt update && apt list -a tor"
        image_address, image_tag = ScriptCollectionCore.split_image_address_and_tag(image)
        self.docker_pull(image_address, image_tag)
        output=self.run_with_epew("docker", f"run --rm -it {image} bash -c \"apt --color=false update && apt --color=false list -a {package}\"",os.getcwd(),encode_argument_in_base64=True)
        stdout=output[1]
        version_lines=[line.strip() for line in GeneralUtilities.string_to_lines(stdout) if GeneralUtilities.string_has_nonwhitespace_content(line) and line.startswith(package+"/")]
        GeneralUtilities.assert_condition(0<len(version_lines), f"No version found for package '{package}' in image '{image}'.")
        versions = [version_line.split(" ")[1] for version_line in version_lines]
        def my_comparer(a, b) -> int:
            # return:
            #  -1 → a < b
            #   0 → a = b
            #   1 → a > b
            # dpkg --compare-versions <a> lt <b>  → exit 0 if a < b
            def dpkg_compare(op: str) -> bool:
                result = self.run_program_argsasarray("docker", [ "run", "--rm",image, "dpkg", "--compare-versions", a, op, b],throw_exception_if_exitcode_is_not_zero=False)
                GeneralUtilities.assert_condition(result[1]==GeneralUtilities.empty_string)
                GeneralUtilities.assert_condition(result[2]==GeneralUtilities.empty_string)
                return result[0] == 0

            if dpkg_compare("lt"): # a < b
                return -1
            elif dpkg_compare("gt"): # a > b
                return 1
            else:
                return 0
        sorted_versions = sorted(versions, key=cmp_to_key(my_comparer))
        return sorted_versions[-1]

    @GeneralUtilities.check_arguments
    def get_latest_apk_package_version_in_alpine(self, image: str, package: str) -> str:
        # docker run --rm <image> sh -c "apk update && apk policy <package>"
        # "apk policy" prints one block per package: a headline "<package> policy:", then for each available version
        # a line "<version>:" followed by the repositories which provide that version.
        image_address, image_tag = ScriptCollectionCore.split_image_address_and_tag(image)
        self.docker_pull(image_address, image_tag)
        output = self.run_with_epew("docker", f"run --rm {image} sh -c \"apk update && apk policy {package}\"", os.getcwd(), encode_argument_in_base64=True)
        stdout = output[1]
        lines = GeneralUtilities.string_to_lines(stdout)
        headline = f"{package} policy:"
        GeneralUtilities.assert_condition(headline in lines, f"No policy for package '{package}' found in image '{image}'.")
        # After the headline of the package each available version is one line "<version>:" followed by one line per
        # repository which provides that version. Only the version-lines end with a colon and contain no whitespace.
        lines_of_package = lines[lines.index(headline)+1:]
        version_matches = [re.fullmatch(r"(\S+):", line) for line in lines_of_package]
        versions = [version_match.group(1) for version_match in version_matches if version_match is not None]
        GeneralUtilities.assert_condition(0 < len(versions), f"No version found for package '{package}' in image '{image}'.")

        def my_comparer(a: str, b: str) -> int:
            # return:
            #  -1 → a < b
            #   0 → a = b
            #   1 → a > b
            # apk version -t <a> <b>  → prints the relation of a to b as "<", "=" or ">"
            result = self.run_program_argsasarray("docker", ["run", "--rm", image, "apk", "version", "-t", a, b])
            relation = result[1].strip()
            if relation == "<":
                return -1
            elif relation == ">":
                return 1
            elif relation == "=":
                return 0
            else:
                raise ValueError(f"Unexpected output of \"apk version -t {a} {b}\": \"{relation}\"")

        sorted_versions = sorted(versions, key=cmp_to_key(my_comparer))
        return sorted_versions[-1]

    @GeneralUtilities.check_arguments
    def run_testcases_for_python_project(self, repository_folder: str):
        self.assert_is_git_repository(repository_folder)
        self.run_program("coverage", "run -m pytest", repository_folder)
        self.run_program("coverage", "xml", repository_folder)
        GeneralUtilities.ensure_directory_exists(os.path.join(repository_folder, "Other/TestCoverage"))
        coveragefile = os.path.join(repository_folder, "Other/TestCoverage/TestCoverage.xml")
        GeneralUtilities.ensure_file_does_not_exist(coveragefile)
        os.rename(os.path.join(repository_folder, "coverage.xml"), coveragefile)

    @GeneralUtilities.check_arguments
    def get_file_permission(self, file: str) -> str:
        """This function returns a usual octet-triple, for example "700"."""
        ls_output: str = self.run_ls_for_folder(file)
        return self.__get_file_permission_helper(ls_output)

    @GeneralUtilities.check_arguments
    def __get_file_permission_helper(self, permissions: str) -> str:
        # The first character of the output of "ls -ld" is the file-type, so the permission-triples start at index 1.
        return str(self.__to_octet(permissions[1:4])) + str(self.__to_octet(permissions[4:7]))+str(self.__to_octet(permissions[7:10]))

    @GeneralUtilities.check_arguments
    def __to_octet(self, string: str) -> int:
        return int(self.__to_octet_helper(string[0]) + self.__to_octet_helper(string[1])+self.__to_octet_helper(string[2]), 2)

    @GeneralUtilities.check_arguments
    def __to_octet_helper(self, string: str) -> str:
        if (string == "-"):
            return "0"
        else:
            return "1"

    @GeneralUtilities.check_arguments
    def get_file_owner(self, file: str) -> str:
        """This function returns the user and the group in the format "user:group"."""
        ls_output: str = self.run_ls_for_folder(file)
        return self.__get_file_owner_helper(ls_output)

    @GeneralUtilities.check_arguments
    def __get_file_owner_helper(self, ls_output: str) -> str:
        parts = ls_output.split()
        return f"{parts[2]}:{parts[3]}"

    @GeneralUtilities.check_arguments
    def get_file_owner_and_file_permission(self, file: str) -> str:
        ls_output: str = self.run_ls_for_folder(file)
        return [self.__get_file_owner_helper(ls_output), self.__get_file_permission_helper(ls_output)]

    @GeneralUtilities.check_arguments
    def run_ls_for_folder(self, file_or_folder: str) -> str:
        file_or_folder = file_or_folder.replace("\\", "/")
        GeneralUtilities.assert_condition(os.path.isfile(file_or_folder) or os.path.isdir(file_or_folder), f"Can not execute 'ls -ld' because '{file_or_folder}' does not exist.")
        ls_result = self.run_program_argsasarray("ls", ["-ld", file_or_folder])
        GeneralUtilities.assert_condition(ls_result[0] == 0, f"'ls -ld {file_or_folder}' resulted in exitcode {str(ls_result[0])}. StdErr: {ls_result[2]}")
        GeneralUtilities.assert_condition(not GeneralUtilities.string_is_none_or_whitespace(ls_result[1]), f"'ls -ld' of '{file_or_folder}' had an empty output. StdErr: '{ls_result[2]}'")
        output = ls_result[1]
        result = output.replace("\n", GeneralUtilities.empty_string)
        result = ' '.join(result.split())   # reduce multiple whitespaces to one
        return result

    @GeneralUtilities.check_arguments
    def run_ls_for_folder_content(self, file_or_folder: str) -> list[str]:
        file_or_folder = file_or_folder.replace("\\", "/")
        GeneralUtilities.assert_condition(os.path.isfile(file_or_folder) or os.path.isdir(file_or_folder), f"Can not execute 'ls -la' because '{file_or_folder}' does not exist.")
        ls_result = self.run_program_argsasarray("ls", ["-la", file_or_folder])
        GeneralUtilities.assert_condition(ls_result[0] == 0, f"'ls -la {file_or_folder}' resulted in exitcode {str(ls_result[0])}. StdErr: {ls_result[2]}")
        GeneralUtilities.assert_condition(not GeneralUtilities.string_is_none_or_whitespace(ls_result[1]), f"'ls -la' of '{file_or_folder}' had an empty output. StdErr: '{ls_result[2]}'")
        output = ls_result[1]
        result = output.split("\n")[3:]  # skip the lines with "Total", "." and ".."
        result = [' '.join(line.split()) for line in result]  # reduce multiple whitespaces to one
        return result

    @GeneralUtilities.check_arguments
    def set_permission(self, file_or_folder: str, permissions: str, recursive: bool = False) -> None:
        """This function expects a usual octet-triple, for example "700"."""
        args = []
        if recursive:
            args.append("--recursive")
        args.append(permissions)
        args.append(file_or_folder)
        self.run_program_argsasarray("chmod", args)

    @GeneralUtilities.check_arguments
    def set_owner(self, file_or_folder: str, owner: str, recursive: bool = False, follow_symlinks: bool = False) -> None:
        """This function expects the user and the group in the format "user:group"."""
        args = []
        if recursive:
            args.append("--recursive")
        if not follow_symlinks:
            args.append("--no-dereference")
        args.append(owner)
        args.append(file_or_folder)
        self.run_program_argsasarray("chown", args)

    # <run programs>

    @GeneralUtilities.check_arguments
    def __run_program_argsasarray_async_helper(self, program: str, arguments_as_array: list[str], working_directory: str, print_errors_as_information: bool, log_file: str, timeoutInSeconds: int, addLogOverhead: bool, title: str, log_namespace: str, arguments_for_log:  list[str], custom_argument: object, interactive: bool, env_vars: dict, stdin_input: str) -> Popen:
        popen: Popen = self.program_runner.run_program_argsasarray_async_helper(program, arguments_as_array, working_directory, custom_argument, interactive, env_vars, stdin_input)
        return popen

    @staticmethod
    def __enqueue_output(file: IO, queue: Queue):
        """Transfers the lines of "file" into "queue" as strings.
        "file" can be a binary-stream (e.g. ProgramRunnerPopen) or a text-stream (e.g. ProgramRunnerSudo).
        Lines of a binary-stream are decoded per line, which is safe because the linebreak-byte never occurs inside a multi-byte-character in UTF-8."""
        while True:
            line = file.readline()
            if len(line) == 0:  # b'' or '' means end of stream
                break
            if isinstance(line, bytes):
                line = GeneralUtilities.decode_program_output(line)
            queue.put(line)
        file.close()

    @staticmethod
    def __dequeue_lines(queue: Queue) -> list[str]:
        """Removes all lines which are currently available in "queue" and returns them without their line-breaks.
        Lines without content are discarded."""
        lines: list[str] = []
        while not queue.empty():
            line: str = queue.get_nowait()
            line = line.replace("\r", GeneralUtilities.empty_string).replace("\n", GeneralUtilities.empty_string)
            if GeneralUtilities.string_has_content(line):
                lines.append(line)
        return lines

    @staticmethod
    def __process_stdout_lines(queue: Queue, stdout_result: list[str], print_live_output: bool, log: SCLog) -> None:
        for out_line in ScriptCollectionCore.__dequeue_lines(queue):
            stdout_result.append(out_line)
            if print_live_output:
                loglevel = LogLevel.Information
                if out_line.startswith("Debug: "):
                    loglevel = LogLevel.Debug
                    out_line = out_line[len("Debug: "):]
                if out_line.startswith("Diagnostic: "):
                    loglevel = LogLevel.Diagnostic
                    out_line = out_line[len("Diagnostic: "):]
                log.log(out_line, loglevel)

    @staticmethod
    def __process_stderr_lines(queue: Queue, stderr_result: list[str], print_live_output: bool, print_errors_as_information: bool, log: SCLog) -> None:
        for err_line in ScriptCollectionCore.__dequeue_lines(queue):
            stderr_result.append(err_line)
            if print_live_output:
                loglevel = LogLevel.Error
                if err_line.startswith("Warning: "):
                    loglevel = LogLevel.Warning
                    err_line = err_line[len("Warning: "):]
                if print_errors_as_information:  # "errors" in "print_errors_as_information" means: all what is written to std-err
                    loglevel = LogLevel.Information
                log.log(err_line, loglevel)

    @staticmethod
    def __reading_is_finished(readers: list, q_stdout: Queue, q_stderr: Queue, process_end_time: float) -> bool:
        """Decides whether all output of an already terminated process was read.
        Checking the queues alone is not sufficient: a queue can be empty although the according reader-thread did
        not transfer the content of its pipe into the queue yet, which would silently discard the whole output of
        short-running processes. Therefore the state of the reader-threads is checked first."""
        readers_are_finished: bool = all(reader.done() for reader in readers)
        if not readers_are_finished and (time.monotonic() - process_end_time) < ScriptCollectionCore.__pipe_drain_grace_period_in_seconds:
            return False
        return q_stdout.empty() and q_stderr.empty()

    @staticmethod
    def __read_popen_pipes(p: Popen, print_live_output: bool, print_errors_as_information: bool, log: SCLog, timeoutInSeconds: int = None) -> tuple[list[str], list[str]]:
        p_id = p.pid
        # "timeoutInSeconds" is the maximal total runtime of the process. None or a non-positive value means "no timeout".
        # Without this the loop below would wait forever for a process which never terminates (e.g. a hanging child-process).
        timeout_enabled: bool = timeoutInSeconds is not None and 0 < timeoutInSeconds
        start_time: float = time.monotonic()
        timed_out: bool = False
        process_end_time: float = None  # the moment the process terminated; None as long as it is still running.
        with ThreadPoolExecutor(2) as pool:
            q_stdout = Queue()
            q_stderr = Queue()

            readers: list = [
                pool.submit(ScriptCollectionCore.__enqueue_output, p.stdout, q_stdout),
                pool.submit(ScriptCollectionCore.__enqueue_output, p.stderr, q_stderr),
            ]

            stdout_result: list[str] = []
            stderr_result: list[str] = []

            while True:
                ScriptCollectionCore.__process_stdout_lines(q_stdout, stdout_result, print_live_output, log)
                ScriptCollectionCore.__process_stderr_lines(q_stderr, stderr_result, print_live_output, print_errors_as_information, log)

                if process_end_time is None and p.poll() is not None:
                    process_end_time = time.monotonic()

                if process_end_time is not None and ScriptCollectionCore.__reading_is_finished(readers, q_stdout, q_stderr, process_end_time):
                    break

                if timeout_enabled and timeoutInSeconds < (time.monotonic() - start_time):
                    timed_out = True
                    p.kill()  # the process exceeded its timeout; kill it so the reader-threads get EOF and this loop ends.
                    break

                time.sleep(0.01)  # this is the poll-interval; without it the loop would consume a whole cpu-core

            # The reader-threads can have enqueued further lines between the last processing above and the end of the
            # loop. Without processing them here this output would be lost.
            ScriptCollectionCore.__process_stdout_lines(q_stdout, stdout_result, print_live_output, log)
            ScriptCollectionCore.__process_stderr_lines(q_stderr, stderr_result, print_live_output, print_errors_as_information, log)

        # Leaving the with-block waits until both reader-threads are terminated, so their result is final here.
        if timed_out:
            raise TimeoutError(f"The process with process-id {p_id} did not finish within the configured timeout of {timeoutInSeconds} second(s) and was killed.")
        ScriptCollectionCore.__raise_if_reading_failed(readers, p_id)
        return (stdout_result, stderr_result)

    @staticmethod
    def __raise_if_reading_failed(readers: list, p_id: int) -> None:
        """Raises the error of a reader-thread which failed.
        Without this check such an error (for example a program-runner whose popen-object does not provide readable text-streams)
        would be swallowed by the thread-pool, so that the program-run would look like a successful run without any output."""
        for reader in readers:
            reader_error: BaseException = reader.exception()
            if reader_error is not None:
                raise ValueError(f"Reading the output of the process with process-id {p_id} failed.") from reader_error

    @GeneralUtilities.check_arguments
    def run_program_argsasarray(self, program: str, arguments_as_array: list[str] = [], working_directory: str = None, print_errors_as_information: bool = False, log_file: str = None, timeoutInSeconds: int = None, addLogOverhead: bool = False, title: str = None, log_namespace: str = "", arguments_for_log:  list[str] = None, throw_exception_if_exitcode_is_not_zero: bool = True, custom_argument: object = None, interactive: bool = False, print_live_output: bool = False, env_vars: dict = None, stdin_input: str = None) -> tuple[int, str, str, int]:
        """Runs a program synchronously and returns (exitcode, stdout, stderr, pid).
        Every element of arguments_as_array is passed to the program as exactly one argument; nothing is split at spaces.
        A relative working_directory is resolved against the current working-directory, None means the current working-directory
        (both only when the program is executed locally). A ValueError is raised if that folder does not exist.
        stdout and stderr are returned without empty lines and without the trailing linebreak of each line. If log_file is given,
        their lines are additionally appended to that file (first the stdout-lines, then the stderr-lines).
        arguments_for_log replaces the arguments in the log-output, which is meant to keep secrets which are passed as argument out of the log.
        If stdin_input is not None then it is written UTF-8-encoded to the standard-input of the program, which is closed afterwards. It is
        meant for secrets which must not be visible in the argument-list of the process (for example passwords), so it is never logged and it
        is not compared with the argument of mock-calls. It can not be combined with interactive.
        Failure-behavior: if throw_exception_if_exitcode_is_not_zero is set (default) a ValueError (containing stdout and stderr) is
        raised when the exitcode is not 0. A TimeoutError is raised if the program does not finish within timeoutInSeconds; the process
        is killed then.
        If mocking is enabled and a mock-call is defined for this program-call, the mocked result is returned and the program is not
        executed; if no matching mock-call is defined a LookupError is raised unless execute_program_really_if_no_mock_call_is_defined is set.
        The argument of a mock-call is compared with the elements of arguments_as_array joined by a whitespace.
        If call_program_runner_directly is set, the call is passed to the program-runner directly, without mocking, logging and
        exitcode-check."""
        if self.call_program_runner_directly:
            return self.program_runner.run_program_argsasarray(program, arguments_as_array, working_directory, custom_argument, interactive, env_vars, stdin_input)
        GeneralUtilities.assert_not_null(arguments_as_array,"arguments_as_array must not be null")
        return self.__run_program_argsasarray(program, arguments_as_array, ' '.join(arguments_as_array), working_directory, print_errors_as_information, log_file, timeoutInSeconds, addLogOverhead, title, log_namespace, arguments_for_log, throw_exception_if_exitcode_is_not_zero, custom_argument, interactive, print_live_output, env_vars, stdin_input)

    @GeneralUtilities.check_arguments
    def __run_program_argsasarray(self, program: str, arguments_as_array: list[str], arguments_for_mock_lookup: str, working_directory: str, print_errors_as_information: bool, log_file: str, timeoutInSeconds: int, addLogOverhead: bool, title: str, log_namespace: str, arguments_for_log: list[str], throw_exception_if_exitcode_is_not_zero: bool, custom_argument: object, interactive: bool, print_live_output: bool, env_vars: dict, stdin_input: str) -> tuple[int, str, str, int]:
        """Implements run_program_argsasarray. 'arguments_for_mock_lookup' is the argument-string which is compared with the argument of the
        defined mock-calls, so that every public function can define the representation of the arguments which mock-calls are matched against."""
        try:
            mock_loader_result = self.__try_load_mock(program, arguments_for_mock_lookup, working_directory)
            if mock_loader_result[0]:
                return mock_loader_result[1]
            
            if self.program_runner.will_be_executed_locally():
                working_directory = self.__adapt_workingdirectory(working_directory)

            if arguments_for_log is None or len(arguments_for_log)==0:
                arguments_for_log = arguments_as_array

            cmd = f'{GeneralUtilities.str_none_safe(working_directory)}>{program}'
            if 0 < len(arguments_for_log):
                arguments_for_log_as_string: str = ' '.join([f'"{argument_for_log}"' for argument_for_log in arguments_for_log])
                cmd = f'{cmd} {arguments_for_log_as_string}'

            if GeneralUtilities.string_is_none_or_whitespace(title):
                info_for_log = cmd
            else:
                info_for_log = title

            self.log.log(f"Run '{info_for_log}'.", LogLevel.Debug)

            exit_code: int = None
            stdout: str = GeneralUtilities.empty_string
            stderr: str = GeneralUtilities.empty_string
            pid: int = None

            with self.__run_program_argsasarray_async_helper(program, arguments_as_array, working_directory,  print_errors_as_information, log_file, timeoutInSeconds, addLogOverhead, title, log_namespace, arguments_for_log, custom_argument, interactive, env_vars, stdin_input) as process:

                if log_file is not None:
                    GeneralUtilities.ensure_file_exists(log_file)
                pid = process.pid

                outputs: tuple[list[str], list[str]] = ScriptCollectionCore.__read_popen_pipes(process, print_live_output, print_errors_as_information, self.log, timeoutInSeconds)

                for out_line_plain in outputs[0]:
                    if out_line_plain is not None:
                        out_line: str = None
                        if isinstance(out_line_plain, str):
                            out_line = out_line_plain
                        elif isinstance(out_line_plain, bytes):
                            out_line = GeneralUtilities.bytes_to_string(out_line_plain)
                        else:
                            raise ValueError(f"Unknown type of output: {str(type(out_line_plain))}")

                        if out_line is not None and GeneralUtilities.string_has_content(out_line):
                            if out_line.endswith("\n"):
                                out_line = out_line[:-1]
                            if 0 < len(stdout):
                                stdout = stdout+"\n"
                            stdout = stdout+out_line
                            if log_file is not None:
                                GeneralUtilities.append_line_to_file(log_file, out_line)

                for err_line_plain in outputs[1]:
                    if err_line_plain is not None:
                        err_line: str = None
                        if isinstance(err_line_plain, str):
                            err_line = err_line_plain
                        elif isinstance(err_line_plain, bytes):
                            err_line = GeneralUtilities.bytes_to_string(err_line_plain)
                        else:
                            raise ValueError(f"Unknown type of output: {str(type(err_line_plain))}")
                        if err_line is not None and GeneralUtilities.string_has_content(err_line):
                            if err_line.endswith("\n"):
                                err_line = err_line[:-1]
                            if 0 < len(stderr):
                                stderr = stderr+"\n"
                            stderr = stderr+err_line
                            if log_file is not None:
                                GeneralUtilities.append_line_to_file(log_file, err_line)

            exit_code = process.returncode
            GeneralUtilities.assert_condition(exit_code is not None, f"Exitcode of program-run of '{info_for_log}' is None.")

            result_message = f"Program '{info_for_log}' resulted in exitcode {exit_code}."

            self.log.log(result_message, LogLevel.Debug)

            if throw_exception_if_exitcode_is_not_zero and exit_code != 0:
                raise ValueError(f"{result_message} (StdOut: '{stdout}', StdErr: '{stderr}')")

            result = (exit_code, stdout, stderr, pid)
            return result
        except Exception as e:#pylint:disable=unused-variable, try-except-raise
            raise

    # Return-values program_runner: Exitcode, StdOut, StdErr, Pid
    @GeneralUtilities.check_arguments
    def run_program_with_retry(self, program: str, arguments:  str = "", working_directory: str = None,  print_errors_as_information: bool = False, log_file: str = None, timeoutInSeconds: int = None, addLogOverhead: bool = False, title: str = None, log_namespace: str = "", arguments_for_log:  str = None, throw_exception_if_exitcode_is_not_zero: bool = True, custom_argument: object = None, interactive: bool = False, print_live_output: bool = False, amount_of_attempts: int = 5, delay_in_seconds: int = 2, env_vars: dict = None) -> tuple[int, str, str, int]:
        return GeneralUtilities.retry_action(lambda: self.run_program(program, arguments, working_directory, print_errors_as_information, log_file, timeoutInSeconds, addLogOverhead, title, log_namespace,arguments_for_log, throw_exception_if_exitcode_is_not_zero, custom_argument, interactive, print_live_output, env_vars), amount_of_attempts, delay_in_seconds=delay_in_seconds)

    # Return-values program_runner: Exitcode, StdOut, StdErr, Pid
    @GeneralUtilities.check_arguments
    def run_program(self, program: str, arguments:  str = "", working_directory: str = None,  print_errors_as_information: bool = False, log_file: str = None, timeoutInSeconds: int = None, addLogOverhead: bool = False, title: str = None, log_namespace: str = "", arguments_for_log:  str = None, throw_exception_if_exitcode_is_not_zero: bool = True, custom_argument: object = None, interactive: bool = False, print_live_output: bool = False, env_vars: dict = None) -> tuple[int, str, str, int]:
        """Runs a program synchronously like run_program_argsasarray, the arguments are split into single arguments by GeneralUtilities.arguments_to_array.
        The argument of a mock-call is compared with 'arguments' exactly as it was passed to this function (for example including double-quotes)."""
        if self.call_program_runner_directly:
            return self.program_runner.run_program(program, arguments, working_directory, custom_argument, interactive, env_vars)
        return self.__run_program_argsasarray(program, GeneralUtilities.arguments_to_array(arguments), GeneralUtilities.str_none_safe(arguments), working_directory,  print_errors_as_information, log_file, timeoutInSeconds, addLogOverhead, title, log_namespace, GeneralUtilities.arguments_to_array(arguments_for_log), throw_exception_if_exitcode_is_not_zero, custom_argument, interactive, print_live_output, env_vars, None)

    @GeneralUtilities.check_arguments
    def path_is_allowed_within_base_folder(self, path: str, base_folder: str, excluded_folders: list[str]) -> bool:
        """Returns True if and only if 'path' is located within 'base_folder' (equal to 'base_folder' or a subpath of it)
        AND 'path' is NOT located within any of the 'excluded_folders' (neither equal to nor a subpath of any of them).
        Returns False if 'path' is outside 'base_folder', or if 'path' is equal to or located inside one of the
        'excluded_folders'.
        Path-resolution: a relative 'base_folder' is resolved against the current working-directory; a relative 'path' and
        relative entries of 'excluded_folders' are resolved against 'base_folder'."""
        resolved_base_folder = GeneralUtilities.resolve_relative_path(base_folder, os.getcwd())
        resolved_path = GeneralUtilities.resolve_relative_path(path, resolved_base_folder)
        # GeneralUtilities.resolve_relative_path only resolves symlinks (via Path.resolve()) for relative inputs; an
        # already-absolute input is returned unchanged. On macOS the system temp-folder lies under "/var", which
        # itself is a symlink to "/private/var" (Linux/Windows temp-folders normally have no such symlink-indirection).
        # Without canonicalizing all three values the same way here, an absolute base_folder/path (unresolved, still
        # containing "/var/...") could fail to share a prefix with a relative excluded_folder entry like ".git" (which
        # got symlink-resolved to "/private/var/..." further above), so the exclusion-check would silently never match.
        # Resolving symlinks consistently for all three values fixes this and is also the safer choice from a security
        # standpoint, since it prevents a symlink from being used to bypass the excluded-folders check.
        normalized_base_folder = os.path.normcase(os.path.normpath(os.path.realpath(resolved_base_folder)))
        normalized_path = os.path.normcase(os.path.normpath(os.path.realpath(resolved_path)))
        # 1. path must be equal to or located inside base_folder
        if not (normalized_path == normalized_base_folder or normalized_path.startswith(normalized_base_folder + os.sep)):
            return False
        # 2. path must not be equal to or located inside any excluded folder
        for excluded_folder in excluded_folders:
            resolved_excluded_folder = GeneralUtilities.resolve_relative_path(excluded_folder, resolved_base_folder)
            normalized_excluded_folder = os.path.normcase(os.path.normpath(os.path.realpath(resolved_excluded_folder)))
            if normalized_path == normalized_excluded_folder or normalized_path.startswith(normalized_excluded_folder + os.sep):
                return False
        # 3. path is inside base_folder and not inside any excluded folder
        return True

    @GeneralUtilities.check_arguments
    def run_command_in_folder(self, base_folder: str, command: str, arguments: str, actual_folder: str, excluded_folders: list[str] = None) -> int:
        """Runs the given command with the given arguments in base_folder, but only if actual_folder is allowed according to
        path_is_allowed_within_base_folder, i.e. actual_folder is equal to base_folder or a subfolder of it and is not located
        inside one of the excluded_folders. A relative base_folder is resolved against the current working-directory; a
        relative actual_folder and relative entries of excluded_folders are resolved against base_folder. actual_folder can be
        used in arguments by using the placeholder "{actual_folder}"."""
        if excluded_folders is None:
            excluded_folders = []
        resolved_base_folder = GeneralUtilities.resolve_relative_path(base_folder, os.getcwd())
        resolved_actual_folder = GeneralUtilities.resolve_relative_path(actual_folder, resolved_base_folder)
        if not self.path_is_allowed_within_base_folder(actual_folder, base_folder, excluded_folders):
            raise ValueError(f"The folder '{resolved_actual_folder}' is not allowed: it must be equal to or a subfolder of the base-folder '{resolved_base_folder}' and must not be located inside one of the excluded folders.")
        # The arguments are split before the placeholder is replaced, so that actual_folder always stays exactly one argument.
        # Otherwise an actual_folder which contains spaces could inject further arguments which were not checked.
        effective_arguments = [argument.replace(ScriptCollectionCore.run_command_in_folder_actual_folder_placeholder, resolved_actual_folder) for argument in GeneralUtilities.arguments_to_array(arguments)]
        result = self.run_program_argsasarray(command, effective_arguments, resolved_base_folder, print_live_output=True)
        return result[0]

    # Return-values program_runner: Exitcode, StdOut, StdErr, Pid
    @GeneralUtilities.check_arguments
    def run_program_argsasarray_with_retry(self, program: str, arguments_as_array: list[str] = [], working_directory: str = None,  print_errors_as_information: bool = False, log_file: str = None, timeoutInSeconds: int = None, addLogOverhead: bool = False, title: str = None, log_namespace: str = "", arguments_for_log:  list[str] = None, throw_exception_if_exitcode_is_not_zero: bool = True, custom_argument: object = None, interactive: bool = False, print_live_output: bool = False, amount_of_attempts: int = 5, delay_in_seconds: int = 2, env_vars: dict = None) -> tuple[int, str, str, int]:
        return GeneralUtilities.retry_action(lambda: self.run_program_argsasarray(program, arguments_as_array, working_directory, print_errors_as_information, log_file, timeoutInSeconds, addLogOverhead, title, log_namespace,arguments_for_log, throw_exception_if_exitcode_is_not_zero, custom_argument, interactive, print_live_output, env_vars), amount_of_attempts, delay_in_seconds=delay_in_seconds)


    # Return-values program_runner: Pid
    @GeneralUtilities.check_arguments
    def run_program_argsasarray_async(self, program: str, arguments_as_array: list[str] = [], working_directory: str = None,  print_errors_as_information: bool = False, log_file: str = None, timeoutInSeconds: int = None, addLogOverhead: bool = False, title: str = None, log_namespace: str = "", arguments_for_log:  list[str] = None, custom_argument: object = None, interactive: bool = False, env_vars: dict = None) -> int:
        """Starts a program asynchronously and returns its pid.
        The argument of a mock-call is compared with the elements of arguments_as_array joined by a whitespace."""
        if self.call_program_runner_directly:
            return self.program_runner.run_program_argsasarray_async(program, arguments_as_array, working_directory, custom_argument, interactive, env_vars)
        return self.__run_program_argsasarray_async(program, arguments_as_array, ' '.join(arguments_as_array), working_directory, custom_argument, interactive, env_vars)

    @GeneralUtilities.check_arguments
    def __run_program_argsasarray_async(self, program: str, arguments_as_array: list[str], arguments_for_mock_lookup: str, working_directory: str, custom_argument: object, interactive: bool, env_vars: dict) -> int:
        """Implements run_program_argsasarray_async. 'arguments_for_mock_lookup' is the argument-string which is compared with the argument of the defined mock-calls."""
        mock_loader_result = self.__try_load_mock(program, arguments_for_mock_lookup, working_directory)
        if mock_loader_result[0]:
            return mock_loader_result[1]
        # The program-runner is used directly here (and not the helper which the synchronous functions use), because a program which
        # is started asynchronously must not be connected to the pipes of this process: it is started to outlive this call.
        return self.program_runner.run_program_argsasarray_async(program, arguments_as_array, working_directory, custom_argument, interactive, env_vars)

    # Return-values program_runner: Pid
    @GeneralUtilities.check_arguments
    def run_program_async(self, program: str, arguments: str = "",  working_directory: str = None,print_errors_as_information: bool = False, log_file: str = None, timeoutInSeconds: int = None, addLogOverhead: bool = False, title: str = None, log_namespace: str = "", arguments_for_log:  list[str] = None, custom_argument: object = None, interactive: bool = False, env_vars: dict = None) -> int:
        if self.call_program_runner_directly:
            return self.program_runner.run_program_argsasarray_async(program, arguments, working_directory, custom_argument, interactive, env_vars)
        return self.__run_program_argsasarray_async(program, GeneralUtilities.arguments_to_array(arguments), GeneralUtilities.str_none_safe(arguments), working_directory, custom_argument, interactive, env_vars)

    @GeneralUtilities.check_arguments
    def __try_load_mock(self, program: str, arguments: str, working_directory: str) -> tuple[bool, tuple[int, str, str, int]]:
        if self.mock_program_calls:
            try:
                return [True, self.__get_mock_program_call(program, arguments, working_directory)]
            except LookupError:
                if not self.execute_program_really_if_no_mock_call_is_defined:
                    raise
        return [False, None]

    @GeneralUtilities.check_arguments
    def __adapt_workingdirectory(self, workingdirectory: str) -> str:
        result: str = None
        if workingdirectory is None:
            result = os.getcwd()
        else:
            if os.path.isabs(workingdirectory):
                result = workingdirectory
            else:
                result = GeneralUtilities.resolve_relative_path_from_current_working_directory(workingdirectory)
        if not os.path.isdir(result):
            raise ValueError(f"Working-directory '{workingdirectory}' does not exist.")
        return result

    @GeneralUtilities.check_arguments
    def verify_no_pending_mock_program_calls(self):
        if (len(self.__mocked_program_calls) > 0):
            raise AssertionError("The following mock-calls were not called:\n"+",\n    ".join([self.__format_mock_program_call(r) for r in self.__mocked_program_calls]))

    @GeneralUtilities.check_arguments
    def __format_mock_program_call(self, r) -> str:
        r: ScriptCollectionCore.__MockProgramCall = r
        return f"'{r.workingdirectory}>{r.program} {r.argument}' (" \
            f"exitcode: {GeneralUtilities.str_none_safe(str(r.exit_code))}, " \
            f"pid: {GeneralUtilities.str_none_safe(str(r.pid))}, "\
            f"stdout: {GeneralUtilities.str_none_safe(str(r.stdout))}, " \
            f"stderr: {GeneralUtilities.str_none_safe(str(r.stderr))})"

    @GeneralUtilities.check_arguments
    def register_mock_program_call(self, program: str, argument: str, workingdirectory: str, result_exit_code: int, result_stdout: str, result_stderr: str, result_pid: int, amount_of_expected_calls=1):
        "This function is for test-purposes only"
        for _ in itertools.repeat(None, amount_of_expected_calls):
            mock_call = ScriptCollectionCore.__MockProgramCall()
            mock_call.program = program
            mock_call.argument = argument
            mock_call.workingdirectory = workingdirectory
            mock_call.exit_code = result_exit_code
            mock_call.stdout = result_stdout
            mock_call.stderr = result_stderr
            mock_call.pid = result_pid
            self.__mocked_program_calls.append(mock_call)

    @GeneralUtilities.check_arguments
    def __get_mock_program_call(self, program: str, argument: str, workingdirectory: str):
        result: ScriptCollectionCore.__MockProgramCall = None
        for mock_call in self.__mocked_program_calls:
            if ((re.match(mock_call.program, program) is not None)
               and (re.match(mock_call.argument, argument) is not None)
               and (re.match(mock_call.workingdirectory, workingdirectory) is not None)):
                result = mock_call
                break
        if result is None:
            raise LookupError(f"Tried to execute mock-call '{workingdirectory}>{program} {argument}' but no mock-call was defined for that execution")
        else:
            self.__mocked_program_calls.remove(result)
            return (result.exit_code, result.stdout, result.stderr, result.pid)

    @GeneralUtilities.check_arguments
    class __MockProgramCall:
        program: str = None
        argument: str = None
        workingdirectory: str = None
        exit_code: int = None
        stdout: str = None
        stderr: str = None
        pid: int = None

    @GeneralUtilities.check_arguments
    def run_with_epew_with_retry(self, program: str, argument: str = "", working_directory: str = None, print_errors_as_information: bool = False, log_file: str = None, timeoutInSeconds: int = None, addLogOverhead: bool = False, title: str = None, log_namespace: str = "", arguments_for_log:  str =None, throw_exception_if_exitcode_is_not_zero: bool = True, custom_argument: object = None, interactive: bool = False,print_live_output:bool=False,encode_argument_in_base64:bool=False, amount_of_attempts: int = 3, delay_in_seconds: int = 2) -> tuple[int, str, str, int]:
        return GeneralUtilities.retry_action(lambda: self.run_with_epew(program, argument, working_directory, print_errors_as_information, log_file, timeoutInSeconds, addLogOverhead, title, log_namespace,arguments_for_log, throw_exception_if_exitcode_is_not_zero, custom_argument, interactive, print_live_output,encode_argument_in_base64), amount_of_attempts, delay_in_seconds=delay_in_seconds)

    @GeneralUtilities.check_arguments
    def run_with_epew(self, program: str, argument: str = "", working_directory: str = None, print_errors_as_information: bool = False, log_file: str = None, timeoutInSeconds: int = None, addLogOverhead: bool = False, title: str = None, log_namespace: str = "", arguments_for_log:  str =None, throw_exception_if_exitcode_is_not_zero: bool = True, custom_argument: object = None, interactive: bool = False,print_live_output:bool=False,encode_argument_in_base64:bool=False) -> tuple[int, str, str, int]:
        GeneralUtilities.assert_condition(GeneralUtilities.epew_is_available(), "Epew is not available.")
        epew_argument:list[str]=["-p",program]
        if working_directory is not None:
            # "-w" is only passed if a working-directory is given, because epew expects a value for this option and uses the current working-directory if it is omitted.
            epew_argument=epew_argument+["-w", working_directory]
        if encode_argument_in_base64:
            if arguments_for_log is None:
                argument_escaped=argument.replace("\"", "\\\"")
                arguments_for_log=epew_argument+["-a",f"\"{argument_escaped}\""]
            base64_string = base64.b64encode(argument.encode("utf-8")).decode("utf-8")
            epew_argument=epew_argument+["-a",base64_string,"-b"]
        else:
            epew_argument=epew_argument+["-a",argument]
            if arguments_for_log is None:
                arguments_for_log=epew_argument
        return self.run_program_argsasarray("epew", epew_argument, working_directory, print_errors_as_information, log_file, timeoutInSeconds, addLogOverhead, title, log_namespace, arguments_for_log, throw_exception_if_exitcode_is_not_zero, custom_argument, interactive,print_live_output=print_live_output)


    # </run programs>

    @GeneralUtilities.check_arguments
    def extract_archive_with_7z(self, unzip_program_file: str, zip_file: str, password: str, output_directory: str) -> None:
        password_set = not password is None
        file_name = Path(zip_file).name
        file_folder = os.path.dirname(zip_file)
        arguments = ["x"]
        arguments_for_log = ["x"]
        if password_set:
            arguments.append(f"-p{password}")
            arguments_for_log.append("-p***")
        arguments.append(f"-o{output_directory}")
        arguments.append(file_name)
        arguments_for_log.append(f"-o{output_directory}")
        arguments_for_log.append(file_name)
        return self.run_program_argsasarray(unzip_program_file, arguments, file_folder, arguments_for_log=arguments_for_log)

    @GeneralUtilities.check_arguments
    def get_internet_time(self) -> datetime:
        response = ntplib.NTPClient().request('pool.ntp.org')
        return datetime.fromtimestamp(response.tx_time)

    @GeneralUtilities.check_arguments
    def system_time_equals_internet_time(self, maximal_tolerance_difference: timedelta) -> bool:
        return abs(GeneralUtilities.get_now() - self.get_internet_time()) < maximal_tolerance_difference

    @GeneralUtilities.check_arguments
    def system_time_equals_internet_time_with_default_tolerance(self) -> bool:
        return self.system_time_equals_internet_time(self.__get_default_tolerance_for_system_time_equals_internet_time())

    @GeneralUtilities.check_arguments
    def check_system_time(self, maximal_tolerance_difference: timedelta):
        if not self.system_time_equals_internet_time(maximal_tolerance_difference):
            raise ValueError("System time may be wrong")

    @GeneralUtilities.check_arguments
    def check_system_time_with_default_tolerance(self) -> None:
        self.check_system_time(self.__get_default_tolerance_for_system_time_equals_internet_time())

    @GeneralUtilities.check_arguments
    def __get_default_tolerance_for_system_time_equals_internet_time(self) -> timedelta:
        return timedelta(hours=0, minutes=0, seconds=3)

    @GeneralUtilities.check_arguments
    def increment_version(self, input_version: str, increment_major: bool, increment_minor: bool, increment_patch: bool) -> str:
        """Increments a version in the format "major.minor.patch". Incrementing a part resets the less significant parts to 0;
        if several flags are set they are applied in the order major, minor, patch (so for example major and patch together
        turn "1.2.3" into "2.0.1"). Raises a ValueError if input_version does not consist of exactly three parts."""
        parts = input_version.split(".")
        GeneralUtilities.assert_condition(len(parts) == 3, f"Version '{input_version}' does not have the 'major.minor.patch'-pattern.")
        major = int(parts[0])
        minor = int(parts[1])
        patch = int(parts[2])
        if increment_major:
            major = major+1
            minor=0
            patch=0
        if increment_minor:
            minor = minor+1
            patch=0
        if increment_patch:
            patch = patch+1
        return f"{major}.{minor}.{patch}"

    @GeneralUtilities.check_arguments
    def is_major_branch(self, branch_name: str) -> bool:
        return (branch_name.startswith("major/")
            or branch_name.startswith("epic/"))

    @GeneralUtilities.check_arguments
    def is_minor_branch(self, branch_name: str) -> bool:
        return (branch_name.startswith("minor/")
            or branch_name.startswith("feature/"))

    @GeneralUtilities.check_arguments
    def is_fix_branch(self, branch_name: str) -> bool:
        return branch_name.startswith("fix/")

    @GeneralUtilities.check_arguments
    def is_other_branch(self, branch_name: str) -> bool:
        return branch_name.startswith("other/")

    @GeneralUtilities.check_arguments
    def get_semver_version(self, repository_folder: str) -> str:
        """
        Calculates the semantic version of the current state of the given repository.
        The result is based on the latest git-tag (which is expected to have the format "v<major>.<minor>.<patch>") and the name of the current branch:
        - If the repository does not have any commits or does not have any tags then the version "0.1.0" is returned.
        - If the current branch is "main", "master" or "stable" then the repository must not have uncommitted changes and the current commit must be tagged.
          In this case the version of the tag of the current commit is returned. Otherwise an exception will be thrown.
        - On all other branches the version of the latest tag is returned as long as the current commit is tagged and the repository does not have uncommitted changes.
          If the current commit is not tagged or the repository has uncommitted changes then the version of the latest tag will be incremented depending on the name of the current branch:
          - Branches with the prefix "major/" or "epic/" increase the major-version and reset the minor- and the patch-version to 0.
          - Branches with the prefix "minor/" or "feature/" increase the minor-version and reset the patch-version to 0.
          - Branches with the prefix "fix/" or "other/" increase the patch-version.
          - All other branches are not allowed. In this case an exception will be thrown.
        """
        self.assert_is_git_repository(repository_folder)
        if (self.git_repository_has_commits(repository_folder)):
            has_tags=self.git_repository_has_tags(repository_folder)
            if has_tags:
                repo_has_uncommitted_changes=self.git_repository_has_uncommitted_changes(repository_folder)
                current_commit_is_on_tag=self.get_current_git_commit_has_tag(repository_folder)
                current_branch_name:str=self.git_get_current_branch_name(repository_folder)
                latest_version_tag=self.get_latest_git_tag(repository_folder)
                current_version=latest_version_tag[1:]#remove "v"-prefix
                result = current_version
                if current_branch_name in ("main", "master", "stable"):
                    GeneralUtilities.assert_condition(not repo_has_uncommitted_changes, f"Repository '{repository_folder}' is on branch '{current_branch_name}' and has uncommitted changes. This is not allowed.")
                    GeneralUtilities.assert_condition(current_commit_is_on_tag, f"Repository '{repository_folder}' does not have a tag. This is not allowed.")
                else:
                    if not current_commit_is_on_tag or repo_has_uncommitted_changes:
                        GeneralUtilities.assert_condition(self.is_major_branch(current_branch_name) 
                            or self.is_minor_branch(current_branch_name) 
                            or self.is_fix_branch(current_branch_name) 
                            or self.is_other_branch(current_branch_name),
                            f"Repository '{repository_folder}' is on branch '{current_branch_name}' which is not a major-, minor-, fix- or other-branch. This is not allowed.")
                        if self.is_other_branch(current_branch_name) or self.is_fix_branch(current_branch_name):
                            result = self.increment_version(current_version, False, False, True)
                        elif self.is_minor_branch(current_branch_name):
                            incremented = self.increment_version(current_version, False, True, False)
                            parts = incremented.split(".")
                            result = f"{parts[0]}.{parts[1]}.0"
                        elif self.is_major_branch(current_branch_name):
                            incremented = self.increment_version(current_version, True, False, False)
                            major = incremented.split(".")[0]
                            result = f"{major}.0.0"
                        else:
                            raise ValueError(f"Repository '{repository_folder}' is on branch '{current_branch_name}' which is not a major-, minor-, fix- or other-branch. This is not allowed.")
            else:
                result = "0.1.0"
        else:
            result = "0.1.0"
        return result

    @GeneralUtilities.check_arguments
    def get_scriptcollection_repository_cache_folder(self, repository_folder: str) -> str:
        return os.path.join(repository_folder, ".ScriptCollection", "Cache")

    @GeneralUtilities.check_arguments
    def ensure_line_is_in_gitignore(self, repository_folder: str, line: str) -> None:
        """Ensures that "<repository>/.gitignore" exists and contains the given line. The line is appended if it is not contained yet."""
        gitignore_file = os.path.join(repository_folder, ".gitignore")
        if os.path.isfile(gitignore_file):
            existing_lines = GeneralUtilities.read_lines_from_file(gitignore_file)
        else:
            existing_lines = []
        if line not in existing_lines:
            GeneralUtilities.write_lines_to_file(gitignore_file, existing_lines+[line])

    @GeneralUtilities.check_arguments
    def check_python_ast(self, path: str) -> list[tuple[str, int, int, str]]:
        """
        Parses python-source-files with the ast-module to detect syntax-errors without executing them.
        'path' can be a single file (which is checked regardless of its file-extension) or a folder (in which case
        all "*.py"-files below it are checked recursively). Returns one (file, line, column, message)-tuple for every
        file that could not be parsed; an empty list means all checked files are syntactically valid. Raises a
        ValueError if 'path' neither exists as file nor as folder.
        """
        files_to_check: list[str] = []
        if os.path.isfile(path):
            files_to_check.append(path)
        elif os.path.isdir(path):
            for root, _, files in os.walk(path):
                for file in files:
                    if file.endswith(".py"):
                        files_to_check.append(os.path.join(root, file))
        else:
            raise ValueError(f"Path '{path}' does not exist as file or folder.")
        result: list[tuple[str, int, int, str]] = []
        for file in sorted(files_to_check):
            try:
                with open(file, "r", encoding="utf-8") as file_handle:
                    source = file_handle.read()
                ast.parse(source, filename=file)
            except SyntaxError as syntax_error:
                result.append((file, syntax_error.lineno or 0, syntax_error.offset or 0, syntax_error.msg or "Syntax-error"))
            except UnicodeDecodeError as decode_error:
                result.append((file, 0, 0, f"File could not be decoded as utf-8: {decode_error}"))
        return result

    @GeneralUtilities.check_arguments
    def get_real_git_folder(self,repository_folder:str) -> str:
        """Returns the folder which contains the git-data of the repository. This is "<repository>/.git" for a normal repository;
        for a submodule or a worktree (where ".git" is a file containing "gitdir: <path>") it is the folder this file points to
        (a relative path is resolved against repository_folder).
        Raises a ValueError if there is no ".git", if the ".git"-file has an unexpected format or if the folder it points to does not exist."""
        git_folder = os.path.join(repository_folder, ".git")
        if os.path.isfile(git_folder):
            with open(git_folder, "r", encoding="utf-8") as f:
                line = f.readline().strip()
            prefix = "gitdir:"
            if not line.startswith(prefix):
                raise ValueError(f"Invalid .git file: '{git_folder}'")
            git_dir = line[len(prefix):].strip()
            if not os.path.isabs(git_dir):
                git_dir = os.path.normpath(os.path.join(repository_folder, git_dir))
            if not os.path.isdir(git_dir):
                raise ValueError(f"Resolved git directory '{git_dir}' does not exist.")
            return git_dir
        elif os.path.isdir(git_folder):
            return git_folder
        else:
            raise ValueError(f"Folder '{repository_folder}' is not a git-repository (no .git-folder found).")

    @staticmethod
    @GeneralUtilities.check_arguments
    def is_patch_version(version_string: str) -> bool:
        return not version_string.endswith(".0")

    @GeneralUtilities.check_arguments
    def generate_certificate_authority(self, folder: str, name: str, subj_c: str, subj_st: str, subj_l: str, subj_o: str, subj_ou: str, days_until_expire: int = None) -> None:
        """Generates a self-signed CA-certificate using openssl (which must be available as command).
        The following files are written into folder (existing files are overwritten): "<name>.key" (unencrypted private key) and "<name>.crt".
        The CA-certificate contains basicConstraints (CA:TRUE) and keyUsage (keyCertSign, cRLSign), both critical, because strict
        verification (for example VERIFY_X509_STRICT which is used by Python 3.13 respectively urllib3 2.x) rejects CA-certificates without keyUsage.
        The private key is deliberately not encrypted, because sign_certificate uses it unattended; protect "<name>.key" by file-permissions instead.
        days_until_expire defaults to 1825 days."""
        if days_until_expire is None:
            days_until_expire = 1825
        GeneralUtilities.ensure_directory_exists(folder)
        self.__run_openssl(['req', '-new', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-days', str(days_until_expire), '-nodes', '-x509', '-subj', f'/C={subj_c}/ST={subj_st}/L={subj_l}/O={subj_o}/CN={name}/OU={subj_ou}', '-addext', 'basicConstraints=critical,CA:TRUE', '-addext', 'keyUsage=critical,keyCertSign,cRLSign', '-keyout', f'{name}.key', '-out', f'{name}.crt'], folder)

    @GeneralUtilities.check_arguments
    def generate_certificate(self, folder: str,  domain: str, filename: str, subj_c: str, subj_st: str, subj_l: str, subj_o: str, subj_ou: str, days_until_expire: int = None, password: str = None) -> None:
        """Generates a self-signed certificate for the given domain using openssl (which must be available as command).
        The following files are written into folder (existing files are overwritten): "<filename>.key" (unencrypted private key),
        "<filename>.unsigned.crt", "<filename>.selfsigned.pfx" (protected by the password), "<filename>.password" (the password in
        plain text) and "<filename>.san.conf" (configuration which can be used to create a sign-request for the same subject).
        The private key is an ECDSA-key using the curve P-256 (the same algorithm as in generate_certificate_authority). Therefore keyUsage
        does not contain keyEncipherment, which is only required for the key-exchange using RSA.
        If password is None a random password is generated. days_until_expire defaults to 397 days.
        Raises a ValueError if an openssl-call fails."""
        if days_until_expire is None:
            days_until_expire = 397
        if password is None:
            password = GeneralUtilities.generate_password()
        self.run_program_argsasarray("openssl", ['genpkey', '-algorithm', 'EC', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-out', f'{filename}.key'], folder)
        self.run_program_argsasarray("openssl", ['req', '-new', '-subj', f'/C={subj_c}/ST={subj_st}/L={subj_l}/O={subj_o}/CN={domain}/OU={subj_ou}', '-x509', '-key', f'{filename}.key', '-out', f'{filename}.unsigned.crt', '-days', f'{days_until_expire}'], folder)
        self.__run_openssl(['pkcs12', '-export', '-out', f'{filename}.selfsigned.pfx', '-password', f'pass:{password}', '-inkey', f'{filename}.key', '-in', f'{filename}.unsigned.crt'], folder)
        GeneralUtilities.write_text_to_file(os.path.join(folder, f"{filename}.password"), password)
        GeneralUtilities.write_text_to_file(os.path.join(folder, f"{filename}.san.conf"), f"""[ req ]
distinguished_name  = req_distinguished_name
req_extensions      = v3_req
default_md          = sha256
dirstring_type      = nombstr
prompt              = no

[ req_distinguished_name ]
countryName         = {subj_c}
stateOrProvinceName = {subj_st}
localityName        = {subj_l}
organizationName    = {subj_o}
organizationUnit    = {subj_ou}
commonName          = {domain}

[v3_req]
basicConstraints    = CA:FALSE
keyUsage            = critical, digitalSignature
extendedKeyUsage    = serverAuth
subjectAltName      = @subject_alt_name

[ subject_alt_name ]
DNS                 = {domain}
""")

    @GeneralUtilities.check_arguments
    def generate_certificate_sign_request(self, folder: str, domain: str, filename: str, subj_c: str, subj_st: str, subj_l: str, subj_o: str, subj_ou: str) -> None:
        self.run_program_argsasarray("openssl", ['req', '-new', '-subj', f'/C={subj_c}/ST={subj_st}/L={subj_l}/O={subj_o}/CN={domain}/OU={subj_ou}', '-key', f'{filename}.key', f'-out', f'{filename}.csr', f'-config', f'{filename}.san.conf'], folder)

    @GeneralUtilities.check_arguments
    def sign_certificate(self, folder: str, ca_folder: str, ca_name: str, domain: str, filename: str, days_until_expire: int = None) -> None:
        if days_until_expire is None:
            days_until_expire = 397
        ca = os.path.join(ca_folder, ca_name)
        password_file = os.path.join(folder, f"{filename}.password")
        password = GeneralUtilities.read_text_from_file(password_file)
        self.run_program_argsasarray("openssl", ['x509', '-req', '-in', f'{filename}.csr', '-CA', f'{ca}.crt', '-CAkey', f'{ca}.key', '-CAcreateserial', '-CAserial', f'{ca}.srl', '-out', f'{filename}.crt', '-days', str(days_until_expire),  '-sha256', '-extensions', 'v3_req', '-extfile', f'{filename}.san.conf'], folder)
        self.__run_openssl(['pkcs12', '-export', '-out', f'{filename}.pfx', f'-inkey', f'{filename}.key', '-in', f'{filename}.crt', '-password', f'pass:{password}'], folder)

    @GeneralUtilities.check_arguments
    def update_dependencies_of_python_in_requirementstxt_file(self, file: str, ignored_dependencies: list[str]):
        lines = GeneralUtilities.read_lines_from_file(file)
        new_lines = []
        for line in lines:
            if GeneralUtilities.string_has_content(line):
                new_lines.append(self.__get_updated_line_for_python_requirements(ignored_dependencies,line.strip()))
        GeneralUtilities.write_lines_to_file(file, new_lines)

    @GeneralUtilities.check_arguments
    def __get_updated_line_for_python_requirements(self, ignored_dependencies: list[str],line: str) -> str:
        if "==" in line or "<" in line:
            return line
        elif ">" in line:
            try:
                # line is something like "cyclonedx-bom>=2.0.2" and the function must return with the updated version
                # (something like "cyclonedx-bom>=2.11.0" for example)
                package = line.split(">")[0]
                if package in ignored_dependencies:
                    return line
                operator = ">=" if ">=" in line else ">"
                headers = {'Cache-Control': 'no-cache'}
                response = requests.get(f'https://pypi.org/pypi/{package}/json', timeout=5, headers=headers)
                latest_version = response.json()['info']['version']
                # TODO update only minor- and patch-version
                # TODO print info if there is a new major-version
                return package+operator+latest_version
            except:
                return line
        else:
            raise ValueError(f'Unexpected line in requirements-file: "{line}"')

    @GeneralUtilities.check_arguments
    def update_dependencies_of_python_in_setupcfg_file(self, setup_cfg_file: str, ignored_dependencies: list[str]):
        lines = GeneralUtilities.read_lines_from_file(setup_cfg_file)
        new_lines = []
        requirement_parsing_mode = False
        for line in lines:
            new_line = line
            if (requirement_parsing_mode):
                if ("<" in line or "=" in line or ">" in line):
                    updated_line = f"    {self.__get_updated_line_for_python_requirements(ignored_dependencies,line.strip())}"
                    new_line = updated_line
                else:
                    requirement_parsing_mode = False
            else:
                if line.startswith("install_requires ="):
                    requirement_parsing_mode = True
            new_lines.append(new_line)
        GeneralUtilities.write_lines_to_file(setup_cfg_file, new_lines)

    @GeneralUtilities.check_arguments
    def update_dependencies_of_dotnet_project(self, csproj_file: str,  ignored_dependencies: list[str]):
        folder = os.path.dirname(csproj_file)
        csproj_filename = os.path.basename(csproj_file)
        self.log.log(f"Check for updates in {csproj_filename}", LogLevel.Information)
        result = self.run_program_with_retry("dotnet", f"list {csproj_filename} package --outdated", folder, print_errors_as_information=True)
        for line in result[1].replace("\r", GeneralUtilities.empty_string).split("\n"):
            # Relevant output-lines are something like "    > NJsonSchema             10.7.0        10.7.0      10.9.0"
            if ">" in line:
                package_name = line.replace(">", GeneralUtilities.empty_string).strip().split(" ")[0]
                if not (package_name in ignored_dependencies):
                    self.log.log(f"Update package {package_name}...", LogLevel.Debug)
                    time.sleep(1.1)  # attempt to prevent rate-limit
                    self.run_program_with_retry("dotnet", f"add {csproj_filename} package {package_name}", folder, print_errors_as_information=True)

    @GeneralUtilities.check_arguments
    def create_deb_package(self, toolname: str, binary_folder: str, control_file_content: str, deb_output_folder: str, permission_of_executable_file_as_octet_triple: int) -> None:

        # prepare
        GeneralUtilities.ensure_directory_exists(deb_output_folder)
        temp_folder = os.path.join(GeneralUtilities.get_temp_folder(), str(uuid.uuid4()))
        GeneralUtilities.ensure_directory_exists(temp_folder)
        bin_folder = binary_folder
        tool_content_folder_name = toolname+"Content"

        # create folder
        GeneralUtilities.ensure_directory_exists(temp_folder)
        control_content_folder_name = "controlcontent"
        packagecontent_control_folder = os.path.join(temp_folder, control_content_folder_name)
        GeneralUtilities.ensure_directory_exists(packagecontent_control_folder)
        data_content_folder_name = "datacontent"
        packagecontent_data_folder = os.path.join(temp_folder, data_content_folder_name)
        GeneralUtilities.ensure_directory_exists(packagecontent_data_folder)
        entireresult_content_folder_name = "entireresultcontent"
        packagecontent_entireresult_folder = os.path.join(temp_folder, entireresult_content_folder_name)
        GeneralUtilities.ensure_directory_exists(packagecontent_entireresult_folder)

        # create "debian-binary"-file
        debianbinary_file = os.path.join(packagecontent_entireresult_folder, "debian-binary")
        GeneralUtilities.ensure_file_exists(debianbinary_file)
        GeneralUtilities.write_text_to_file(debianbinary_file, "2.0\n")

        # create control-content

        #  conffiles
        conffiles_file = os.path.join(packagecontent_control_folder, "conffiles")
        GeneralUtilities.ensure_file_exists(conffiles_file)

        #  postinst-script
        postinst_file = os.path.join(packagecontent_control_folder, "postinst")
        GeneralUtilities.ensure_file_exists(postinst_file)
        exe_file = f"/usr/bin/{tool_content_folder_name}/{toolname}"
        link_file = f"/usr/bin/{toolname.lower()}"
        permission = str(permission_of_executable_file_as_octet_triple)
        GeneralUtilities.write_text_to_file(postinst_file, f"""#!/bin/sh
ln -s {exe_file} {link_file}
chmod {permission} {exe_file}
chmod {permission} {link_file}
""")

        #  control
        control_file = os.path.join(packagecontent_control_folder, "control")
        GeneralUtilities.ensure_file_exists(control_file)
        GeneralUtilities.write_text_to_file(control_file, control_file_content)

        #  md5sums
        md5sums_file = os.path.join(packagecontent_control_folder, "md5sums")
        GeneralUtilities.ensure_file_exists(md5sums_file)

        # create data-content

        #  copy binaries
        usr_bin_folder = os.path.join(packagecontent_data_folder, "usr/bin")
        GeneralUtilities.ensure_directory_exists(usr_bin_folder)
        usr_bin_content_folder = os.path.join(usr_bin_folder, tool_content_folder_name)
        GeneralUtilities.copy_content_of_folder(bin_folder, usr_bin_content_folder)

        # create debfile
        deb_filename = f"{toolname}.deb"
        # remark: the content of the folders is passed to tar as "." and not as "*" because the programs are started without a shell, so a wildcard would not be expanded and would be treated as a literal filename
        self.run_program_argsasarray("tar", ["czf", f"../{entireresult_content_folder_name}/control.tar.gz", "."], packagecontent_control_folder)
        self.run_program_argsasarray("tar", ["czf", f"../{entireresult_content_folder_name}/data.tar.gz", "."], packagecontent_data_folder)
        self.run_program_argsasarray("ar", ["r", deb_filename, "debian-binary", "control.tar.gz", "data.tar.gz"], packagecontent_entireresult_folder)
        result_file = os.path.join(packagecontent_entireresult_folder, deb_filename)
        shutil.copy(result_file, os.path.join(deb_output_folder, deb_filename))

        # cleanup
        GeneralUtilities.ensure_directory_does_not_exist(temp_folder)

    @GeneralUtilities.check_arguments
    def update_year_in_copyright_tags(self, file: str) -> None:
        current_year = str(GeneralUtilities.get_now().year)
        lines = GeneralUtilities.read_lines_from_file(file)
        lines_result = []
        for line in lines:
            #the tag can be prefixed (for example "<ns0:copyright>") because in xml-files like nuspec-files the namespace can be declared with a prefix instead of being declared as default-namespace.
            if match := re.search("(.*<(?:[\\w.-]+:)?[Cc]opyright>.*)\\d\\d\\d\\d(.*<\\/(?:[\\w.-]+:)?[Cc]opyright>.*)", line):
                part1 = match.group(1)
                part2 = match.group(2)
                adapted = part1+current_year+part2
            else:
                adapted = line
            lines_result.append(adapted)
        GeneralUtilities.write_lines_to_file(file, lines_result)

    @GeneralUtilities.check_arguments
    def update_year_in_first_line_of_file(self, file: str) -> None:
        current_year = str(GeneralUtilities.get_now().year)
        lines = GeneralUtilities.read_lines_from_file(file)
        lines[0] = re.sub("\\d\\d\\d\\d", current_year, lines[0])
        GeneralUtilities.write_lines_to_file(file, lines)

    @GeneralUtilities.check_arguments
    def get_external_ip_address(self) -> str:
        information = self.get_externalnetworkinformation_as_json_string()
        parsed = json.loads(information)
        return parsed["IPAddress"]

    @GeneralUtilities.check_arguments
    def get_country_of_external_ip_address(self) -> str:
        information = self.get_externalnetworkinformation_as_json_string()
        parsed = json.loads(information)
        return parsed["Country"]

    @GeneralUtilities.check_arguments
    def get_externalnetworkinformation_as_json_string(self,clientinformation_link:str='https://clientinformation.anion327.de') -> str:
        headers = {'Cache-Control': 'no-cache'}
        response = requests.get(clientinformation_link,  timeout=5, headers=headers)
        network_information_as_json_string = GeneralUtilities.bytes_to_string(response.content)
        return network_information_as_json_string

    @GeneralUtilities.check_arguments
    def change_file_extensions(self, folder: str, from_extension: str, to_extension: str, recursive: bool, ignore_case: bool) -> None:
        extension_to_compare: str = None
        if ignore_case:
            extension_to_compare = from_extension.lower()
        else:
            extension_to_compare = from_extension
        for file in GeneralUtilities.get_direct_files_of_folder(folder):
            if (ignore_case and file.lower().endswith(f".{extension_to_compare}") or not ignore_case and file.endswith(f".{extension_to_compare}")):
                p = Path(file)
                p.rename(p.with_suffix('.'+to_extension))
        if recursive:
            for subfolder in GeneralUtilities.get_direct_folders_of_folder(folder):
                self.change_file_extensions(subfolder, from_extension, to_extension, recursive, ignore_case)

    @GeneralUtilities.check_arguments
    def __add_chapter(self, main_reference_file, reference_content_folder, number: int, chaptertitle: str, content: str = None):
        if content is None:
            content = "TXDX add content here"
        filename = str(number).zfill(2)+"_"+chaptertitle.replace(' ', '-')
        file = f"{reference_content_folder}/{filename}.md"
        full_title = f"{number}. {chaptertitle}"

        GeneralUtilities.append_line_to_file(main_reference_file, f"- [{full_title}](./{filename}.md)")

        GeneralUtilities.ensure_file_exists(file)
        GeneralUtilities.write_text_to_file(file, f"""# {full_title}

{content}
""".replace("XDX", "ODO"))

    @GeneralUtilities.check_arguments
    def generate_arc42_reference_template(self, repository: str, productname: str = None, subfolder: str = None):
        if productname is None:
            productname = os.path.basename(repository)
        if subfolder is None:
            subfolder = "Other/Reference"
        reference_root_folder = f"{repository}/{subfolder}"
        reference_content_folder = reference_root_folder + "/Technical"
        if os.path.isdir(reference_root_folder):
            raise ValueError(f"The folder '{reference_root_folder}' does already exist.")
        GeneralUtilities.ensure_directory_exists(reference_root_folder)
        GeneralUtilities.ensure_directory_exists(reference_content_folder)
        main_reference_file = f"{reference_root_folder}/Reference.md"
        GeneralUtilities.ensure_file_exists(main_reference_file)
        GeneralUtilities.write_text_to_file(main_reference_file, f"""# {productname}

TXDX add minimal service-description here.

## Technical documentation

""".replace("XDX", "ODO"))
        self.__add_chapter(main_reference_file, reference_content_folder, 1, 'Introduction and Goals', """## Overview

TXDX

## Quality goals

TXDX

## Stakeholder

| Name | How to contact | Reason |
| ---- | -------------- | ------ |""")
        self.__add_chapter(main_reference_file, reference_content_folder, 2, 'Constraints', """## Technical constraints

| Constraint-identifier | Constraint | Reason |
| --------------------- | ---------- | ------ |

## Organizational constraints

| Constraint-identifier | Constraint | Reason |
| --------------------- | ---------- | ------ |""")
        self.__add_chapter(main_reference_file, reference_content_folder, 3, 'Context and Scope', """## Context

TXDX

## Scope

TXDX""")
        self.__add_chapter(main_reference_file, reference_content_folder, 4, 'Solution Strategy', """TXDX""")
        self.__add_chapter(main_reference_file, reference_content_folder, 5, 'Building Block View', """TXDX""")
        self.__add_chapter(main_reference_file, reference_content_folder, 6, 'Runtime View', """TXDX""")
        self.__add_chapter(main_reference_file, reference_content_folder, 7, 'Deployment View', """## Infrastructure-overview

TXDX

## Infrastructure-requirements

TXDX

## Deployment-processes

TXDX""")
        self.__add_chapter(main_reference_file, reference_content_folder, 8, 'Crosscutting Concepts', """TXDX""")
        self.__add_chapter(main_reference_file, reference_content_folder, 9, 'Architectural Decisions', """## Decision-board

| Decision-identifier | Date | Decision | Reason and notes |
| ------------------- | ---- | -------- | ---------------- |""")  # empty because there are no decisions yet
        self.__add_chapter(main_reference_file, reference_content_folder, 10, 'Quality Requirements', """TXDX""")
        self.__add_chapter(main_reference_file, reference_content_folder, 11, 'Risks and Technical Debt', """## Risks

Currently there are no known risks.

## Technical debts

Currently there are no technical debts.""")
        self.__add_chapter(main_reference_file, reference_content_folder, 12, 'Glossary', """## Terms

| Term | Meaning |
| ---- | ------- |

## Abbreviations

| Abbreviation | Meaning |
| ------------ | ------- |""")

        GeneralUtilities.append_lines_to_file(main_reference_file, """
## Responsibilities

| Responsibility  | Name and contact-information |
| --------------- | ---------------------------- |
| Product-owner   | TXDX                         |
| Product-manager | TXDX                         |
| Support         | TXDX                         |

## License & Pricing

TXDX

## External resources

- [Repository](TXDX)
- [Productive-System](TXDX)
- [QualityCheck-system](TXDX)""".replace("XDX", "ODO").split("\n"))

    @GeneralUtilities.check_arguments
    def run_with_timeout(self, method, timeout_in_seconds: float) -> bool:
        # Returns true if the method was terminated due to a timeout
        # Returns false if the method terminates in the given time
        p = multiprocessing.Process(target=method)
        p.start()
        p.join(timeout_in_seconds)
        if p.is_alive():
            p.kill()
            p.join()
            return True
        else:
            return False

    @GeneralUtilities.check_arguments
    def ensure_local_docker_network_exists(self, network_name: str) -> None:
        if not self.local_docker_network_exists(network_name):
            self.create_local_docker_network(network_name)

    @GeneralUtilities.check_arguments
    def ensure_local_docker_network_does_not_exist(self, network_name: str) -> None:
        if self.local_docker_network_exists(network_name):
            self.remove_local_docker_network(network_name)

    @GeneralUtilities.check_arguments
    def local_docker_network_exists(self, network_name: str) -> bool:
        return network_name in self.get_all_local_existing_docker_networks()

    @GeneralUtilities.check_arguments
    def get_all_local_existing_docker_networks(self) -> list[str]:
        program_call_result = self.run_program("docker", "network list")
        std_out = program_call_result[1]
        std_out_lines = std_out.split("\n")[1:]
        result: list[str] = []
        for std_out_line in std_out_lines:
            normalized_line = ';'.join(std_out_line.split())
            parts = normalized_line.split(";")
            result.append(parts[1])
        return result

    @GeneralUtilities.check_arguments
    def remove_local_docker_network(self, network_name: str) -> None:
        self.run_program("docker", f"network remove {network_name}")

    @GeneralUtilities.check_arguments
    def create_local_docker_network(self, network_name: str) -> None:
        self.run_program("docker", f"network create {network_name}")

    @GeneralUtilities.check_arguments
    def format_json_file(self, file: str, indentation: int = 2) -> None:
        """Reformats the given json-file with the given indentation. The order of the properties is kept
        because in json-files which are used as configuration the order is usually chosen intentionally."""
        encoding = "utf-8"
        content = json.loads(GeneralUtilities.read_text_from_file(file, encoding))
        formatted_content = json.dumps(content, indent=indentation, sort_keys=False, ensure_ascii=False)
        GeneralUtilities.write_text_to_file(file, formatted_content.rstrip("\n") + "\n", encoding)
        self.normalize_invisible_characters(file)

    @GeneralUtilities.check_arguments
    def format_xml_file(self, file: str,add_xml_declaration:bool=True) -> None:
        encoding = "utf-8"
        element = ET.XML(GeneralUtilities.read_text_from_file(file, encoding))
        def trim_texts(elem: ET.Element):
            if elem.text:
                elem.text = elem.text.strip()
            if elem.tail:
                elem.tail = elem.tail.strip()
            for child in elem:
                trim_texts(child)
        trim_texts(element)
        ET.indent(element)
        content = self.__serialize_xml_element(element, add_xml_declaration)
        GeneralUtilities.write_text_to_file(file, content.rstrip("\n") + "\n", encoding)
        self.normalize_invisible_characters(file)

    @GeneralUtilities.check_arguments
    def __serialize_xml_element(self, element: ET.Element, add_xml_declaration: bool) -> str:
        if not element.tag.startswith("{"):
            return ET.tostring(element, xml_declaration=add_xml_declaration, encoding="unicode")
        #keep the namespace of the root-element as default-namespace. without this the whole document would be rewritten with a
        #generated prefix (for example "<ns0:package xmlns:ns0=...>" instead of "<package xmlns=...>"), which is semantically
        #equivalent but unusual and therefore an unnecessary risk for tools which process the formatted file.
        #the "default_namespace"-argument of "tostring" can not be used for this because it rejects documents which contain
        #attributes without a namespace (which is the usual case, for example in nuspec-files), so the namespace is registered
        #as default-namespace instead. that registration is global, therefore the previous state gets restored afterwards.
        namespace = element.tag[1:element.tag.index("}")]
        namespace_map: dict = getattr(ET, "_namespace_map", None)
        previous_prefix = namespace_map.get(namespace) if namespace_map is not None else None
        ET.register_namespace(GeneralUtilities.empty_string, namespace)
        try:
            return ET.tostring(element, xml_declaration=add_xml_declaration, encoding="unicode")
        finally:
            if namespace_map is not None:
                if previous_prefix is None:
                    namespace_map.pop(namespace, None)
                else:
                    namespace_map[namespace] = previous_prefix

    @GeneralUtilities.check_arguments
    def format_html_file(self, file: str, add_html_declaration: bool = False) -> None:
        encoding = "utf-8"
        content = GeneralUtilities.read_text_from_file(file, encoding)
        content=self.format_html_content(content, add_html_declaration)
        GeneralUtilities.write_text_to_file(file, content, encoding)
        self.normalize_invisible_characters(file)

    @GeneralUtilities.check_arguments
    def format_markdown_file(self, file: str) -> None:
        """Formats the given markdown-file as described in format_markdown_content. The line-endings are normalized to LF."""
        encoding = "utf-8"
        content = GeneralUtilities.read_text_from_file(file, encoding)
        GeneralUtilities.write_text_to_file(file, self.__format_markdown_content(content, f"{file}: "), encoding)
        self.normalize_invisible_characters(file)

    @GeneralUtilities.check_arguments
    def format_markdown_content(self, content: str) -> str:
        """Formats the given markdown-content as described in MarkdownFormatter.format and logs the warnings about it."""
        return self.__format_markdown_content(content, "")

    @GeneralUtilities.check_arguments
    def __format_markdown_content(self, content: str, message_prefix: str) -> str:
        result, warnings = MarkdownFormatter().format(content)
        for warning in warnings:
            self.log.log(message_prefix + warning, LogLevel.Warning)
        return result

    @GeneralUtilities.check_arguments
    def format_csv_file(self, file: str, delimiter: str, ignore_comments: bool) -> None:
        """Formats the given utf8-encoded csv-file as described in CSVFormatter.format."""
        encoding = "utf-8"
        # Decodes strictly, because otherwise characters of a file with another encoding would get lost silently.
        content = GeneralUtilities.read_binary_from_file(file).decode(encoding)
        GeneralUtilities.write_text_to_file(file, self.format_csv_content(content, delimiter, ignore_comments), encoding)

    @GeneralUtilities.check_arguments
    def format_csv_content(self, content: str, delimiter: str, ignore_comments: bool) -> str:
        """Formats the given csv-content as described in CSVFormatter.format."""
        return CSVFormatter(delimiter, ignore_comments).format(content)

    @GeneralUtilities.check_arguments
    def normalize_invisible_characters(self, file: str) -> None:
        # Normalizes all physical line-endings of the given file to LF (replaces CRLF and lone CR by LF) and removes
        # a utf8-byte-order-mark at the begin of the file.
        # Operates on the raw bytes so no character-encoding is assumed and only the line-ending-bytes and the
        # byte-order-mark are touched; the file is only rewritten when its content actually changes.
        content = GeneralUtilities.read_binary_from_file(file)
        normalized_content = content
        # Utf8 has no byte-order which could be marked, so the mark carries no information. But it is part of the
        # content of the file for everything which does not know it, which is why it breaks tools which expect the
        # file to start with its actual content (a shebang-line, an xml-declaration or the name of a column of a
        # csv-file, for example).
        if normalized_content.startswith(ScriptCollectionCore.__utf8_byte_order_mark):
            normalized_content = normalized_content[len(ScriptCollectionCore.__utf8_byte_order_mark):]
        normalized_content = normalized_content.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        if normalized_content != content:
            GeneralUtilities.write_binary_to_file(file, normalized_content)

    @GeneralUtilities.check_arguments
    def normalize_invisible_characters_of_files_in_folder(self, folder: str, file_extensions: list[str]) -> None:
        """Normalizes the line-endings of all not-git-ignored files inside 'folder' which have one of the given
        file-extensions. The file-extensions must be given without a leading dot (example: ["ts", "js"])."""
        # The not-git-ignored files are determined only once and filtered afterwards instead of determining them
        # once per file-extension, because each determination runs "git ls-files" over the whole folder.
        dotted_file_extensions = tuple(f".{file_extension}" for file_extension in file_extensions)
        for file in self.get_not_git_ignored_files_of_folder(folder):
            if file.endswith(dotted_file_extensions):
                self.normalize_invisible_characters(file)

    @GeneralUtilities.check_arguments
    def format_markdown_files_in_folder(self, folder: str, excluded_patterns: list[str], consider_git: bool) -> None:
        """Calls format_markdown_file for all markdown-files inside 'folder'. When 'consider_git' is set, 'folder'
        must be a git-repository and only its not-git-ignored files are formatted, so also no files of submodules.
        Symbolic links and the content of ".git"-folders are never formatted. A file is also not formatted if one of
        the glob-patterns matches its path or the path of one of its folders. The patterns are relative to 'folder'.
        When 'consider_git' is set, the patterns of the optional file "<folder>/.ScriptCollection/MarkdownFormatterIgnore.txt"
        are applied additionally to 'excluded_patterns'."""
        GeneralUtilities.assert_condition(os.path.isdir(folder), f"Folder '{folder}' does not exist.")
        if consider_git:
            self.assert_is_git_repository(folder)
            files = self.get_not_git_ignored_files_of_folder(folder)
            all_excluded_patterns = excluded_patterns + self.__get_excluded_markdown_patterns_of_repository(folder)
        else:
            files = self.__get_files_of_folder_outside_of_git_folders(folder)
            all_excluded_patterns = excluded_patterns
        patterns: list[str] = []
        for pattern in all_excluded_patterns:
            pattern = pattern.replace("\\", "/").rstrip("/")
            patterns.append(pattern)
            if pattern.startswith("**/"):  # "**/" also stands for no folder at all
                patterns.append(pattern[3:])
        for file in files:
            if not file.lower().endswith(".md") or os.path.islink(file):
                continue
            parts = Path(os.path.relpath(file, folder)).parts
            paths = [os.path.join(folder, *parts[:length]) for length in range(1, len(parts)+1)]
            if not any(GeneralUtilities.is_ignored_by_glob_pattern(folder, path, patterns) for path in paths):
                self.format_markdown_file(file)

    @GeneralUtilities.check_arguments
    def __get_excluded_markdown_patterns_of_repository(self, repository_folder: str) -> list[str]:
        """Returns the glob-patterns of the file ".ScriptCollection/MarkdownFormatterIgnore.txt" of the repository (one pattern
        per line, empty lines and lines which start with "#" are skipped) or an empty list if the file does not exist."""
        ignore_file = os.path.join(repository_folder, ".ScriptCollection", "MarkdownFormatterIgnore.txt")
        if not os.path.isfile(ignore_file):
            return []
        lines = [line.strip() for line in GeneralUtilities.read_nonempty_lines_from_file(ignore_file)]
        return [line for line in lines if not line.startswith("#")]

    @GeneralUtilities.check_arguments
    def __get_files_of_folder_outside_of_git_folders(self, folder: str) -> list[str]:
        result: list[str] = []
        for root, subfolders, files in os.walk(folder):
            subfolders[:] = [subfolder for subfolder in subfolders if subfolder != ".git"]
            result.extend(os.path.join(root, file) for file in files)
        return result

    @GeneralUtilities.check_arguments
    def remove_trailing_linebreak(self, file: str) -> None:
        content = GeneralUtilities.read_binary_from_file(file)
        if content.endswith(b"\r\n"):
            GeneralUtilities.write_binary_to_file(file, content[:-2])
        elif content.endswith(b"\n") or content.endswith(b"\r"):
            GeneralUtilities.write_binary_to_file(file, content[:-1])

    @GeneralUtilities.check_arguments
    def convert_webp_to_png(self, input_file: str, output_file: str, replace_existing_output_file: bool) -> None:
        if not os.path.isfile(input_file):
            raise ValueError(f"File '{input_file}' does not exist.")
        if os.path.exists(output_file) and not replace_existing_output_file:
            raise ValueError(f"File '{output_file}' already exists.")
        with Image.open(input_file) as image:
            if image.format != "WEBP":
                raise ValueError(f"File '{input_file}' is not a webp-file.")
            image.save(output_file, "PNG")

    @GeneralUtilities.check_arguments
    def compress_image(self, file: str) -> bool:
        """Scales the given jpeg-file down in place to at most 2000 pixels per side if it is larger than that and has a size of at least 1 MB.
        Otherwise the file is not touched, which makes this function idempotent. The exif-data are preserved unchanged.
        Returns true if and only if the file was changed."""
        maximal_side_length_in_pixels = 2000
        minimal_file_size_in_bytes = 1000000
        jpeg_quality = 90
        if not os.path.isfile(file):
            raise ValueError(f"File '{file}' does not exist.")
        temporary_file = f"{file}.{uuid.uuid4()}.tmp"
        try:
            with Image.open(file) as image:
                if image.format not in ("JPEG", "MPO"):  # many smartphones save photos as mpo, which is a jpeg-file with additional embedded images
                    raise ValueError(f"File '{file}' is not a jpeg-file.")
                if max(image.size) <= maximal_side_length_in_pixels or os.path.getsize(file) < minimal_file_size_in_bytes:
                    return False
                # The pixels are not rotated, so the orientation in the exif-data remains correct. The color-profile is required to display the colors correctly.
                metadata = {key: image.info[key] for key in ("exif", "icc_profile") if key in image.info}
                image.thumbnail((maximal_side_length_in_pixels, maximal_side_length_in_pixels), Image.Resampling.LANCZOS)
                image.save(temporary_file, "JPEG", quality=jpeg_quality, optimize=True, **metadata)
            shutil.copystat(file, temporary_file)
            os.replace(temporary_file, file)  # the original file is only replaced after the new one was written completely
        finally:
            GeneralUtilities.ensure_file_does_not_exist(temporary_file)
        return True

    @GeneralUtilities.check_arguments
    def format_html_content(self, content: str, add_html_declaration: bool = False) -> str:

        VOID_ELEMENTS = {"area", "base", "br", "col", "embed", "hr", "img", "input",
                         "link", "meta", "param", "source", "track", "wbr"}

        class _Node:
            __slots__ = ("tag", "attrs", "children", "text", "is_void", "raw", "text_ends_with_whitespace")
            def __init__(self, tag=None, attrs=(), text=None, is_void=False, raw=None):
                self.tag = tag
                self.attrs = list(attrs)
                self.children = []
                self.text = text
                self.is_void = is_void
                self.raw = raw
                # Whether the text of this node was followed by whitespace in the input. It is needed to append
                # further text to this node with the whitespace which was between both, see _Builder._append_text.
                self.text_ends_with_whitespace = False

        class _Builder(HTMLParser):
            def __init__(self):
                super().__init__(convert_charrefs=False)
                self.root = _Node()
                self.stack = [self.root]

            def _top(self):
                return self.stack[-1]

            def handle_starttag(self, tag, attrs):
                raw = self.get_starttag_text()
                raw_lower = raw.lower()
                original_attrs = []
                pos = 1 + len(tag)
                for lc_name, value in attrs:
                    idx = raw_lower.index(lc_name, pos)
                    original_attrs.append((raw[idx:idx + len(lc_name)], value))
                    pos = idx + len(lc_name)
                node = _Node(tag=tag, attrs=original_attrs, is_void=tag.lower() in VOID_ELEMENTS)
                self._top().children.append(node)
                if not node.is_void:
                    self.stack.append(node)

            def handle_endtag(self, tag):
                if len(self.stack) > 1 and self.stack[-1].tag == tag:
                    self.stack.pop()

            def _append_text(self, text, whitespace_before, whitespace_after):
                # Text which belongs together has to end up in one node, because the serializer writes every node
                # into a line of its own. The parser hands out the text of an element in several pieces: it reports
                # an ampersand which does not begin a character-reference separately (which is what happens to the
                # "&&" of an angular-expression) and it reports every character-reference separately. Without joining
                # them here, "@if (a && b) {" would become three lines and would not be parsable anymore, and
                # "Tom &amp; Jerry" would lose the spaces around the ampersand.
                children = self._top().children
                if children and children[-1].text is not None:
                    previous = children[-1]
                    separator = " " if previous.text_ends_with_whitespace or whitespace_before else ""
                    previous.text = previous.text + separator + text
                    previous.text_ends_with_whitespace = whitespace_after
                else:
                    node = _Node(text=text)
                    node.text_ends_with_whitespace = whitespace_after
                    children.append(node)

            def handle_data(self, data):
                t = " ".join(data.split())
                if t:
                    self._append_text(t, data[:1].isspace(), data[-1:].isspace())
                else:
                    # The piece consists of whitespace only. It carries no text, but it separates the text before it
                    # from the text after it, which has to be kept.
                    children = self._top().children
                    if data and children and children[-1].text is not None:
                        children[-1].text_ends_with_whitespace = True

            def handle_entityref(self, name):
                self._append_text(f"&{name};", False, False)

            def handle_charref(self, name):
                self._append_text(f"&#{name};", False, False)

            def handle_comment(self, data):
                self._top().children.append(_Node(raw=f"<!--{data}-->"))

            def handle_decl(self, decl):
                self._top().children.append(_Node(raw=f"<!{decl}>"))

            def handle_pi(self, data):
                self._top().children.append(_Node(raw=f"<?{data}>"))

        _angular_exprs: list[str] = []

        def _protect_angular(m: re.Match) -> str:
            idx = len(_angular_exprs)
            _angular_exprs.append(m.group(0))
            return f"__ANGEXPR{idx}__"

        protected = re.sub(r'\{\{[\s\S]*?\}\}', _protect_angular, content)
        builder = _Builder()
        builder.feed(protected)
        ind = "  "

        def _serialize(node: _Node, depth: int) -> list:
            prefix = ind * depth
            if node.raw is not None:
                return [prefix + node.raw]
            if node.text is not None:
                return [node.text]
            if node.tag is None:
                out = []
                for c in node.children:
                    out.extend(_serialize(c, depth))
                return out
            attr_str = "".join(f" {n}" if v is None else f' {n}="{v}"' for n, v in node.attrs)
            if node.is_void:
                return [f"{prefix}<{node.tag}{attr_str}>"]
            has_elem_children = any(c.tag is not None for c in node.children)
            if not has_elem_children:
                inner = "".join(c.text or "" for c in node.children)
                return [f"{prefix}<{node.tag}{attr_str}>{inner}</{node.tag}>"]
            lines = [f"{prefix}<{node.tag}{attr_str}>"]
            for c in node.children:
                child_lines = _serialize(c, depth + 1)
                if c.text is not None:
                    lines.append(ind * (depth + 1) + child_lines[0])
                else:
                    lines.extend(child_lines)
            lines.append(f"{prefix}</{node.tag}>")
            return lines

        result = "\n".join(line for line in _serialize(builder.root, 0) if line.strip())
        for i, expr in enumerate(_angular_exprs):
            result = result.replace(f"__ANGEXPR{i}__", expr)
        if add_html_declaration and not result.lstrip().lower().startswith("<!doctype"):
            result = "<!DOCTYPE html>\n" + result
        return result

    @GeneralUtilities.check_arguments
    def install_requirementstxt_file(self, requirements_txt_file: str):
        #TODO add the package-sources (including their credentials) which are required to install the dependencies
        folder: str = os.path.dirname(requirements_txt_file)
        filename: str = os.path.basename(requirements_txt_file)
        arguments= ["install", "-r", filename]
        self.run_program_argsasarray("pip", arguments, folder,print_live_output=self.log.loglevel==LogLevel.Debug)

    @GeneralUtilities.check_arguments
    def ocr_analysis_of_folder_using_local_docker_image(self, folder: str, extensions: list[str], languages: list[str],base_folder_for_entry: str,ignore_pattern:list[str] ) -> list[str]:  # Returns a list of changed files due to ocr-analysis.
        #TODO start docker server
        serviceaddress:str=None#TODO
        self.ocr_analysis_of_folder(folder, serviceaddress, extensions, languages, base_folder_for_entry,ignore_pattern)
        #TODO stop docker server

    @GeneralUtilities.check_arguments
    def ocr_analysis_of_folder(self, folder: str, serviceaddress: str, extensions: list[str], languages: list[str],base_folder_for_entry: str,ignore_pattern:list[str] ) -> list[str]:  # Returns a list of changed files due to ocr-analysis.
        supported_extensions = ['png', 'jpg', 'jpeg', 'tiff', 'bmp', 'gif', 'pdf', 'docx', 'doc', 'xlsx', 'xls', 'pptx', 'ppt']
        changes_files: list[str] = []
        if base_folder_for_entry is None:
            base_folder_for_entry=folder
        if extensions is None:
            extensions = supported_extensions
        for file in GeneralUtilities.get_direct_files_of_folder(folder):
            if GeneralUtilities.is_ignored_by_glob_pattern(os.path.dirname(file),file,ignore_pattern):
                continue
            file_lower = file.lower()
            for extension in extensions:
                if file_lower.endswith("."+extension):
                    if self.ocr_analysis_of_file(file, serviceaddress, languages,base_folder_for_entry):
                        changes_files.append(file)
                    break
        for subfolder in GeneralUtilities.get_direct_folders_of_folder(folder):
            if GeneralUtilities.is_ignored_by_glob_pattern(os.path.dirname(subfolder),subfolder,ignore_pattern):
                continue
            for file in self.ocr_analysis_of_folder(subfolder, serviceaddress, extensions, languages,base_folder_for_entry+"/"+os.path.basename(subfolder), ignore_pattern):
                changes_files.append(file)
        return changes_files


    @GeneralUtilities.check_arguments
    def __it_supported_extension(self, file: str, supported_extensions: list[str]) -> bool:
        file_lower = file.lower()
        for extension in supported_extensions:
            if file_lower.endswith("."+extension):
                return True
        return False
    
    @GeneralUtilities.check_arguments
    def ocr_analysis_of_file(self, file: str, serviceaddress: str, languages: list[str], readable_folder_entry:str ) -> bool:  # Returns true if the ocr-file was generated or updated. Returns false if the existing ocr-file was not changed.
        supported_extensions = ['png', 'jpg', 'jpeg', 'tiff', 'bmp', 'webp', 'gif', 'pdf', 'rtf', 'docx', 'doc', 'odt', 'xlsx', 'xls', 'ods', 'pptx', 'ppt', 'odp']
        if not self.__it_supported_extension(file, supported_extensions):
            raise ValueError(f"File '{file}' is not supported due to unsupported extension. Supported extensions are: {', '.join(supported_extensions)}")
        target_file = file+".ocr.txt"
        hash_of_current_file: str = GeneralUtilities.get_sha256_of_file(file)
        try:
            if os.path.isfile(target_file):
                lines = GeneralUtilities.read_lines_from_file(target_file)
                previous_hash_of_current_file: str = lines[1].split(":")[1].strip()
                if hash_of_current_file == previous_hash_of_current_file:
                    return False
        except:
            pass
        GeneralUtilities.write_message_to_stdout(f"Starting OCR-analysis of file \"{file}\"...")
        ocr_content = self.get_ocr_content_of_file(file, serviceaddress, languages)
        GeneralUtilities.ensure_file_exists(target_file)
        if readable_folder_entry is None:
            readable_folder_entry="."
        readable_folder_entry=readable_folder_entry.replace("\\", "/")
        GeneralUtilities.write_text_to_file(target_file, f"""Name of file: \"{readable_folder_entry}/{os.path.basename(file)}\""
Hash of file: {hash_of_current_file}
OCR-content:
{ocr_content}""")
        return True

    @GeneralUtilities.check_arguments
    def get_ocr_content_of_file(self, file: str, serviceaddress: str, languages: list[str]) -> str:
        result: str = None
        extension = Path(file).suffix[1:]
        mime_types = {
            "pdf": "application/pdf",
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "txt": "text/plain",
            "json": "application/json",
            "doc": "application/msword",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "xls": "application/vnd.ms-excel",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        }
        if serviceaddress is None:
            server_url_file:str= GeneralUtilities.normalize_path(f"{str(Path.home())}/.ScriptCollection/OCR/ServiceURL.txt")
            if os.path.isfile(server_url_file):
                for line in GeneralUtilities.read_nonempty_lines_from_file(server_url_file):
                    if not line.startswith("#"):
                        serviceaddress = line.strip()
                        break
        GeneralUtilities.assert_not_null(serviceaddress, "ocr-service-address must not be null.")
        mime_type = mime_types.get(extension.lower(), "application/octet-stream")
        service_url: str = f"{serviceaddress}/API/v1/SimpleOCR/GetOCRContent?mimeType={mime_type}"
        for language in languages:
            service_url = service_url + f"&languages={language}"
        headers = {'Cache-Control': 'no-cache'}
        with open(file, "rb") as f:
            files_to_analyze = {
                "fileContent": (os.path.basename(file), f, mime_type)
            }
            r = requests.put(service_url, timeout=3600, headers=headers, files=files_to_analyze,verify=True)
            if r.status_code != 200:
                if r.status_code == 400:
                    return f"Could not calculate ocr-content for file \"{file}\". File may be broken."
                else:
                    raise ValueError(f"Retrieving ocr-content for file \"{file}\" resulted in HTTP-response-code {r.status_code}.")

            result = GeneralUtilities.bytes_to_string(r.content)
        return result

    @GeneralUtilities.check_arguments
    def ocr_analysis_of_repository(self, folder: str, serviceaddress: str, extensions: list[str], languages: list[str]) -> None:
        self.assert_is_git_repository(folder)
        self.ocr_analysis_of_folder(folder, serviceaddress, extensions, languages,".",[".git"])

    @GeneralUtilities.check_arguments
    def update_timestamp_in_file(self, target_file: str) -> None:
        lines = GeneralUtilities.read_lines_from_file(target_file)
        new_lines = []
        prefix: str = "# last update: "
        for line in lines:
            if line.startswith(prefix):
                new_lines.append(prefix+GeneralUtilities.datetime_to_string_for_readable_entry(GeneralUtilities.get_now(),False))
            else:
                new_lines.append(line)
        GeneralUtilities.write_lines_to_file(target_file, new_lines)

    @GeneralUtilities.check_arguments
    def do_and_log_task(self, name_of_task: str, task,log_end_of_Task:bool=True)->int:
        try:
            self.log.log(f"Start action \"{name_of_task}\".", LogLevel.Information)
            result = task()
            if result is None:
                result = 0
            return result
        except Exception as e:
            self.log.log_exception(f"Error while running action \"{name_of_task}\".", e, LogLevel.Error)
            return 1
        finally:
            if log_end_of_Task:
                self.log.log(f"Finished action \"{name_of_task}\".", LogLevel.Information)


    default_excluded_patterns_for_loc: list[str] = ["**.txt", "**.md", "**.svg", "**.xlf", "**.vscode", "**/Resources/**", "**/Reference/**", ".gitignore", ".gitattributes", "Other/Metrics/**"]

    @GeneralUtilities.check_arguments
    def get_lines_of_code_with_default_excluded_patterns(self, repository: str) -> int:
        return self.get_lines_of_code(repository, self.default_excluded_patterns_for_loc)

    @GeneralUtilities.check_arguments
    def get_lines_of_code(self, repository: str, excluded_pattern: list[str]) -> int:
        self.assert_is_git_repository(repository)
        result: int = 0
        self.log.log(f"Calculate lines of code in repository '{repository}' with excluded patterns: {', '.join(excluded_pattern)}",LogLevel.Debug)
        git_response = self.run_program("git", "ls-files", repository)
        files: list[str] = GeneralUtilities.string_to_lines(git_response[1])
        for file in files:
            if os.path.isfile(os.path.join(repository, file)):
                if self.__is_excluded_by_glob_pattern(file, excluded_pattern):
                    self.log.log(f"File '{file}' is ignored because it matches an excluded pattern.",LogLevel.Diagnostic)
                else:
                    full_file: str = os.path.join(repository, file)
                    if GeneralUtilities.is_binary_file(full_file):
                        self.log.log(f"File '{file}' is ignored because it is a binary-file.",LogLevel.Diagnostic)
                    else:
                        self.log.log(f"Count lines of file '{file}'.",LogLevel.Diagnostic)
                        length = len(GeneralUtilities.read_nonempty_lines_from_file(full_file))
                        result = result+length
            else:
                self.log.log(f"File '{file}' is ignored because it does not exist.",LogLevel.Diagnostic)
        return result

    @GeneralUtilities.check_arguments
    def __is_excluded_by_glob_pattern(self, file: str, excluded_patterns: list[str]) -> bool:
        for pattern in excluded_patterns:
            if fnmatch.fnmatch(file, pattern):
                return True
        return False
    
    @GeneralUtilities.check_arguments
    def create_zip_archive(self, folder:str,zip_file:str) -> None:
        GeneralUtilities.assert_folder_exists(folder)
        GeneralUtilities.assert_file_does_not_exist(zip_file)
        folder = os.path.abspath(folder)
        with zipfile.ZipFile(zip_file, "w", zipfile.ZIP_DEFLATED) as zipf:
            for root, _, files in os.walk(folder):
                for file in files:
                    file_path = os.path.join(root, file)
                    arcname = os.path.relpath(file_path, start=folder)
                    zipf.write(file_path, arcname)

    @GeneralUtilities.check_arguments
    def create_zip_archive_of_folders(self, folders:dict[str,str],zip_file:str) -> None:
        """Creates a zip-archive which contains the content of all given folders. The keys of 'folders' are the
        folder-names which are used inside the archive and the values are the paths of the folders which should be added."""
        GeneralUtilities.assert_file_does_not_exist(zip_file)
        with zipfile.ZipFile(zip_file, "w", zipfile.ZIP_DEFLATED) as zipf:
            for folder_name_in_archive, folder in folders.items():
                GeneralUtilities.assert_folder_exists(folder)
                folder = os.path.abspath(folder)
                for root, _, files in os.walk(folder):
                    for file in files:
                        file_path = os.path.join(root, file)
                        arcname = os.path.join(folder_name_in_archive, os.path.relpath(file_path, start=folder))
                        zipf.write(file_path, arcname)

    @GeneralUtilities.check_arguments
    def start_local_test_service(self, file: str):
        """Starts the test-service defined by the "docker-compose.yml" located in the same folder as file (typically the
        start-script of the test-service) in the background, using the compose-project-name "test<foldername>" (lowercase) and the
        "Parameters.env" next to it if it exists. Containers whose names are equal to the names of the services of the compose-file
        are removed forcibly first.
        Outside of a build-container the exposed ports of the services are published to localhost (using a temporary override-file),
        so the tests running on the host can reach them. Inside a build-container no port is published (to avoid port-conflicts between
        concurrent pipelines on the same host); instead the build-container is attached to the networks of the compose-file and the
        container-names are registered in its /etc/hosts, so the tests can use the container-names as hostnames.
        Raises a ValueError if starting the services fails."""
        example_folder = os.path.dirname(file)
        docker_compose_file = os.path.join(example_folder, "docker-compose.yml")
        for service in self.get_services_from_yaml_file(docker_compose_file):
            self.kill_docker_container(service)
        example_name = os.path.basename(example_folder)
        title = f"Test{example_name}"
        in_build_container = self.is_running_in_build_container()
        generated_ports_override_file = GeneralUtilities.empty_string
        argument = "compose"
        if not in_build_container:
            # Locally the test-process runs directly on the host (not inside the docker-network), so the container-ports (declared as "expose" in the
            # compose-file) have to be published to the host. To avoid a committed override-file this publish-mapping is generated on the fly into a
            # temporary file. In the build-container nothing is published at all (see below) to avoid host-port-conflicts.
            generated_ports_override_file = self.__generate_localhost_ports_override_file(docker_compose_file)
            if generated_ports_override_file != GeneralUtilities.empty_string:
                argument = argument+f" -f docker-compose.yml -f {generated_ports_override_file}"
        argument = argument+f" -p {title.lower()}"
        if os.path.isfile(os.path.join(example_folder,"Parameters.env")):
            argument=argument+" --env-file Parameters.env"
        compose_arguments_without_verb=argument
        argument=argument+" up --detach"
        # The images used by the compose-file are pulled explicitly here so that the following commands do not have to download them implicitly (see docker_compose_pull).
        # Pull-failures are ignored because a compose-file of an example typically also contains the image of the codeunit itself, which is built locally and does not exist in a registry.
        self.docker_compose_pull(example_folder, compose_arguments_without_verb, True)
        if in_build_container:
            # In a DooD-setup the test-service-containers are siblings on the docker-daemon and resolve their bind-mount-sources against the DAEMON's
            # filesystem, not against this build-container's filesystem. Clearing the source-folders from within this build-container (as the *Start.py-
            # scripts do) therefore does not reset what the containers actually mount. Reset them daemon-side first so that e.g. a database starts on a
            # clean data-directory instead of stale content (which could otherwise keep an outdated pg_hba.conf and reject the build-container's connection).
            self.__reset_compose_bind_mounted_volumes_daemon_side(docker_compose_file, example_folder, title.lower())
        try:
            self.run_program("docker", argument, example_folder, title=title,print_live_output=True)
        finally:
            if generated_ports_override_file != GeneralUtilities.empty_string:
                GeneralUtilities.ensure_file_does_not_exist(generated_ports_override_file)
        if in_build_container:
            # Inside the build-container the docker-socket points at a daemon on which the test-service-containers are created as SIBLING-containers
            # attached to the (external) compose-network. The build-container itself is not attached to that network, so without the following step it
            # could neither route to the container-IPs nor use the docker-DNS (which results in connection-timeouts even though the container-name can
            # be resolved via /etc/hosts). Therefore the build-container is attached to every (external) network the compose-file uses. No port is
            # published to the host, so concurrent pipelines on the same host do not conflict on host-ports.
            self.__connect_build_container_to_compose_networks(docker_compose_file)
            # In addition the container-names are mapped to their current container-IPs in the /etc/hosts of this build-container so that the
            # container-names can be used in the connection-strings even if the docker-DNS is not consulted. The managed block is rewritten on each
            # start because the containers get a new IP every time.
            self.__register_test_service_containers_in_etc_hosts(docker_compose_file)

    @GeneralUtilities.check_arguments
    def __reset_compose_bind_mounted_volumes_daemon_side(self, docker_compose_file: str, example_folder: str, project_name: str) -> None:
        # Empties the bind-mounted directories of all compose-services on the DAEMON's filesystem, i.e. exactly where the (sibling-)containers will mount
        # them. In a DooD-setup a bind-mount-source like "./Volumes/..." is resolved by the docker-daemon and not inside this build-container, so deleting
        # the folder from within this build-container does not reset what e.g. a database-container mounts (which would otherwise start on stale data, like
        # an outdated pg_hba.conf). The directories are emptied via a throwaway-container of the service's own image (compose resolves the image and mounts
        # the volumes exactly like for the real container); only the directory-content is removed, not the mount-root itself. Failures are tolerated because
        # a not-yet existing source-directory simply needs no clearing.
        env_file_arguments: list[str] = []
        if os.path.isfile(os.path.join(example_folder, "Parameters.env")):
            env_file_arguments = ["--env-file", "Parameters.env"]
        with open(docker_compose_file, encoding="utf-8") as stream:
            loaded = yaml.safe_load(stream)
        services = loaded.get("services", dict())
        for service_name, service_definition in services.items():
            service_definition = service_definition or dict()
            for volume in service_definition.get("volumes", list()):
                source = None
                target = None
                if isinstance(volume, str):
                    volume_parts = volume.split(":")
                    if 2 <= len(volume_parts):
                        source = volume_parts[0]
                        target = volume_parts[1]
                elif isinstance(volume, dict):
                    if volume.get("type", "bind") == "bind":
                        source = volume.get("source")
                        target = volume.get("target")
                if not GeneralUtilities.string_has_content(source) or not GeneralUtilities.string_has_content(target):
                    continue
                # Named volumes (a source without a path-indicator) are managed by docker itself and must not be cleared this way.
                if not (source.startswith(".") or source.startswith("/") or source.startswith("~")):
                    continue
                # Empty the directory-content using only a POSIX-shell (no dependency on "find"/"-delete", which busybox-based images may not provide). The
                # three globs cover normal entries, dotfiles and double-dot-prefixed entries (but never "." or ".."); the trailing "; true" keeps the
                # exitcode at 0 even when a glob does not expand (already-empty directory). This works for any service-image that ships a shell (which all
                # real stateful images do); images without a shell (distroless/scratch) do not have a resettable bind-mounted data-directory here anyway.
                clear_command = f"rm -rf \"{target}\"/..?* \"{target}\"/.[!.]* \"{target}\"/* 2>/dev/null; true"
                self.run_program_argsasarray("docker", ["compose", "-p", project_name] + env_file_arguments + ["run", "--rm", "--no-deps", "--entrypoint", "sh", service_name, "-c", clear_command], example_folder, throw_exception_if_exitcode_is_not_zero=False)

    @GeneralUtilities.check_arguments
    def __generate_localhost_ports_override_file(self, docker_compose_file: str) -> str:
        with open(docker_compose_file, encoding="utf-8") as stream:
            loaded = yaml.safe_load(stream)
        services = loaded.get("services", dict())
        override_services = dict()
        for service_name, service_definition in services.items():
            exposed_ports = service_definition.get("expose", list())
            if 0 < len(exposed_ports):
                # Each exposed container-port is published to the same port on the host (e.g. "5432" -> "5432:5432").
                override_services[service_name] = {"ports": [f"{exposed_port}:{exposed_port}" for exposed_port in exposed_ports]}
        if 0 == len(override_services):
            return GeneralUtilities.empty_string
        override_file = os.path.join(GeneralUtilities.get_temp_folder(), f"docker-compose.localhost.{str(uuid.uuid4())}.yml")
        with open(override_file, "w", encoding="utf-8") as stream:
            yaml.safe_dump({"services": override_services}, stream)
        return override_file

    @GeneralUtilities.check_arguments
    def __get_own_container_id(self) -> str:
        # Determines the id of the container this process currently runs in. The hostname usually equals the short container-id, but a runner can override
        # the hostname, so the id is derived from the mountinfo-/cgroup-entries instead. Docker bind-mounts files like /etc/hostname, /etc/hosts and
        # /etc/resolv.conf from /var/lib/docker/containers/<full-id>/..., so the OWN full container-id appears in a "docker/containers/<id>"-path-segment.
        # A plain 64-hex-search is NOT sufficient because mountinfo can also contain other 64-hex-ids (most notably anonymous-volume-ids under
        # /var/lib/docker/volumes/<id>/_data, but also layer-ids) which are not container-ids and would cause a "No such container"-error when used for
        # "docker network connect". Therefore container-id-specific patterns are collected first and (where the docker-daemon is reachable) each candidate
        # is verified to actually be a known container; only then a broader 64-hex-search and finally the hostname are used as fallbacks.
        specific_container_id_patterns = [
            re.compile(r"docker/containers/([0-9a-f]{64})"),  # own id via the bind-mounted /etc/*-files (most reliable)
            re.compile(r"docker[-/]([0-9a-f]{64})"),           # cgroup-style: /docker/<id> (cgroup v1) or docker-<id>.scope (systemd-cgroup)
            re.compile(r"kubepods[^\n]*?([0-9a-f]{64})"),      # kubernetes-pods
        ]
        broad_container_id_pattern = re.compile(r"([0-9a-f]{64})")
        specific_candidate_ids: list[str] = []
        broad_candidate_ids: list[str] = []
        for proc_file in ["/proc/self/mountinfo", "/proc/self/cgroup"]:
            if not os.path.isfile(proc_file):
                continue
            try:
                content = GeneralUtilities.read_text_from_file(proc_file)
            except Exception:
                continue
            for pattern in specific_container_id_patterns:
                for match in pattern.finditer(content):
                    if match.group(1) not in specific_candidate_ids:
                        specific_candidate_ids.append(match.group(1))
            for match in broad_container_id_pattern.finditer(content):
                if match.group(1) not in broad_candidate_ids:
                    broad_candidate_ids.append(match.group(1))
        # Prefer a specific candidate that the docker-daemon actually knows (this reliably filters out volume-/layer-ids); fall back to the first specific
        # candidate if the daemon is not reachable here at all.
        for candidate_id in specific_candidate_ids:
            inspect_result = self.run_program_argsasarray("docker", ["inspect", "-f", "{{.Id}}", candidate_id], throw_exception_if_exitcode_is_not_zero=False)
            if inspect_result[0] == 0:
                return candidate_id
        if 0 < len(specific_candidate_ids):
            return specific_candidate_ids[0]
        for candidate_id in broad_candidate_ids:
            inspect_result = self.run_program_argsasarray("docker", ["inspect", "-f", "{{.Id}}", candidate_id], throw_exception_if_exitcode_is_not_zero=False)
            if inspect_result[0] == 0:
                return candidate_id
        if 0 < len(broad_candidate_ids):
            return broad_candidate_ids[0]
        if os.path.isfile("/etc/hostname"):
            return GeneralUtilities.read_text_from_file_without_linebreak("/etc/hostname").strip()
        return GeneralUtilities.empty_string

    @GeneralUtilities.check_arguments
    def __connect_build_container_to_compose_networks(self, docker_compose_file: str) -> None:
        # Attaches THIS build-container to every (external) network used by the compose-file so that the test-service-containers (which are
        # sibling-containers on the same docker-daemon) become routable and resolvable. The docker-socket is shared with the daemon, but the
        # network-namespace of the build-container is not, so without attaching there is no network-path to the container-IPs.
        own_container_id = self.__get_own_container_id()
        if not GeneralUtilities.string_has_content(own_container_id):
            return
        with open(docker_compose_file, encoding="utf-8") as stream:
            loaded = yaml.safe_load(stream)
        networks = loaded.get("networks", dict())
        for network_key, network_definition in networks.items():
            network_definition = network_definition or dict()
            network_name = network_definition.get("name", network_key)
            inspect_result = self.run_program_argsasarray("docker", ["network", "inspect", "-f", "{{range $id, $c := .Containers}}{{$id}}\n{{end}}", network_name], throw_exception_if_exitcode_is_not_zero=False)
            if inspect_result[0] != 0:
                continue  # The network does not exist (yet); nothing to attach to.
            # The keys of .Containers are full container-ids; the hostname (own_container_id) is the corresponding short-id (a prefix of it).
            connected_container_ids = [line.strip() for line in inspect_result[1].splitlines() if GeneralUtilities.string_has_content(line)]
            already_connected = any(connected_container_id.startswith(own_container_id) for connected_container_id in connected_container_ids)
            if not already_connected:
                # Attaching this build-container to the compose-network is REQUIRED for the test-process to reach the test-service-containers. If it fails,
                # the tests would otherwise resolve the container-name (via /etc/hosts) but have no network-route to the container-IP and only fail later
                # with a misleading connection-timeout. Therefore the attach must fail loudly here with the actual docker-error (e.g. "No such container"
                # or "network not found") instead of being swallowed.
                self.run_program_argsasarray("docker", ["network", "connect", network_name, own_container_id], throw_exception_if_exitcode_is_not_zero=True)

    @GeneralUtilities.check_arguments
    def __disconnect_build_container_from_compose_networks(self, docker_compose_file: str) -> None:
        # Detaches THIS build-container again from every (external) network used by the compose-file. This is the inverse of
        # __connect_build_container_to_compose_networks and is run before "compose down" so the network can be removed without leaving a stale/null
        # network-reference on the build-container (which would otherwise break the GitHub-runner "Stop containers"-post-step). Failures are ignored on
        # purpose: the network might already be gone, or the build-container might never have been attached (e.g. the attach failed or did not run).
        own_container_id = self.__get_own_container_id()
        if not GeneralUtilities.string_has_content(own_container_id):
            return
        if not os.path.isfile(docker_compose_file):
            return
        with open(docker_compose_file, encoding="utf-8") as stream:
            loaded = yaml.safe_load(stream)
        networks = loaded.get("networks", dict())
        for network_key, network_definition in networks.items():
            network_definition = network_definition or dict()
            network_name = network_definition.get("name", network_key)
            self.run_program_argsasarray("docker", ["network", "disconnect", "-f", network_name, own_container_id], throw_exception_if_exitcode_is_not_zero=False)

    @GeneralUtilities.check_arguments
    def __register_test_service_containers_in_etc_hosts(self, docker_compose_file: str) -> None:
        # Maps the container-names of the test-services to their current container-IPs in the /etc/hosts of THIS build-container (neither the runner-host
        # nor the test-service-containers are touched). The managed block is rewritten on each start because the containers get a new IP every time.
        hosts_file = "/etc/hosts"
        if not os.path.isfile(hosts_file):
            return
        with open(docker_compose_file, encoding="utf-8") as stream:
            loaded = yaml.safe_load(stream)
        services = loaded.get("services", dict())
        entries: list[str] = []
        for service_name, service_definition in services.items():
            container_name = service_definition.get("container_name", service_name)
            inspect_result = self.run_program_argsasarray("docker", ["inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", container_name], throw_exception_if_exitcode_is_not_zero=False)
            if inspect_result[0] != 0:
                continue
            ip_addresses = [ip_address for ip_address in inspect_result[1].split() if GeneralUtilities.string_has_content(ip_address)]
            if 0 < len(ip_addresses):
                entries.append(f"{ip_addresses[0]}\t{container_name}")
        start_marker = "# >>> scriptcollection-test-service-hosts (managed automatically; do not edit)"
        end_marker = "# <<< scriptcollection-test-service-hosts"
        with open(hosts_file, "r", encoding="utf-8") as stream:
            content = stream.read()
        # Remove a previously written block first so stale IPs of already-recreated containers do not shadow the current ones.
        content = re.sub(re.escape(start_marker)+".*?"+re.escape(end_marker)+r"\n?", GeneralUtilities.empty_string, content, flags=re.DOTALL)
        content = content.rstrip("\n")+"\n"
        if 0 < len(entries):
            content = content+start_marker+"\n"+"\n".join(entries)+"\n"+end_marker+"\n"
        with open(hosts_file, "w", encoding="utf-8") as stream:
            stream.write(content)

    @GeneralUtilities.check_arguments
    def stop_local_test_service(self, file: str):
        example_folder = os.path.dirname(file)
        example_name = os.path.basename(example_folder)
        title = f"Test{example_name}"
        if self.is_running_in_build_container():
            # Inverse of __connect_build_container_to_compose_networks (see start_local_test_service): detach THIS build-container from the compose-networks
            # BEFORE "compose down" removes them. Otherwise "compose down" removes a network this build-container is still attached to, which leaves a
            # stale/null network-reference on the build-container. The GitHub-runner adds an automatic post-job "Stop containers"-step (present whenever a
            # job uses "container:") that enumerates the build-container's networks to disconnect them; that stale entry then makes it fail with
            # "Value cannot be null. (Parameter 'network')". Disconnecting here first leaves the build-container attached only to the runner-managed
            # job-network, so the cleanup finds a consistent state.
            self.__disconnect_build_container_from_compose_networks(os.path.join(example_folder, "docker-compose.yml"))
        self.run_program("docker", f"compose -p {title.lower()} down", example_folder, title=title,print_live_output=True)

    @GeneralUtilities.check_arguments
    def generate_chart_diagram(self,source_file:str,target_file:str):
        """Renders a Vega-Lite diagram-specification (source_file) into an svg-file (target_file) using "vl2svg". Use
        generate_full_vega_chart_diagram instead for a diagram-specification which uses the full Vega-syntax."""
        self.__generate_chart_diagram_with_renderer("vl2svg",source_file,target_file)

    @GeneralUtilities.check_arguments
    def generate_full_vega_chart_diagram(self,source_file:str,target_file:str):
        """Renders a (full-syntax) Vega diagram-specification (source_file) into an svg-file (target_file) using
        "vg2svg". Use generate_chart_diagram instead for a diagram-specification which uses the Vega-Lite-syntax."""
        self.__generate_chart_diagram_with_renderer("vg2svg",source_file,target_file)

    @GeneralUtilities.check_arguments
    def __generate_chart_diagram_with_renderer(self,renderer_program:str,source_file:str,target_file:str):
        workingfolder=os.path.dirname(source_file)
        argument=f"\"{source_file}\" \"{target_file}\""
        loglevelMap = {
            LogLevel.Error: "error",
            LogLevel.Warning: "warn",
            LogLevel.Information: "info",
            LogLevel.Debug: "debug",
        }
        if self.log.loglevel==LogLevel.Debug:
            argument=f"-l {loglevelMap[self.log.loglevel]} {argument}"
        self.run_with_epew(renderer_program,argument,workingfolder,encode_argument_in_base64=True)

    @GeneralUtilities.check_arguments
    def add_tooltips_to_chart_diagram(self, svg_file: str) -> int:
        """Adds a title-element to each data-point of a chart-diagram which was generated by generate_chart_diagram
        and returns the amount of data-points which were processed. Svg-viewers which support user-interaction (for
        example browsers) show the content of a title-element as tooltip while the mouse hovers over the according
        element. This is required because the tooltips which are defined in a vega-lite-specification are only
        available when the diagram is rendered by the vega-runtime inside a website, while the generated svg-file
        is static and does not contain that runtime. The content of the tooltip is the accessibility-label which
        vega already generates for the data-point and which contains the values of all encoded fields.
        Only data-points of symbol-marks are processed; for other mark-types (for example bars) the according
        role-description would have to be added."""
        encoding = "utf-8"
        svg_namespace = "http://www.w3.org/2000/svg"
        root = ET.XML(GeneralUtilities.read_text_from_file(svg_file, encoding))
        result = 0
        for element in root.iter():
            if element.get("aria-roledescription") != "point":
                continue
            label = element.get("aria-label")
            if label is None:
                continue
            title = ET.Element(f"{{{svg_namespace}}}title")
            title.text = label
            element.insert(0, title)#the title-element must be the first child-element of the element it describes
            result = result+1
        GeneralUtilities.write_text_to_file(svg_file, ET.tostring(root, encoding="unicode"), encoding)
        return result

    @GeneralUtilities.check_arguments
    def inspect_container(self, container_name: str) :
        program_result = self.run_program(
            "docker",
            f"inspect {container_name}",
            throw_exception_if_exitcode_is_not_zero=True
        )
        stdout=program_result[1]

        data = json.loads(stdout)
        GeneralUtilities.assert_condition(len(data)==1,f"Unexpected array-length of docker-inspect-output for container \"{container_name}\".")
        return data[0]

    @GeneralUtilities.check_arguments
    def container_is_exists(self,container_name:str)->bool:
        program_result = self.run_program(
            "docker",
            f"inspect {container_name}",
            throw_exception_if_exitcode_is_not_zero=False
        )
        return program_result[0]==0

    @GeneralUtilities.check_arguments
    def container_is_running(self,container_name:str)->bool:
        data = self.inspect_container( container_name)
        if data is None:
            return False

        return data["State"]["Status"] == "running"

    @GeneralUtilities.check_arguments
    def container_is_healthy(self,container_name:str)->bool:
        data = self.inspect_container( container_name)
        if data is None:
            return False

        state = data["State"]
        health = state.get("Health")

        if health is None:
            return False  # no HEALTHCHECK defined

        return health["Status"] == "healthy"

    @GeneralUtilities.check_arguments
    def get_output_of_container(self,container_name:str)->str:
    
        program_result= self.run_program_argsasarray(
            "docker",
            ["logs",container_name],
            throw_exception_if_exitcode_is_not_zero=False
        )
        exit_code=program_result[0]
        stdout=program_result[1]
        stderr=program_result[2]
        if exit_code != 0:
            return ""

        return stdout+"\n"+stderr

    @GeneralUtilities.check_arguments
    def container_is_running_and_healthy(self,container_name:str)->bool:
        if not self.container_is_exists(container_name):
            return False
        if not self.container_is_running(container_name):
            return False
        if not self.container_is_healthy(container_name):
            return False
        return True

    def reclaim_space_from_docker(self,remove_containers:bool,remove_named_volumes:bool,remove_images:bool, amount_of_attempts: int = 5):
        self.log.log("Reclaim disk space from docker...",LogLevel.Debug)
        if remove_containers:
            self.run_program_with_retry("docker","container prune -f",amount_of_attempts=amount_of_attempts)
            self.run_program_with_retry("docker","network prune -f",amount_of_attempts=amount_of_attempts)# networks are only unused when the containers which used them are removed.
        if remove_named_volumes:
            self.run_program_with_retry("docker","volume prune -a -f",amount_of_attempts=amount_of_attempts)# since docker 23 "volume prune" without "-a" only removes anonymous volumes.
        else:
            self.run_program_with_retry("docker","volume prune -f",amount_of_attempts=amount_of_attempts)# removes only anonymous volumes.
        if remove_images:
            self.run_program_with_retry("docker","image prune -a -f",amount_of_attempts=amount_of_attempts)
        else:
            self.run_program_with_retry("docker","image prune -f",amount_of_attempts=amount_of_attempts)# removes only dangling images (untagged leftovers of builds).
        self.run_program_with_retry("docker","builder prune -a -f",amount_of_attempts=amount_of_attempts)
        self.run_program_with_retry("docker","buildx prune -a -f",amount_of_attempts=amount_of_attempts,throw_exception_if_exitcode_is_not_zero=False) # buildx prune is not available on every machine.
        self.run_program_with_retry("docker","system df",print_live_output=self.log.loglevel==LogLevel.Debug,amount_of_attempts=amount_of_attempts)


    @GeneralUtilities.check_arguments
    def get_docker_networks(self)->list[str]:
        program_result=self.run_program("docker","network list")
        result=[]
        lines=program_result[1].split("\n")[1:]
        for line in lines:
            parts=[item for item in line.split(' ') if GeneralUtilities.string_has_content(item)]
            result.append(parts[1].replace("\n","").replace("\r","").strip())
        return result

    @GeneralUtilities.check_arguments
    def ensure_docker_network_is_available(self,network_name:str):
        if not (network_name  in self.get_docker_networks()):
            self.run_program("docker",f"network create {network_name}")

    @GeneralUtilities.check_arguments
    def ensure_docker_network_is_not_available(self,network_name:str):
        if network_name  in self.get_docker_networks():
            self.run_program("docker",f"network rm {network_name}")

    @GeneralUtilities.check_arguments
    def get_external_docker_networks_from_compose_file(self, compose_file: str) -> list[str]:
        with open(compose_file, encoding="utf-8") as stream:
            loaded = yaml.safe_load(stream)
        networks = loaded.get("networks", dict())
        result = []
        for network_key, network_definition in networks.items():
            network_definition = network_definition or dict()
            if network_definition.get("external", False):
                network_name = network_definition.get("name", network_key)
                result.append(network_name)
        return result

    @GeneralUtilities.check_arguments
    def show_external_docker_networks_from_compose_file(self, compose_file: str) -> None:
        for network_name in self.get_external_docker_networks_from_compose_file(compose_file):
            GeneralUtilities.write_message_to_stdout(network_name)

    @GeneralUtilities.check_arguments
    def ensure_external_docker_networks_exist_from_compose_file(self, compose_file: str) -> None:
        for network_name in self.get_external_docker_networks_from_compose_file(compose_file):
            self.ensure_docker_network_is_available(network_name)

    @GeneralUtilities.check_arguments
    def get_available_cultures_for_angular_app(self,angular_json_file:str)->list[str]:
        languages = ["en"]
        with open(angular_json_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        for project in data.get("projects", {}).values():
            i18n = project.get("i18n", {})
            locales = i18n.get("locales", {})
            languages.extend(locales.keys())

        languages=list(languages)
        return languages

    @GeneralUtilities.check_arguments
    def parse_tasks_from_codeworkspace_file(self,code_workspace_file:str)->list[VSCodeWorkspaceShellTask]:
        result=[]
        jsoncontent = json.loads(GeneralUtilities.read_text_from_file(code_workspace_file))
        tasks = jsoncontent["tasks"]["tasks"]
        for task in tasks:
            if task["type"] == "shell":
                label: str = task["label"]
                name: str = GeneralUtilities.to_pascal_case(label)
                command:str= task["command"]
                work_dir:str = None

                if "options" in task:
                    options = task["options"]
                    if "cwd" in options:
                        work_dir = options["cwd"]
                        work_dir = work_dir.replace("${workspaceFolder}", ".")

                command_with_args = command
                if "args" in task:
                    args = task["args"]
                    if len(args) > 0:
                        command_with_args = f"{command_with_args} {' '.join(args)}"

                description: str =None
                if "description" in task:
                    description =  f'{label} ({task["description"]})'
                else:
                    description =  label


                alias_list:list[str]=[]
                name_lower=name.lower()
                if name!=name.lower():
                    alias_list.append(name_lower)

                if "aliases" in task:
                    aliases = task["aliases"]
                    for alias in aliases:
                        alias_list.append(alias)

                allow_custom_arguments:bool=False
                if "allowcustomarguments" in task:
                    allow_custom_arguments = task["allowcustomarguments"]

                result.append(VSCodeWorkspaceShellTask(name, description, work_dir, command_with_args, alias_list, allow_custom_arguments))
        return result

    @GeneralUtilities.check_arguments
    def parse_mongodbconnection_from_codeworkspace_file(self,code_workspace_file:str)->list[VSCodeWorkspaceMongoDBConnection]:
        result=[]
        jsoncontent = json.loads(GeneralUtilities.read_text_from_file(code_workspace_file))
        settings=jsoncontent["settings"]
        if "mdb.presetConnections" in settings:
            connections = settings["mdb.presetConnections"]
            for connection in connections:
                result.append(VSCodeWorkspaceMongoDBConnection(connection["name"],connection["connectionString"]))
        return result

    @GeneralUtilities.check_arguments
    def parse_sqlconnection_from_codeworkspace_file(self,code_workspace_file:str)->list[VSCodeWorkspaceMariaDBConnection]:
        result=[]
        jsoncontent = json.loads(GeneralUtilities.read_text_from_file(code_workspace_file))
        settings=jsoncontent["settings"]
        if "sqltools.connections" in settings:
            connections = settings["sqltools.connections"]
            for connection in connections:
                result.append(VSCodeWorkspaceMariaDBConnection(connection["name"],connection["server"],connection["port"],connection["database"],connection["username"],connection["password"]))
        return result

    @GeneralUtilities.check_arguments
    def is_xliff2_file(self,file: str) -> bool:
        tree = ET.parse(file)
        root = tree.getroot()

        tag = root.tag  # "{urn:oasis:names:tc:xliff:document:2.0}xliff"

        if tag.startswith("{"):
            namespace, localname = tag[1:].split("}", 1)
        else:
            namespace = None
            localname = tag

        if localname != "xliff":
            return False

        if namespace != "urn:oasis:names:tc:xliff:document:2.0":
            return False

        if root.get("version") != "2.0":
            return False

        return True

    @GeneralUtilities.check_arguments
    def __sync_xlf2_files(self,base_file:ET.ElementTree, language_files:dict [
        str,#filepath
        ET.ElementTree#parsed file
        ])->dict[str,dict[int,float]]:
        """This function assumes that all files are valid xliff2 files and that the base file is the reference for syncing.
        This function adds new entries from the base file to the language files if they do not already exist using the value from base_file.
        This function removes entries from the language files if they do not exist in the base file anymore.
        This function updates the source-text of an entry which exists in a language file and in the base file but whose source-texts differ,
        see __update_outdated_source_of_unit.
        This function fills every unit which is not translated with the text of its fallback (two-stage-fallback): for a language (for
        example "de") this is the source-text of the base file, for a culture (for example "de-AT") it is the text of its language,
        see __fill_untranslated_segments.
        In the end the updated language files are written to the disk.
        Returns for each language and culture (derived from the filename of the language-file) a dict which contains for each TranslationState
        the percentage (as a value between 0.0 and 1.0) of translation-units which are in that state, see __get_translation_state_statistics."""
        #The file which was parsed looks like:
        #<?xml version="1.0" encoding="UTF-8" ?>
        #<xliff version="2.0" xmlns="urn:oasis:names:tc:xliff:document:2.0" srcLang="en">
        #  <file id="ngi18n" original="ng.template">
        #    <unit id="logingreeting">
        #      <notes>
        #        <note category="location">src/app/modules/home-page/login-form/login-form.component.html:2,4</note>
        #      </notes>
        #      <segment>
        #        <source>Welcome back, please login</source>
        #      </segment>
        #    </unit>
        #    <unit id="username">
        #      <notes>
        #        <note category="location">src/app/modules/home-page/login-form/login-form.component.html:5,6</note>
        #      </notes>
        #      <segment>
        #        <source>Username</source>
        #      </segment>
        #    </unit>
        #    <unit id="password">
        #      <notes>
        #        <note category="location">src/app/modules/home-page/login-form/login-form.component.html:12,13</note>
        #      </notes>
        #      <segment>
        #        <source>Password</source>
        #      </segment>
        #    </unit>
        #  </file>
        #</xliff>

        NS = "urn:oasis:names:tc:xliff:document:2.0"
        NSMAP = {"x": NS}
        base_root = base_file.getroot()
        base_file_element = base_root.find("x:file", namespaces=NSMAP)
        if base_file_element is None:
            raise ValueError("Invalid XLIFF base file: <file> element not found")

        # Collect base units
        base_units = {
            unit.get("id"): unit
            for unit in base_file_element.findall("x:unit", namespaces=NSMAP)
        }
        base_ids = set(base_units.keys())
        result:dict[str,dict[int,float]]=dict()
        units_of_languages:dict[str,dict[str,ET.Element]]=dict()
        #the languages have to be processed before the cultures, because a culture takes its fallback from its language.
        for filepath, lang_tree in sorted(language_files.items(), key=lambda item: (os.path.basename(item[0]).split(".")[-2].count("-"), item[0])):
            lang_root = lang_tree.getroot()
            lang_file_element = lang_root.find("x:file", namespaces=NSMAP)
            if lang_file_element is None:
                raise ValueError(f"{filepath}: <file> element not found")

            # Collect language units
            lang_units = {
                unit.get("id"): unit
                for unit in lang_file_element.findall("x:unit", namespaces=NSMAP)
            }
            lang_ids = set(lang_units.keys())

            # Remove obsolete units
            obsolete_ids = lang_ids - base_ids
            for unit_id in obsolete_ids:
                lang_file_element.remove(lang_units[unit_id])

            # Add missing units
            missing_ids = base_ids - lang_ids
            for unit_id in missing_ids:
                new_unit = copy.deepcopy(base_units[unit_id])
                lang_file_element.append(new_unit)

            #a marker of the fallback which is left on a translated segment is removed before the state of the segment can be reset.
            for segment in lang_file_element.iter(XliffHelper.qualified_name("segment")):
                if XliffHelper.is_translated(segment):
                    segment.attrib.pop("subState", None)

            # Update the source of the units which exist in the base file as well as in the language file
            for unit_id in base_ids & lang_ids:
                self.__update_outdated_source_of_unit(base_units[unit_id], lang_units[unit_id], NSMAP)

            # Reorder units to match base order
            current_units = {
                unit.get("id"): unit
                for unit in lang_file_element.findall("x:unit", namespaces=NSMAP)
            }

            language = os.path.basename(filepath).split(".")[-2]
            fallback_units=units_of_languages.get(language.split("-")[0]) if "-" in language else None
            for unit_id, unit in current_units.items():
                self.__fill_untranslated_segments(unit, base_units[unit_id], None if fallback_units is None else fallback_units[unit_id])
            units_of_languages[language]=current_units
            result[language] = self.__get_translation_state_statistics(current_units, fallback_units)

            for unit in list(lang_file_element.findall("x:unit", namespaces=NSMAP)):
                lang_file_element.remove(unit)
            for unit_id in base_units.keys():
                if unit_id in current_units:
                    lang_file_element.append(current_units[unit_id])

            # XLIFF 2.0 requires the target-language as soon as a file contains targets.
            lang_root.set("trgLang", language)

            # Write file back to disk
            XliffHelper.write_xliff2_tree(filepath, lang_root)

        return result

    @GeneralUtilities.check_arguments
    def generate_translation_state_of_codeunit(self, statistics: dict[str, dict[int, float]], codeunit_folder: str) -> None:
        """Writes the diagram which shows the translation-state of a codeunit (see generate_translation_state_diagram)
        into "<codeunit_folder>/Other/Resources/TranslationState": the specification ("TranslationState.vegalite.json")
        and the image rendered out of it ("TranslationState.svg"), which requires "vl2svg". Both files are meant to be
        committed, so that the image can be viewed and referenced without building the codeunit.
        The file "Other/Resources/Translations/TranslationState.json", which former versions wrote, is removed."""
        folder = os.path.join(codeunit_folder, "Other", "Resources", "TranslationState")
        GeneralUtilities.ensure_directory_exists(folder)
        specification_file = os.path.join(folder, "TranslationState.vegalite.json")
        diagram_file = os.path.join(folder, "TranslationState.svg")
        self.generate_translation_state_diagram(statistics, specification_file)
        self.generate_chart_diagram(specification_file, os.path.basename(diagram_file))  # the renderer runs in the folder of the specification
        GeneralUtilities.assert_file_exists(diagram_file)
        self.format_xml_file(diagram_file)
        GeneralUtilities.ensure_file_does_not_exist(os.path.join(codeunit_folder, "Other", "Resources", "Translations", "TranslationState.json"))

    @GeneralUtilities.check_arguments
    def generate_translation_state_diagram(self, statistics:dict[str,dict[int,float]],target_file:str)->None:
        """Writes a Vega-Lite specification (see sync_xlf2_files/TranslationState) to target_file (which must already
        have the appropriate file-extension, usually ".json") which visualizes, for each language contained in
        "statistics" (sorted alphabetically), a stacked horizontal bar showing the share of translation-units which
        are in each TranslationState, plus the exact percentages as text next to it. Rendering that specification
        into an image is not done by this function, see generate_translation_state_of_codeunit."""
        state_order = [TranslationState.Initial, TranslationState.Translated, TranslationState.Reviewed, TranslationState.Final]
        state_names = {
            TranslationState.Initial: "Initial",
            TranslationState.Translated: "Translated",
            TranslationState.Reviewed: "Reviewed",
            TranslationState.Final: "Final",
        }
        #single-hue ordinal ramp (light->dark, light-surface-safe), since the states represent an ordered progress and not just distinct categories
        state_colors = {
            TranslationState.Initial: "#86b6ef",
            TranslationState.Translated: "#3987e5",
            TranslationState.Reviewed: "#1c5cab",
            TranslationState.Final: "#0d366b",
        }
        languages = sorted(statistics.keys())

        bar_data = []
        label_data = []
        for language in languages:
            percentages = statistics[language]
            label_parts = []
            for state_index, state in enumerate(state_order):
                percentage = percentages.get(state, 0.0)
                bar_data.append({
                    "language": language,
                    "state": state_names[state],
                    "state_order": state_index,
                    "percentage": percentage,
                })
                label_parts.append(f"{state_names[state]}: {percentage:.0%}")
            label_data.append({"language": language, "label": "; ".join(label_parts)})

        row_height = 24
        spec = {
            "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
            "description": "Translation-state of the translation-units per language",
            "config": {"view": {"stroke": None}, "background": "#fcfcfb"},
            "hconcat": [
                {
                    "height": {"step": row_height},
                    "width": 400,
                    "data": {"values": bar_data},
                    "mark": {"type": "bar"},
                    "encoding": {
                        "y": {"field": "language", "type": "nominal", "sort": languages, "title": None},
                        "x": {"field": "percentage", "type": "quantitative", "stack": "normalize", "axis": {"format": "%", "title": "Share of translation-units"}},
                        "order": {"field": "state_order", "type": "quantitative"},
                        "color": {
                            "field": "state",
                            "type": "nominal",
                            "sort": [state_names[state] for state in state_order],
                            "scale": {
                                "domain": [state_names[state] for state in state_order],
                                "range": [state_colors[state] for state in state_order],
                            },
                            "legend": {"title": "Translation state"},
                        },
                        "tooltip": [
                            {"field": "language", "type": "nominal", "title": "Language"},
                            {"field": "state", "type": "nominal", "title": "State"},
                            {"field": "percentage", "type": "quantitative", "title": "Share", "format": ".1%"},
                        ],
                    },
                },
                {
                    "height": {"step": row_height},
                    "width": 220,
                    "data": {"values": label_data},
                    "mark": {"type": "text", "align": "left", "baseline": "middle", "color": "#52514e"},
                    "encoding": {
                        "y": {"field": "language", "type": "nominal", "sort": languages, "axis": None},
                        "x": {"value": 0},
                        "text": {"field": "label", "type": "nominal"},
                    },
                },
            ],
        }
        GeneralUtilities.ensure_file_exists(target_file)
        GeneralUtilities.write_text_to_file(target_file, json.dumps(spec, indent=2, ensure_ascii=False)+"\n")


    @GeneralUtilities.check_arguments
    def __update_outdated_source_of_unit(self,base_unit:ET.Element, language_unit:ET.Element, nsmap:dict[str,str])->None:
        """Overwrites the source-text of every segment of language_unit by the source-text of the segment at the same position of base_unit,
        if the two differ, and sets that segment back to the state "initial".
        The source-text of a unit belongs to the base file: it is the text which gets translated, so a language file which still carries an
        older source-text claims to translate a text which does not exist anymore - and the target which belongs to that older source-text
        is not a translation of the current text either, which is why the segment goes back to the state a translation is created from (see
        translate_xlf_file). The target itself is deliberately kept, so that a translation which was written by a human is still there as
        long as no new translation was created for the new source-text."""
        base_segments = base_unit.findall("x:segment", namespaces=nsmap)
        language_segments = language_unit.findall("x:segment", namespaces=nsmap)
        for index, language_segment in enumerate(language_segments):
            if len(base_segments) <= index:
                continue
            base_source = base_segments[index].find("x:source", namespaces=nsmap)
            language_source = language_segment.find("x:source", namespaces=nsmap)
            if base_source is None or language_source is None:
                continue
            if self.__get_inner_xml(language_source) == self.__get_inner_xml(base_source):
                continue
            #a difference which only consists of whitespace at the borders of the texts does not change what has to be translated.
            if self.__get_content_without_surrounding_whitespace(language_source) != self.__get_content_without_surrounding_whitespace(base_source):
                language_segment.set("state", "initial")
            language_source.text = base_source.text
            for child in list(language_source):
                language_source.remove(child)
            language_source.extend(copy.deepcopy(list(base_source)))

    @GeneralUtilities.check_arguments
    def __get_inner_xml(self, element:ET.Element)->str:
        #the content of a source-element can contain inline-elements (for example placeholders), so comparing only the text is not sufficient.
        return (element.text or "")+"".join(ET.tostring(child, encoding="unicode") for child in element)

    def __get_translation_state_statistics(self, units:dict[str,ET.Element], language_units:dict[str,ET.Element]|None)->dict[int,float]:
        """Returns for each TranslationState the percentage (as a value between 0.0 and 1.0) of the segments of the units which are in
        that state. A segment of a culture (for example "de-AT") which is filled by the text of its language (for example "de") counts
        with the state of the segment of its language, because the application shows the text of the language for it.
        language_units are the units of the language of a culture, or None if the units are the ones of a language."""
        state_name_to_state = {
            "initial": TranslationState.Initial,
            "translated": TranslationState.Translated,
            "reviewed": TranslationState.Reviewed,
            "final": TranslationState.Final,
        }
        state_counts = {state: 0 for state in state_name_to_state.values()}
        total_segments = 0
        for unit_id, unit in units.items():
            language_segments = [] if language_units is None else language_units[unit_id].findall(XliffHelper.qualified_name("segment"))
            for index, segment in enumerate(unit.findall(XliffHelper.qualified_name("segment"))):
                effective_segment = segment
                if XliffHelper.is_filled_by_fallback(segment) and index < len(language_segments):
                    effective_segment = language_segments[index]
                state_counts[state_name_to_state[effective_segment.get("state", "initial")]] += 1
                total_segments += 1
        if total_segments == 0:
            return {state: 0.0 for state in state_counts}
        return {state: count / total_segments for state, count in state_counts.items()}

    def __fill_untranslated_segments(self, unit:ET.Element, base_unit:ET.Element, language_unit:ET.Element|None)->None:
        """Writes the fallback-text into the target of every segment which is not translated and marks it as not translated. A target
        which was not written by this function is kept (for example the translation of a source-text which was changed afterwards),
        so no translation gets lost.
        language_unit is the unit of the language of a culture, or None if the source-text of the base file is the fallback."""
        base_segments = base_unit.findall(XliffHelper.qualified_name("segment"))
        fallback_segments = base_segments if language_unit is None else language_unit.findall(XliffHelper.qualified_name("segment"))
        fallback_name = "source" if language_unit is None else "target"
        for index, segment in enumerate(unit.findall(XliffHelper.qualified_name("segment"))):
            target = segment.find(XliffHelper.qualified_name("target"))
            if XliffHelper.is_translated(segment) or (target is not None and not XliffHelper.is_filled_by_fallback(segment)):
                continue
            if len(fallback_segments) <= index:
                continue
            fallback = fallback_segments[index].find(XliffHelper.qualified_name(fallback_name))
            if fallback is None:
                continue
            if target is None:
                target = ET.Element(XliffHelper.qualified_name("target"))
                segment.insert(list(segment).index(segment.find(XliffHelper.qualified_name("source")))+1, target)
            target.text = fallback.text
            for child in list(target):
                target.remove(child)
            target.extend(copy.deepcopy(list(fallback)))
            segment.set("state", "initial")
            segment.set("subState", XliffHelper.FallbackSubState)

    @GeneralUtilities.check_arguments
    def __trim_texts(self, root:ET.Element)->None:
        """Removes the whitespace at the beginning and at the end of every source- and target-text. Whitespace around inline-elements (for example placeholders) inside a text is kept."""
        text_elements=(XliffHelper.qualified_name("source"), XliffHelper.qualified_name("target"))
        for element in root.iter():
            if element.tag not in text_elements:
                continue
            if element.text is not None:
                element.text = element.text.lstrip()
            if len(element) == 0:
                if element.text is not None:
                    element.text = element.text.rstrip()
            elif element[-1].tail is not None:
                element[-1].tail = element[-1].tail.rstrip()

    @GeneralUtilities.check_arguments
    def __get_content_without_surrounding_whitespace(self, element:ET.Element)->list:
        return [(child.tag, sorted(child.attrib.items()), (child.text or "").strip(), (child.tail or "").strip()) if child is not element else (element.text or "").strip() for child in element.iter()]

    @GeneralUtilities.check_arguments
    def sync_xlf2_files(self,prefix:str, languages:list[str], folder:str)->dict[str,dict[int, float]]:
        #languages=["de", "fr"] for example. the default-language (usually english) must not be included.
        #languages may contain culture-specific entries with a country-code (e.g. "de-AT"); in that case the language without the
        #country-code (e.g. "de") must also be contained in languages.
        #files "<prefix>.<language>.xlf" in folder whose language is not contained in languages are deleted.
        base_file=os.path.join(folder, f"{prefix}.xlf")
        base_file_xml:ET.ElementTree=ET.parse(base_file)
        GeneralUtilities.assert_condition(self.is_xliff2_file(base_file), f"The base file '{base_file}' is not a valid XLIFF 2.0 file.")
        GeneralUtilities.assert_file_exists(base_file)
        if len(languages)==0:
            raise ValueError("No files provided for syncing.")
        for language in languages:
            if "-" in language:
                base_language = language.split("-")[0]
                if base_language != "en":  # "en" is always the implicit default-language (see above) and therefore never has to be listed itself, unlike every other base-language.
                    GeneralUtilities.assert_condition(base_language in languages, f"The languages-list contains the culture '{language}' but not its base-language '{base_language}'.")
        language_files_list=[os.path.join(folder, f"{prefix}.{language}.xlf") for language in languages]
        language_files_with_content:dict[str,ET.ElementTree]=dict()
        for language_file in language_files_list:
            GeneralUtilities.assert_file_exists(language_file)
            GeneralUtilities.assert_condition(self.is_xliff2_file(language_file), f"The language file '{language_file}' is not a valid XLIFF 2.0 file.")
            language_files_with_content[language_file]=ET.parse(language_file)

        self.__remove_xlf2_files_of_obsolete_languages(prefix, languages, folder)

        #the base file can be written by a tool of the platform (for example the text-extraction of angular), so it is normalized (trimmed texts, LF-line-endings) like the language files.
        for file_xml in [base_file_xml]+list(language_files_with_content.values()):
            self.__trim_texts(file_xml.getroot())
        XliffHelper.write_xliff2_tree(base_file, base_file_xml.getroot())

        #sync existing files
        statistics = self.__sync_xlf2_files(base_file_xml, language_files_with_content)

        #english is not contained in the result, cultures with a country-code (e.g. "de-AT") are, see __get_translation_state_statistics
        return {language: percentages for language, percentages in statistics.items() if language != "en"}

    def __remove_xlf2_files_of_obsolete_languages(self, prefix: str, languages: list[str], folder: str) -> None:
        #a file "<prefix>.<language>.xlf" of a language which is not contained in languages anymore is not synchronized anymore and would contain outdated translations, so it is removed.
        file_pattern = re.compile(rf"^{re.escape(prefix)}\.([A-Za-z]{{2,3}}(?:-[A-Za-z0-9]+)*)\.xlf$")
        for filename in os.listdir(folder):
            match = file_pattern.match(filename)
            file = os.path.join(folder, filename)
            if match is not None and match.group(1) not in languages and os.path.isfile(file):
                GeneralUtilities.ensure_file_does_not_exist(file)

    @GeneralUtilities.check_arguments
    def translate_xlf_files_in_folder(self, folder: str, base_language: str, libre_translate_api_server: str):
        """Translates all .xlf files directly in the given folder (non-recursive).

        Only the languages the translation-service really offers are translated. Which languages a project has is
        its own decision and a LibreTranslate-instance knows a limited set of them, so a project which has one
        language the instance does not know is the normal case and not a defect - its texts stay untranslated
        (which is what the fallback to the base-language exists for) and every other language is translated.
        Without this, the first unknown language would end the whole run with an error and the languages behind it
        would stay untranslated as well."""
        pattern = re.compile(r'^.+\.[a-z]{2,3}\.xlf$')
        supported_languages = self.get_supported_translation_languages(libre_translate_api_server)
        skipped_languages: list[str] = []
        for filename in sorted(os.listdir(folder)):
            if not pattern.match(filename):
                continue
            language = filename.split(".")[-2]
            if language not in supported_languages:
                skipped_languages.append(language)
                continue
            file_path = os.path.join(folder, filename)
            self.translate_xlf_file(file_path, base_language, libre_translate_api_server)
        if 0 < len(skipped_languages):
            self.log.log(f"The translation-service does not offer these languages, so their texts stay untranslated: {', '.join(skipped_languages)}.", LogLevel.Information)

    @GeneralUtilities.check_arguments
    def get_supported_translation_languages(self, libre_translate_api_server: str) -> set[str]:
        """The languages the LibreTranslate-instance at the given address can translate into."""
        response = requests.get(f"{libre_translate_api_server.rstrip('/')}/languages", timeout=30)
        response.raise_for_status()
        return {language["code"] for language in response.json()}

    @GeneralUtilities.check_arguments
    def translate_xlf_file(self, file: str, base_language: str, libre_translate_api_server: str):
        """
        Translates all segments with state='initial' in a XLIFF 2.0 file.
        The target language is extracted from the filename (e.g. 'messages.es.xlf' -> 'es').
        The inline-elements of a source (for example the <ph>-elements of placeholders) are sent to the translation-service
        as tokens and are copied into the target (see XliffPlaceholders.get_text_with_tokens).
        A translation which does not keep the placeholders of the source (see TranslationPlaceholders) is not used:
        the segment stays unchanged in the state 'initial', so that the sync of the translations does not use a
        damaged text and the segment can be translated again or by a human.
        """
        ns_uri = "urn:oasis:names:tc:xliff:document:2.0"
        ns = {"xliff": ns_uri}

        filename = os.path.basename(file)
        parts = filename.split(".")
        if len(parts) < 3:
            raise ValueError(f"Cannot extract language from filename: {filename}")
        target_language = parts[-2]

        tree = ET.parse(file)
        root = tree.getroot()

        for segment in root.findall(".//xliff:segment", ns):
            if segment.get("state", "initial") != "initial":
                continue
            source_el = segment.find("xliff:source", ns)
            if source_el is None:
                continue
            if not XliffPlaceholders.has_text_besides_inline_elements(source_el):
                continue
            text_to_translate = XliffPlaceholders.get_text_with_tokens(source_el)

            translated_text = self.translate(text_to_translate, base_language, target_language, libre_translate_api_server).strip()
            if not TranslationPlaceholders.translation_keeps_placeholders(text_to_translate, translated_text):
                self.log.log(f'The translation of "{text_to_translate}" into "{target_language}" in "{file}" does not keep the placeholders of the source and is therefore not used: "{translated_text}"', LogLevel.Warning)
                continue

            target_el = segment.find("xliff:target", ns)
            if target_el is None:
                target_el = ET.SubElement(segment, f"{{{ns_uri}}}target")

            XliffPlaceholders.set_text_from_tokens(target_el, translated_text, source_el)
            segment.set("state", "translated")
            segment.attrib.pop("subState", None)

        XliffHelper.write_xliff2_tree(file, root)

    @GeneralUtilities.check_arguments
    def translate(self, content: str, source_language: str, target_language: str, libre_translate_api_server: str) -> str:
        """Translates text using the LibreTranslate API."""
        url = f"{libre_translate_api_server.rstrip('/')}/translate"
        if "-" in source_language:
            source_language=source_language.split("-")[0]
        if "-" in target_language:
            target_language=target_language.split("-")[0]
        payload = {
            "q": content,
            "source": source_language,
            "target": target_language,
            "format": "text"
        }
        response = requests.post(url, json=payload, timeout=30)
        response.raise_for_status()
        return response.json()["translatedText"]

    @GeneralUtilities.check_arguments
    def detect_language(self, content: str, libre_translate_api_server: str) -> str:
        """Detects the language of the given text using the LibreTranslate API."""
        url = f"{libre_translate_api_server.rstrip('/')}/detect"
        payload = {"q": content}
        response = requests.post(url, json=payload, timeout=30)
        response.raise_for_status()
        results = response.json()
        if not results:
            raise ValueError("Language detection returned no results.")
        return results[0]["language"]

    @GeneralUtilities.check_arguments
    def get_all_files_in_git_repository(self,repository_folder:str,ignore_ignored_files:bool=True,include_submodules: bool = True) -> list[str]:
        """Returns a list of all files in a git-repository."""
        cmd = ["ls-files", "--cached"]
        if ignore_ignored_files:
            cmd.append("--exclude-standard")
        if include_submodules:
            cmd.append("--recurse-submodules")
        output=self.run_program_argsasarray("git", cmd,repository_folder)
        files = [ GeneralUtilities.normalize_path("./" + line) for line in output[1].splitlines()if line.strip() ]
        return files

    @GeneralUtilities.check_arguments
    def write_file_list_for_repository(self,repository_folder:str,target_file:str="./FileList.txt",ignore_ignored_files:bool=True,include_submodules: bool = True) -> None:
        if not os.path.isabs(target_file):
            target_file=GeneralUtilities.resolve_relative_path(target_file,repository_folder)
        target_file=GeneralUtilities.normalize_path(target_file)
        files=[path.replace("\\","/") for path in self.get_all_files_in_git_repository(repository_folder,ignore_ignored_files,include_submodules)]
        GeneralUtilities.ensure_file_exists(target_file)
        GeneralUtilities.write_lines_to_file(target_file, files)

    @GeneralUtilities.check_arguments
    def get_all_commits_in_git_repository(self,repository_folder:str,include_all_heads:bool=False) -> list[str]:
        """Returns a textual visualization of all commits in a git-repository."""
        #do 'git log --reverse --all --pretty=format:"%ci | %H | %cn <%ce> | %d | %s"'
        args = ["log", "--reverse", "--pretty=format:%ci | %H | %cn <%ce> | %D | %s"]
        if include_all_heads:
            args.append("--all")
        result=self.run_program_argsasarray("git", args, repository_folder, throw_exception_if_exitcode_is_not_zero=True)
        output= result[1]
        result=output.splitlines()
        return result

    @GeneralUtilities.check_arguments
    def write_commit_list_for_repository(self,repository_folder:str,target_file:str,include_all_heads:bool=False) -> None:
        if not os.path.isabs(target_file):
            target_file=GeneralUtilities.resolve_relative_path(target_file,repository_folder)
        target_file=GeneralUtilities.normalize_path(target_file)
        commits=self.get_all_commits_in_git_repository(repository_folder, include_all_heads)
        GeneralUtilities.ensure_file_exists(target_file)
        GeneralUtilities.write_lines_to_file(target_file, commits)

    @GeneralUtilities.check_arguments
    def is_running_in_container(self) ->bool:
        """this function is based on a convention and does not do a real check."""
        return os.environ.get("ISRUNNINGINCONTAINER") == "true"

    
    @GeneralUtilities.check_arguments
    def is_running_in_build_container(self) ->bool:
        """this function is based on a convention and does not do a real check."""
        return os.environ.get("ISRUNNINGINBUILDCONTAINER") == "true"

    @GeneralUtilities.check_arguments
    def get_own_container_id(self) -> str:
        """Returns the id of the container this process runs in, so its volumes can be shared with sibling-containers
        via "docker run --volumes-from". That is required whenever this process runs in a container whose docker-socket
        is forwarded to the daemon of the host: a bind-mount of a path of this process would be resolved by that
        daemon, where the path does not exist."""
        # In mountinfo the own container-id only appears reliably in the source-path of the
        # "/etc/hostname"/"/etc/hosts"/"/etc/resolv.conf"-mounts (".../containers/<id>/..."). A plain
        # 64-hex-match there would also hit overlay-layer-hashes (which are not containers), so the
        # "containers/"-prefix must be matched explicitly.
        try:
            with open("/proc/self/mountinfo", "r", encoding="utf-8") as file_handle:
                match = re.search(r"/containers/([0-9a-f]{64})/", file_handle.read())
                if match is not None:
                    return match.group(1)
        except Exception:
            pass
        # cgroup (v1): the container-id is part of the cgroup-path; here a plain 64-hex-match is safe.
        try:
            with open("/proc/self/cgroup", "r", encoding="utf-8") as file_handle:
                match = re.search(r"[0-9a-f]{64}", file_handle.read())
                if match is not None:
                    return match.group(0)
        except Exception:
            pass
        # Fallback: the hostname equals the short container-id for containers started without an
        # explicit hostname.
        return socket.gethostname()
    
    def prepare_build_pipeline_for_gitlab(self):
        repository_folder:str=os.getcwd()
        self.__prepare_build_pipeline(repository_folder,"CI_COMMIT_REF_NAME")

    def prepare_build_pipeline_for_github(self):
        repository_folder:str=os.getcwd()
        self.assert_scbuilder_image_in_github_workflow_matches_image_definition(repository_folder)
        self.__prepare_build_pipeline(repository_folder,"GITHUB_REF_NAME")

    def __ensure_branch_is_checked_out(self,repository_folder:str,branchname_environment_variable_name:str) -> None:
        """Checks out the branch the pipeline was triggered for, because the runner checks out the commit in a detached-head-state while the versioning requires the real branch-name.
        "checkout -B" is used and not "checkout -b", because the branch already exists when the runner reuses the build-directory of a previous pipeline-run of the same branch."""
        branch_name:str=os.environ.get(branchname_environment_variable_name)
        GeneralUtilities.assert_condition(GeneralUtilities.string_has_content(branch_name), f"The environment-variable \"{branchname_environment_variable_name}\", which contains the name of the branch the pipeline runs for, is not set.")
        self.run_program_argsasarray("git",["checkout","-B",branch_name], repository_folder)

    def __prepare_build_pipeline(self,repository_folder:str,branchname_environment_variable_name:str) -> None:
        GeneralUtilities.assert_condition(self.is_running_in_build_container(), "This function should only be run in the build container.")
        self.__ensure_branch_is_checked_out(repository_folder,branchname_environment_variable_name)

        expected_image = self.__get_scbuilder_image_from_image_definition_file(repository_folder)
        GeneralUtilities.assert_condition("scbuilder:" in expected_image, f"The SCBuilder-image '{expected_image}' defined in the image-definition-file of the repository is not a valid SCBuilder-image. It must contain 'scbuilder:'.")
        if not expected_image.endswith(":latest"):
            defined_scbuilder_version = self.__get_version_of_scbuilder_image(expected_image)
            GeneralUtilities.assert_condition(defined_scbuilder_version >= ScriptCollectionCore.minimal_required_scbuilder_version, f"The SCBuilder-version {defined_scbuilder_version} defined in the image-definition-file of the repository is older than the minimal required version {ScriptCollectionCore.minimal_required_scbuilder_version}. Please update the SCBuilder-image.")

        self.run_program("update-ca-certificates")
        self.run_program_argsasarray("sh",["-c","docker buildx create --name ci-builder --driver docker-container --use 2>/dev/null || docker buildx use ci-builder"])
        self.run_program("docker","buildx inspect --bootstrap")

    @GeneralUtilities.check_arguments
    def assert_scbuilder_image_in_github_workflow_matches_image_definition(self, repository: str) -> None:
        """Asserts that the SCBuilder-image used in the GitHub-buildpipeline is the same as the one defined in the image-definition-file of the repository."""
        workflow_file = os.path.join(repository, ".github", "workflows", "buildpipeline.yml")
        GeneralUtilities.assert_file_exists(workflow_file, f"The file '{workflow_file}' does not exist.")
        expected_image = self.__get_scbuilder_image_from_image_definition_file(repository)
        used_images = re.findall(r"^\s*image:\s*[\"']?(\S*scbuilder:\S+?)[\"']?\s*$", GeneralUtilities.read_text_from_file(workflow_file), re.IGNORECASE | re.MULTILINE)
        GeneralUtilities.assert_condition(1==len(used_images), f"No SCBuilder-image found in '{workflow_file}'.")
        used_image = used_images[0]
        GeneralUtilities.assert_condition(used_image == expected_image, f"The SCBuilder-image '{used_image}' used in '{workflow_file}' does not match the image '{expected_image}' defined in the image-definition-file of the repository.")

    @GeneralUtilities.check_arguments
    def __get_version_of_scbuilder_image(self, image: str) -> Version:
        """Returns the version of a SCBuilder-image-address including tag (example: "aniondev/scbuilder:v1.2.5" results in the version 1.2.5)."""
        version_match = re.search(r"\d+(\.\d+)+", image.split(":")[-1])
        GeneralUtilities.assert_condition(version_match is not None, f"The SCBuilder-image '{image}' does not contain a version-string.")
        return Version(version_match.group(0))

    @GeneralUtilities.check_arguments
    def __get_scbuilder_image_from_image_definition_file(self, repository: str) -> str:
        """Returns the SCBuilder-image (address including tag) as defined in the image-definition-file of the repository."""
        image_definition_file = os.path.join(repository, ".ScriptCollection", "OCIImages", "ImageDefinition.csv")
        GeneralUtilities.assert_file_exists(image_definition_file, f"The file '{image_definition_file}' does not exist.")
        for line in [line.split(";") for line in GeneralUtilities.read_nonempty_lines_from_file(image_definition_file)[1:]]:#the first line is the header-line
            if line[0].lower() == "scbuilder":
                return f"{line[1]}:{line[2]}"
        raise ValueError(f"No SCBuilder-image defined in '{image_definition_file}'.")
