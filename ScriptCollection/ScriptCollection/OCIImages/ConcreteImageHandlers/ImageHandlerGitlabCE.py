from ..AbstractGitlabImageHandler import AbstractGitlabImageHandler

class ImageHandlerGitlabCE(AbstractGitlabImageHandler):
    """Handles the tags of GitLab ce, for example "18.5.1-ce.0"."""

    def _protected_get_edition(self)->str:
        return "ce"
