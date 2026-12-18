import os
import requests
from dotenv import load_dotenv

load_dotenv()

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
BASE_URL = "https://api.github.com"

headers = {
    "Accept": "application/vnd.github+json"
}

if GITHUB_TOKEN:
    headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"


def get_issue(owner, repo, issue_number):

    url = f"{BASE_URL}/repos/{owner}/{repo}/issues/{issue_number}"

    response = requests.get(
        url, headers=headers, timeout=30
    )

    response.raise_for_status()

    data = response.json()

    return {
        "title": data["title"],
        "description": data["body"],
        "state": data["state"],
        "url": data["html_url"]
    }


if __name__ == "__main__":
    owner = "Bariharsh"
    repo = "GPT-scratch"
    issue_number = 1

    try:
        issue = get_issue(owner, repo, issue_number)
        print(f"Issue Title: {issue['title']}")
        print(f"Issue Description: {issue['description']}")
        print(f"Issue State: {issue['state']}")
        print(f"Issue URL: {issue['url']}")
    except requests.exceptions.RequestException as e:
        print(f"An error occurred: {e}")