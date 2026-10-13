"""create_client(): WebApiClient if BandoBridge v2 exists, DesktopApiClient on desktop, else OfflineApiClient."""

import os

from core.config import IS_WEB
from net.offline_client import OfflineApiClient


def create_client():
    try:
        if IS_WEB:
            from net import js

            if js.bridge_version() == "2":
                from net.web_client import WebApiClient

                return WebApiClient()
            print("[net] BandoBridge v2 not found: offline")
            return OfflineApiClient()
        if os.environ.get("BANDO_OFFLINE") == "1":
            return OfflineApiClient()
        from net.desktop_client import DesktopApiClient

        return DesktopApiClient()
    except Exception as exc:
        print("[net] client detection failed:", exc)
        return OfflineApiClient()
