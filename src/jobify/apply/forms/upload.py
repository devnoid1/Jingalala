"""Permit only the employer's file-staging step during an authorized browser send.

A dry run never uses this gate. Only a verified profile PDF on a supported employer
page can open it. The employer's application POST stays blocked while filling.
"""
from pathlib import Path
from urllib.parse import urlsplit

from . import portals


class ResumeUpload:
    def __init__(self, url: str):
        self.url = url
        self.portal = portals.detect(url)
        self.path = None
        self.pending = set()
        self.used = set()
        self.failed = False

    def begin(self, path):
        self.path = Path(path)

    def _endpoint(self, req) -> str:
        if not self.path or req.method not in ("POST", "PUT") or not portals.same_hosted_posting(self.url, req.frame.url):
            return ""
        target = urlsplit(req.url)
        if target.scheme != "https" or target.username or target.password or target.port not in (None, 443):
            return ""
        media = req.headers.get("content-type", "").split(";")[0].strip()
        host = target.hostname
        if self.portal == "greenhouse" and host == "grnhse-prod-jben-us-west-2.s3.us-west-2.amazonaws.com":
            if target.path == "/" and media == "multipart/form-data" and req.method == "POST":
                return "file"
        elif self.portal == "lever" and host == urlsplit(self.url).hostname and target.path == "/parseResume":
            if req.method == "POST" and media == "multipart/form-data":
                return "parse"
        elif self.portal == "ashby":
            return self._ashby(req, target, media)
        return ""

    def _ashby(self, req, target, media):
        if (target.hostname == "jobs.ashbyhq.com" and target.path == "/api/non-user-graphql"
                and req.method == "POST" and media == "application/json"):
            data = req.post_data_json
            params = data.get("variables") or {}
            if (data.get("operationName") == "ApiCreateFileUploadHandle"
                    and params.get("filename") == self.path.name and params.get("contentLength") == self.path.stat().st_size
                    and params.get("contentType") == "application/pdf"):
                return "handle"
        if ("handle" in self.used and req.method == "POST" and media == "multipart/form-data"
                and target.hostname == "ashbyhq-infra-prd-main-app-uploaded-files-us-east-1.s3.us-east-1.amazonaws.com"
                and target.path == "/" and not target.query):
            return "file"
        if ("handle" in self.used and req.method == "PUT" and media == "application/pdf"
                and (target.hostname or "").endswith(".ashbyhq.com") and req.post_data_buffer == self.path.read_bytes()):
            return "file"
        return ""

    def allow(self, req) -> bool:
        try:
            stage = self._endpoint(req)
        except Exception:
            return False
        if not stage or stage in self.used:
            return False
        self.used.add(stage)
        self.pending.add(req)
        return True

    def completed(self, response):
        if response.request in self.pending:
            self.failed |= not response.ok
            self.pending.discard(response.request)

    def finish(self, page) -> bool:
        try:
            # An asynchronous upload may start after the input change event.
            required = "parse" if self.portal == "lever" else "file"
            for _ in range(100):
                page.wait_for_timeout(100)
                if self.failed:
                    return False
                if not self.pending and required in self.used:
                    return True
            return False
        finally:
            self.path = None
