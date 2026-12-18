"""The model can select files, but never the host, repository or Git ref."""
import base64
import re
from urllib.parse import quote

import requests


def parse_issue(url):
    match = re.fullmatch(
        r"https://github\.com/([\w-]+)/([\w.-]+)/issues/([1-9]\d*)/?(?:[?#].*)?",
        url, re.ASCII,
    )
    if not match or match[2] in (".", ".."):
        raise ValueError("Expected https://github.com/OWNER/REPO/issues/123")
    return f"{match[1]}/{match[2]}".lower(), int(match[3])


def allowed(path):
    # Keep patch headers unambiguous and skip common secret files.
    parts = path.lower().split("/")
    return bool(re.fullmatch(r"[a-zA-Z0-9_./@+-]+", path)) and not any(
        p in {"", ".", "..", ".git", "id_rsa", "id_ed25519"}
        or p.startswith(".env") or p.endswith((".pem", ".key", ".p12"))
        for p in parts
    )


class GitHub:
    def __init__(self, url, token):
        self.name, self.number = parse_issue(url)
        self.headers = {"Accept": "application/vnd.github+json"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    def get(self, endpoint="", **params):
        response = requests.get(
            f"https://api.github.com/repos/{self.name}{endpoint}",
            headers=self.headers, params=params, timeout=30, allow_redirects=False,
        )
        if response.status_code != 200:
            raise RuntimeError(f"GitHub HTTP {response.status_code} for {endpoint or self.name}. "
                               "Check the URL, token permissions and rate limit.")
        return response.json()

    def snapshot(self):
        endpoint = f"/issues/{self.number}"
        issue = self.get(endpoint)
        if "pull_request" in issue:
            raise ValueError("This is a pull request. Supply an issue URL.")
        comments = self.get(endpoint + "/comments", per_page=10) if issue["comments"] else []
        branch = self.get()["default_branch"]
        commit = self.get("/commits/" + quote(branch, safe=""))
        self.sha = commit["sha"]
        tree = self.get("/git/trees/" + commit["commit"]["tree"]["sha"], recursive=1)
        self.truncated = tree.get("truncated", False)
        self.files = {
            entry["path"]: entry["sha"] for entry in tree["tree"]
            if entry["mode"] in ("100644", "100755") and entry.get("size", 0) <= 500_000
            and allowed(entry["path"])
        }
        return {
            "title": issue["title"], "body": (issue["body"] or "")[:8000],
            "comments": [(c["body"] or "")[:1000] for c in comments],
        }

    def read(self, path):
        blob = self.get("/git/blobs/" + self.files[path])
        if blob["encoding"] != "base64":
            raise ValueError("Unsupported blob encoding")
        content = base64.b64decode(blob["content"]).decode("utf-8")
        if "\x00" in content:
            raise ValueError("Binary file")
        return content

    def history(self, path):
        commits = self.get("/commits", sha=self.sha, path=path, per_page=5)
        return [c["commit"]["message"][:500] for c in commits]

    def search(self, query):
        if not re.fullmatch(r"[\w. -]{1,100}", query) or " OR " in query.upper():
            raise ValueError("Use a simple identifier or phrase")
        response = requests.get(
            "https://api.github.com/search/code", headers=self.headers,
            params={"q": f'"{query}" repo:{self.name}', "per_page": 20},
            timeout=30, allow_redirects=False,
        )
        if response.status_code != 200:
            raise ValueError("Search unavailable. Use paths instead.")
        return [i["path"] for i in response.json()["items"]
                if i["repository"]["full_name"].lower() == self.name and i["path"] in self.files]
