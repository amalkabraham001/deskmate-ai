
import os
import json
import time
import urllib.request
import urllib.parse
import urllib.error
import logging

API_VERSION = "2024-04-03"
ARM_URL = "https://management.azure.com"


def get_token():
    tenant = os.environ["AZURE_TENANT_ID"]

    data = urllib.parse.urlencode({
        "client_id": os.environ["AZURE_CLIENT_ID"],
        "client_secret": os.environ["AZURE_CLIENT_SECRET"],
        "scope": "https://management.azure.com/.default",
        "grant_type": "client_credentials"
    }).encode()

    request = urllib.request.Request(
        f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
        data=data,
        method="POST"
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)["access_token"]


def pool_path():
    subscription = os.environ["AZURE_SUBSCRIPTION_ID"]
    resource_group = os.environ["AZURE_RESOURCE_GROUP"]
    host_pool = os.environ["AZURE_HOST_POOL"]

    return (
        f"/subscriptions/{subscription}"
        f"/resourceGroups/{resource_group}"
        f"/providers/Microsoft.DesktopVirtualization"
        f"/hostPools/{host_pool}"
    )


def azure_request(url, token, method="GET"):
    parsed = urllib.parse.urlparse(url)

    if parsed.scheme != "https" or parsed.netloc != "management.azure.com":
        raise ValueError("Invalid Azure API endpoint")

    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        },
        method=method
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read()
        return json.loads(body) if body else {}


def get_sessions():
    token = get_token()
    target_user = os.environ["AZURE_TEST_USER_UPN"].lower()

    url = (
        f"{ARM_URL}{pool_path()}/userSessions"
        f"?api-version={API_VERSION}"
    )

    sessions = []

    while url:
        result = azure_request(url, token)

        for item in result.get("value", []):
            properties = item.get("properties", {})

            if properties.get("userPrincipalName", "").lower() == target_user:
                sessions.append({
                    "id": item["id"],
                    "name": item["name"],
                    "user": properties.get("userPrincipalName"),
                    "state": properties.get("sessionState"),
                    "created": properties.get("createTime")
                })

        url = result.get("nextLink")

    return sessions


def validate_target(target):
    resource_id = target["id"]

    prefix = pool_path() + "/sessionHosts/"

    if not resource_id.lower().startswith(prefix.lower()):
        raise ValueError("Target outside permitted host pool")

    suffix = resource_id[len(prefix):].split("/")

    if len(suffix) != 3 or suffix[1].lower() != "usersessions":
        raise ValueError("Invalid session resource")

    if any(part in ("", ".", "..") for part in suffix):
        raise ValueError("Invalid session path")

    if not target.get("created"):
        raise ValueError("Session creation time unavailable")

    token = get_token()

    url = (
        f"{ARM_URL}{resource_id}"
        f"?api-version={API_VERSION}"
    )

    current = azure_request(url, token)
    properties = current.get("properties", {})

    allowed_user = os.environ["AZURE_TEST_USER_UPN"].lower()

    if properties.get("userPrincipalName", "").lower() != allowed_user:
        raise ValueError("Session ownership validation failed")

    if properties.get("createTime") != target["created"]:
        raise ValueError("Session has changed since preparation")

    if properties.get("sessionState") != "Active":
        raise ValueError("Session is no longer active")

    return token


def prepare_logoff():
    sessions = [
        session for session in get_sessions()
        if session["state"] == "Active"
    ]

    if len(sessions) != 1:
        raise ValueError(
            "Exactly one active test user session is required"
        )

    target = sessions[0]
    validate_target(target)

    return target


def commit_logoff(target):
    if os.getenv("AVD_MODE", "mock") != "live":
        raise ValueError("Live AVD operations are disabled")

    # Revalidate ownership, session identity and state.
    token = validate_target(target)

    resource_id = target["id"]

    url = (
        f"{ARM_URL}{resource_id}"
        f"?api-version={API_VERSION}"
    )

    logging.info("Approved AVD logoff requested")

    # Execute once. Never blindly retry a destructive request.
    try:
        azure_request(url + "&force=true", token, method="DELETE")
    except Exception:
        logging.exception("Azure logoff request failed")
        return {
            "status": "unknown",
            "message": "Logoff request failed or outcome is uncertain. Check Azure before retrying."
        }

    # Verify that the original session has been removed.
    for attempt in range(10):
        time.sleep(2)

        try:
            current = azure_request(url, token)

            if current.get("properties", {}).get("createTime") != target["created"]:
                return {
                    "status": "unknown",
                    "message": "Session identity changed. Check Azure."
                }

        except urllib.error.HTTPError as error:
            if error.code == 404:
                logging.info("AVD logoff verified successfully")

                return {
                    "status": "success",
                    "message": "Real AVD logoff completed and verified."
                }

            break

        except Exception:
            break

    return {
        "status": "unverified",
        "message": "Logoff requested but session removal could not be verified."
    }
