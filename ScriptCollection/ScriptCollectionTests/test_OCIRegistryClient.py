import unittest
import requests
from ..ScriptCollection.OCIImages.OCIRegistryClient import OCIRegistryClient
from ..ScriptCollection.ScriptCollectionCore import ScriptCollectionCore
from ..ScriptCollection.SCLog import LogLevel


class FakeResponse(requests.Response):
    """A response which is created by the testcase instead of being received from a server."""

    def __init__(self, status_code: int, json_content: dict, headers: dict[str, str] = None, next_url: str = None):
        super().__init__()
        self.status_code = status_code
        self.__json_content = json_content
        self.headers.update(headers or {})
        self.__links = {} if next_url is None else {"next": {"url": next_url}}

    @property
    def links(self) -> dict:
        return self.__links

    def json(self, **kwargs) -> dict:
        return self.__json_content


def create_registry_client(responses: dict[str, FakeResponse], credentials: list[tuple[str, str, str]]) -> tuple[OCIRegistryClient, list[tuple[str, str]]]:
    """Returns an OCIRegistryClient whose requests are answered by the given responses (key: url) instead of a server, because a
    testcase must not communicate with a server. A request to a url which already has an "Authorization"-header is answered by the
    response with the key "<url> (authorized)" if available.
    Returns the client and the list of the sent requests (as url and authorization-header)."""
    sc = ScriptCollectionCore()
    sc.log.loglevel = LogLevel.Quiet
    setattr(sc, "get_docker_registry_credentials_from_environment_variables", lambda: credentials)
    result = OCIRegistryClient(sc)
    sent_requests: list[tuple[str, str]] = []

    def send_request(method: str, url: str, authorization_header: str, accept: str) -> FakeResponse:  # pylint: disable=unused-argument
        sent_requests.append((url, authorization_header))
        if authorization_header is not None and f"{url} (authorized)" in responses:
            return responses[f"{url} (authorized)"]
        return responses[url]
    setattr(result, "send_request", send_request)
    return (result, sent_requests)


class OCIRegistryClientTests(unittest.TestCase):

    def test_registry_address_is_split_like_docker_does_it(self) -> None:
        # arrange
        registry_client = create_registry_client({}, [])[0]

        # act & assert
        self.assertEqual(("docker.io", "library/debian"), registry_client.split_registry_address("docker.io/library/debian"))
        self.assertEqual(("docker.io", "library/debian"), registry_client.split_registry_address("docker.io/debian"))
        self.assertEqual(("docker.io", "library/debian"), registry_client.split_registry_address("debian"))
        self.assertEqual(("docker.io", "aniondev/scbuilder"), registry_client.split_registry_address("aniondev/scbuilder"))
        self.assertEqual(("ghcr.io", "betterleaks/betterleaks"), registry_client.split_registry_address("ghcr.io/betterleaks/betterleaks"))
        self.assertEqual(("myregistry.example.com:5000", "debian"), registry_client.split_registry_address("myregistry.example.com:5000/debian"))
        self.assertEqual(("localhost", "debian"), registry_client.split_registry_address("localhost/debian"))

    def test_anonymous_bearer_token_is_requested_and_all_pages_are_read(self) -> None:
        # arrange
        first_page_url = "https://ghcr.io/v2/betterleaks/betterleaks/tags/list?n=1000"
        second_page_url = "https://ghcr.io/v2/betterleaks/betterleaks/tags/list?last=v1.4.1&n=1000"
        token_url = "https://ghcr.io/token?service=ghcr.io&scope=repository%3Abetterleaks%2Fbetterleaks%3Apull"
        responses = {
            first_page_url: FakeResponse(401, {}, {"WWW-Authenticate": 'Bearer realm="https://ghcr.io/token",service="ghcr.io",scope="repository:betterleaks/betterleaks:pull"'}),
            f"{first_page_url} (authorized)": FakeResponse(200, {"tags": ["v1.4.0", "v1.4.1"]}, next_url="/v2/betterleaks/betterleaks/tags/list?last=v1.4.1&n=1000"),
            token_url: FakeResponse(200, {"token": "abc"}),
            second_page_url: FakeResponse(200, {"tags": ["v1.5.0"]}),
        }
        registry_client, sent_requests = create_registry_client(responses, [])

        # act
        actual_result = registry_client.get_tags("ghcr.io/betterleaks/betterleaks", None)

        # assert
        self.assertEqual(["v1.4.0", "v1.4.1", "v1.5.0"], actual_result)
        self.assertEqual([(first_page_url, None), (token_url, None), (first_page_url, "Bearer abc"), (second_page_url, "Bearer abc")], sent_requests)

    def test_docker_hub_is_accessed_using_its_api_host(self) -> None:
        # arrange
        url = "https://registry-1.docker.io/v2/library/debian/tags/list?n=1000"
        registry_client, sent_requests = create_registry_client({url: FakeResponse(200, {"tags": ["13.4-slim"]})}, [])

        # act
        actual_result = registry_client.get_tags("docker.io/library/debian", None)

        # assert
        self.assertEqual(["13.4-slim"], actual_result)
        self.assertEqual([(url, None)], sent_requests)

    def test_defined_credentials_are_used_for_basic_authentication(self) -> None:
        # arrange
        url = "https://myregistry.example.com/v2/debian/tags/list?n=1000"
        responses = {
            url: FakeResponse(401, {}, {"WWW-Authenticate": 'Basic realm="Registry"'}),
            f"{url} (authorized)": FakeResponse(200, {"tags": ["13.4-slim"]}),
        }
        registry_client, sent_requests = create_registry_client(responses, [("myregistry.example.com", "user", "password")])

        # act
        actual_result = registry_client.get_tags("myregistry.example.com/debian", None)

        # assert
        self.assertEqual(["13.4-slim"], actual_result)
        self.assertEqual((url, "Basic dXNlcjpwYXNzd29yZA=="), sent_requests[1])

    def test_basic_authentication_without_defined_credentials_fails(self) -> None:
        # arrange
        url = "https://myregistry.example.com/v2/debian/tags/list?n=1000"
        registry_client = create_registry_client({url: FakeResponse(401, {}, {"WWW-Authenticate": 'Basic realm="Registry"'})}, [])[0]

        # act & assert
        with self.assertRaises(Exception):
            registry_client.get_tags("myregistry.example.com/debian", None)

    def test_platforms_of_an_image_index_are_returned_normalized_and_without_attestations(self) -> None:
        # arrange
        url = "https://myregistry.example.com/v2/alpine/manifests/3.23.2"
        image_index = {"manifests": [
            {"digest": "sha256:a", "platform": {"os": "linux", "architecture": "amd64"}},
            {"digest": "sha256:b", "platform": {"os": "unknown", "architecture": "unknown"}, "annotations": {"vnd.docker.reference.type": "attestation-manifest"}},
            {"digest": "sha256:c", "platform": {"os": "linux", "architecture": "arm64", "variant": "v8"}},
            {"digest": "sha256:d", "platform": {"os": "linux", "architecture": "arm", "variant": "v7"}},
        ]}
        responses = {
            url: FakeResponse(401, {}, {"WWW-Authenticate": 'Basic realm="Registry"'}),
            f"{url} (authorized)": FakeResponse(200, image_index),
        }
        registry_client, sent_requests = create_registry_client(responses, [])

        # act
        actual_result = registry_client.get_platforms("myregistry.example.com/alpine", "3.23.2", ("user", "password"))

        # assert
        self.assertEqual(["linux/amd64", "linux/arm/v7", "linux/arm64"], actual_result)
        self.assertEqual((url, "Basic dXNlcjpwYXNzd29yZA=="), sent_requests[1])

    def test_platform_of_a_single_platform_image_is_read_from_its_configuration(self) -> None:
        # arrange
        manifest_url = "https://registry-1.docker.io/v2/aniondev/scbuilder/manifests/v1.2.13"
        configuration_url = "https://registry-1.docker.io/v2/aniondev/scbuilder/blobs/sha256:config"
        responses = {
            manifest_url: FakeResponse(200, {"config": {"digest": "sha256:config"}, "layers": []}),
            configuration_url: FakeResponse(200, {"os": "linux", "architecture": "amd64"}),
        }
        registry_client = create_registry_client(responses, [])[0]

        # act
        actual_result = registry_client.get_platforms("docker.io/aniondev/scbuilder", "v1.2.13", None)

        # assert
        self.assertEqual(["linux/amd64"], actual_result)

    def test_platforms_are_normalized_like_docker_does_it(self) -> None:
        # act & assert
        self.assertEqual("linux/arm64", OCIRegistryClient.normalize_platform("linux/arm64/v8"))
        self.assertEqual("linux/arm64", OCIRegistryClient.normalize_platform(" Linux/ARM64 "))
        self.assertEqual("linux/arm/v7", OCIRegistryClient.normalize_platform("linux/arm/v7"))
        with self.assertRaises(ValueError):
            OCIRegistryClient.normalize_platform("amd64")

    def test_all_pages_of_the_catalog_are_read(self) -> None:
        # arrange
        first_page_url = "https://myregistry.example.com/v2/_catalog?n=1000"
        second_page_url = "https://myregistry.example.com/v2/_catalog?last=debian&n=1000"
        responses = {
            first_page_url: FakeResponse(200, {"repositories": ["alpine", "debian"]}, next_url="/v2/_catalog?last=debian&n=1000"),
            second_page_url: FakeResponse(200, {"repositories": ["nginx"]}),
        }
        registry_client = create_registry_client(responses, [])[0]

        # act
        actual_result = registry_client.get_repositories("myregistry.example.com", ("user", "password"))

        # assert
        self.assertEqual(["alpine", "debian", "nginx"], actual_result)

    def test_tags_of_a_repository_whose_tags_were_deleted_are_empty(self) -> None:
        # arrange
        url = "https://myregistry.example.com/v2/debian/tags/list?n=1000"
        registry_client = create_registry_client({url: FakeResponse(200, {"name": "debian", "tags": None})}, [])[0]

        # act
        actual_result = registry_client.get_tags("myregistry.example.com/debian", ("user", "password"))

        # assert
        self.assertEqual([], actual_result)

    def test_digest_is_read_from_the_header(self) -> None:
        # arrange
        url = "https://myregistry.example.com/v2/debian/manifests/13.8"
        registry_client = create_registry_client({url: FakeResponse(200, {}, {"Docker-Content-Digest": "sha256:abc"})}, [])[0]

        # act
        actual_result = registry_client.get_digest("myregistry.example.com/debian", "13.8", ("user", "password"))

        # assert
        self.assertEqual("sha256:abc", actual_result)

    def test_manifest_is_deleted_by_digest_with_authentication(self) -> None:
        # arrange
        url = "https://myregistry.example.com/v2/debian/manifests/sha256:abc"
        responses = {
            url: FakeResponse(401, {}, {"WWW-Authenticate": 'Basic realm="Registry"'}),
            f"{url} (authorized)": FakeResponse(202, {}),
        }
        registry_client, sent_requests = create_registry_client(responses, [])

        # act
        registry_client.delete_manifest("myregistry.example.com/debian", "sha256:abc", ("user", "password"))

        # assert
        self.assertEqual([(url, None), (url, "Basic dXNlcjpwYXNzd29yZA==")], sent_requests)

    def test_deleting_a_manifest_fails_if_the_registry_does_not_accept_it(self) -> None:
        # arrange
        url = "https://myregistry.example.com/v2/debian/manifests/sha256:abc"
        registry_client = create_registry_client({url: FakeResponse(405, {"errors": [{"code": "UNSUPPORTED"}]})}, [])[0]

        # act & assert
        with self.assertRaises(Exception):
            registry_client.delete_manifest("myregistry.example.com/debian", "sha256:abc", ("user", "password"))
