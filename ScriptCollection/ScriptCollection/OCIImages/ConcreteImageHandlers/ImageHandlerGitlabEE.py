from ..AbstractGitlabImageHandler import AbstractGitlabImageHandler

class ImageHandlerGitlabEE(AbstractGitlabImageHandler):
    """Handles the tags of GitLab ee, for example "18.5.1-ee.0"."""

    def _protected_get_edition(self)->str:
        return "ee"
