import base64
import re
from urllib.parse import urlencode
import requests
from ..GeneralUtilities import GeneralUtilities
from ..ScriptCollectionCore import ScriptCollectionCore


class OCIRegistryClient:
    """Reads information about images from OCI-registries using the OCI-distribution-api (see
    https://github.com/opencontainers/distribution-spec/blob/main/spec.md ), which is implemented by docker-hub, ghcr.io,
    quay.io, mcr.microsoft.com and by a custom deployed docker-registry as well. So there is one implementation for all registries
    and no registry-specific api is used."""

    __sc: ScriptCollectionCore = None
    __docker_hub_address: str = "docker.io"
    __docker_hub_api_host: str = "registry-1.docker.io"
    __page_size: int = 1000
    __timeout_in_seconds: int = 30
    __accepted_manifest_media_types: str = ",".join([
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    ])

    def __init__(self, sc: ScriptCollectionCore):
        self.__sc = sc

    @GeneralUtilities.check_arguments
    def split_registry_address(self, registry_address: str) -> tuple[str, str]:
        """Splits an image-address without tag into the host of the registry and the repository inside the registry, following the
        rules of docker: the first segment is a host if it contains a "." or a ":" or if it is "localhost", otherwise the image is
        located on docker-hub. On docker-hub an image without namespace belongs to the namespace "library".
        Examples: "docker.io/debian" -> ("docker.io", "library/debian"), "aniondev/scbuilder" -> ("docker.io", "aniondev/scbuilder"),
        "myregistry.example.com:5000/debian" -> ("myregistry.example.com:5000", "debian")."""
        segments = registry_address.split("/")
        first_segment = segments[0]
        if len(segments) > 1 and ("." in first_segment or ":" in first_segment or first_segment == "localhost"):
            host = first_segment
            repository = "/".join(segments[1:])
        else:
            host = OCIRegistryClient.__docker_hub_address
            repository = registry_address
        if host == OCIRegistryClient.__docker_hub_address and "/" not in repository:
            repository = f"library/{repository}"
        return (host, repository)

    @GeneralUtilities.check_arguments
    def get_repositories(self, host: str, credentials: tuple[str, str]) -> list[str]:
        """Returns the names of all repositories of the registry with the given host (for example "myregistry.example.com") using the
        catalog-endpoint, which is implemented by a custom deployed docker-registry but usually not by public registries like docker-hub.
        A repository whose tags were all deleted is still listed.
        If credentials is None then the credentials which are defined for the registry on this machine (see get_tags) are used."""
        api_host = self.__get_api_host(host)
        if credentials is None:
            credentials = self.__get_credentials(host)
        result: list[str] = []
        url = f"https://{api_host}/v2/_catalog?n={OCIRegistryClient.__page_size}"
        authorization_header: str = None
        while url is not None:
            response, authorization_header = self.__send_authorized_request("GET", url, authorization_header, credentials, None)
            result.extend(response.json().get("repositories") or [])
            url = self.__get_url_of_next_page(api_host, response)
        return result

    @GeneralUtilities.check_arguments
    def get_tags(self, registry_address: str, credentials: tuple[str, str]) -> list[str]:
        """Returns all tags of the image which is located at the given image-address (without tag), for example
        "docker.io/library/debian" or "ghcr.io/betterleaks/betterleaks".
        If credentials is None and credentials for the registry are defined on this machine (see
        ScriptCollectionCore.get_docker_registry_credentials_from_environment_variables) then they are used, otherwise the registry is
        accessed anonymously."""
        host, repository = self.split_registry_address(registry_address)
        api_host = self.__get_api_host(host)
        if credentials is None:
            credentials = self.__get_credentials(host)
        result: list[str] = []
        url = f"https://{api_host}/v2/{repository}/tags/list?n={OCIRegistryClient.__page_size}"
        authorization_header: str = None
        while url is not None:
            response, authorization_header = self.__send_authorized_request("GET", url, authorization_header, credentials, None)
            result.extend(response.json().get("tags") or [])
            url = self.__get_url_of_next_page(api_host, response)
        return result

    @GeneralUtilities.check_arguments
    def get_digest(self, registry_address: str, tag: str, credentials: tuple[str, str]) -> str:
        """Returns the digest (for example "sha256:...") of the manifest (or image-index) of the image which is located at the given
        image-address (without tag) with the given tag.
        If credentials is None then the credentials which are defined for the registry on this machine (see get_tags) are used."""
        host, repository = self.split_registry_address(registry_address)
        if credentials is None:
            credentials = self.__get_credentials(host)
        response = self.__send_authorized_request("HEAD", f"https://{self.__get_api_host(host)}/v2/{repository}/manifests/{tag}", None, credentials, OCIRegistryClient.__accepted_manifest_media_types)[0]
        digest: str = response.headers.get("Docker-Content-Digest")
        GeneralUtilities.assert_condition(GeneralUtilities.string_has_content(digest), f"The registry did not return the digest of {registry_address}:{tag}.")
        return digest

    @GeneralUtilities.check_arguments
    def delete_manifest(self, registry_address: str, digest: str, credentials: tuple[str, str]) -> None:
        """Deletes the manifest (or image-index) with the given digest from the repository which is located at the given image-address.
        Attention: This deletes all tags which refer to this digest. The blobs are not deleted, this must be done by the garbage-collection
        of the registry. A custom deployed docker-registry supports this only if deleting is enabled (REGISTRY_STORAGE_DELETE_ENABLED=true).
        If credentials is None then the credentials which are defined for the registry on this machine (see get_tags) are used."""
        host, repository = self.split_registry_address(registry_address)
        if credentials is None:
            credentials = self.__get_credentials(host)
        response = self.__send_authorized_request("DELETE", f"https://{self.__get_api_host(host)}/v2/{repository}/manifests/{digest}", None, credentials, None)[0]
        GeneralUtilities.assert_condition(response.status_code == 202, f"Deleting {registry_address}@{digest} returned the unexpected status-code {response.status_code}.")

    @GeneralUtilities.check_arguments
    def get_platforms(self, registry_address: str, tag: str, credentials: tuple[str, str]) -> list[str]:
        """Returns the platforms (normalized, see normalize_platform, for example "linux/amd64" or "linux/arm/v7") of the image which is
        located at the given image-address (without tag) with the given tag, sorted and without duplicates.
        Attestation-manifests (which are contained in the image-index of images built with buildx) are not platforms, so they are ignored.
        If credentials is None then the credentials which are defined for the registry on this machine (see get_tags) are used."""
        host, repository = self.split_registry_address(registry_address)
        api_host = self.__get_api_host(host)
        if credentials is None:
            credentials = self.__get_credentials(host)
        response, authorization_header = self.__send_authorized_request("GET", f"https://{api_host}/v2/{repository}/manifests/{tag}", None, credentials, OCIRegistryClient.__accepted_manifest_media_types)
        manifest: dict = response.json()
        platforms: set[str] = set()
        if "manifests" in manifest:
            for child in manifest["manifests"]:
                annotations: dict = child.get("annotations") or {}
                if annotations.get("vnd.docker.reference.type") != "attestation-manifest":
                    platforms.add(OCIRegistryClient.__platform_to_string(child.get("platform") or {}))
        else:
            #a single-platform-image does not declare its platform in the manifest but in its configuration.
            response, authorization_header = self.__send_authorized_request("GET", f"https://{api_host}/v2/{repository}/blobs/{manifest['config']['digest']}", authorization_header, credentials, None)
            platforms.add(OCIRegistryClient.__platform_to_string(response.json()))
        return sorted(platforms)

    @staticmethod
    @GeneralUtilities.check_arguments
    def normalize_platform(platform: str) -> str:
        """Returns the given platform (os/architecture[/variant], for example "linux/arm64/v8") in the normalized form which docker uses
        for matching platforms: lowercase and without the default-variant "v8" of arm64 (so "linux/arm64/v8" and "linux/arm64" are the same platform)."""
        parts = platform.strip().lower().split("/")
        GeneralUtilities.assert_condition(len(parts) in (2, 3) and all(GeneralUtilities.string_has_content(part) for part in parts), f"\"{platform}\" is not a platform in the format os/architecture[/variant].")
        if len(parts) == 3 and parts[1] == "arm64" and parts[2] == "v8":
            parts = parts[:2]
        return "/".join(parts)

    @staticmethod
    def __platform_to_string(platform: dict) -> str:
        """Returns the normalized platform-string of a platform-object of the oci-image-spec (as contained in an image-index or in the configuration of an image)."""
        parts = [str(platform.get("os")), str(platform.get("architecture"))]
        if GeneralUtilities.string_has_content(platform.get("variant")):
            parts.append(platform["variant"])
        return OCIRegistryClient.normalize_platform("/".join(parts))

    @GeneralUtilities.check_arguments
    def __get_api_host(self, host: str) -> str:
        return OCIRegistryClient.__docker_hub_api_host if host == OCIRegistryClient.__docker_hub_address else host

    @GeneralUtilities.check_arguments
    def __send_authorized_request(self, method: str, url: str, authorization_header: str, credentials: tuple[str, str], accept: str) -> tuple[requests.Response, str]:
        """Sends a request and authenticates if the registry requires it. Returns the (successful) response and the authorization-header
        which can be reused for further requests with the same method to the same repository."""
        response = self.send_request(method, url, authorization_header, accept)
        if response.status_code == 401 and authorization_header is None:
            authorization_header = self.__get_authorization_header(response.headers.get("WWW-Authenticate"), credentials)
            response = self.send_request(method, url, authorization_header, accept)
        response.raise_for_status()
        return (response, authorization_header)

    @GeneralUtilities.check_arguments
    def send_request(self, method: str, url: str, authorization_header: str, accept: str) -> requests.Response:
        """Sends a request with the given http-method (for example "GET"). This is the only function of this class which communicates with a server.
        The certificates are verified as configured for the ssl-module of the current process (so an application can for example use the
        trust-store of the operating-system by calling truststore.inject_into_ssl())."""
        headers = {}
        if authorization_header is not None:
            headers["Authorization"] = authorization_header
        if accept is not None:
            headers["Accept"] = accept
        return requests.request(method, url, headers=headers, timeout=OCIRegistryClient.__timeout_in_seconds)

    @GeneralUtilities.check_arguments
    def __get_credentials(self, host: str) -> tuple[str, str]:
        """Returns (username, password) of the registry with the given host or None if no credentials are defined for it."""
        for address, username, password in self.__sc.get_docker_registry_credentials_from_environment_variables():
            if address.rstrip("/") == host:
                return (username, password)
        return None

    @GeneralUtilities.check_arguments
    def __get_authorization_header(self, authentication_challenge: str, credentials: tuple[str, str]) -> str:
        """Returns the value of the authorization-header which answers the given challenge (the WWW-Authenticate-header of a 401-response)."""
        GeneralUtilities.assert_condition(GeneralUtilities.string_has_content(authentication_challenge), "The registry requires authentication but does not tell how.")
        scheme = authentication_challenge.split(" ", 1)[0].lower()
        if scheme == "basic":
            GeneralUtilities.assert_condition(credentials is not None, "The registry requires basic-authentication but no credentials are defined for it.")
            return self.__get_basic_authorization_header(credentials)
        GeneralUtilities.assert_condition(scheme == "bearer", f"Unsupported authentication-scheme in challenge \"{authentication_challenge}\".")
        parameters = dict(re.findall(r'(\w+)="([^"]*)"', authentication_challenge))
        GeneralUtilities.assert_condition("realm" in parameters, f"No realm defined in challenge \"{authentication_challenge}\".")
        token_parameters = {key: value for key, value in parameters.items() if key in ("service", "scope")}
        token_url = f"{parameters['realm']}?{urlencode(token_parameters)}"
        token_authorization_header = None if credentials is None else self.__get_basic_authorization_header(credentials)
        response = self.send_request("GET", token_url, token_authorization_header, None)
        response.raise_for_status()
        token_data = response.json()
        token = token_data.get("token") or token_data.get("access_token")
        GeneralUtilities.assert_condition(GeneralUtilities.string_has_content(token), f"The token-service \"{parameters['realm']}\" did not return a token.")
        return f"Bearer {token}"

    @GeneralUtilities.check_arguments
    def __get_basic_authorization_header(self, credentials: tuple[str, str]) -> str:
        encoded_credentials = base64.b64encode(f"{credentials[0]}:{credentials[1]}".encode("utf-8")).decode("ascii")
        return f"Basic {encoded_credentials}"

    @GeneralUtilities.check_arguments
    def __get_url_of_next_page(self, api_host: str, response: requests.Response) -> str:
        """Returns the url of the next page of a paginated tag-list or None if the response contains the last page."""
        next_link = response.links.get("next")
        if next_link is None:
            return None
        next_url: str = next_link["url"]
        if next_url.startswith("/"):
            next_url = f"https://{api_host}{next_url}"
        return next_url
