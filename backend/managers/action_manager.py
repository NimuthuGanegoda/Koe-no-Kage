"""Allowlisted desktop action parser and executor for Koe-no-Kage."""

from __future__ import annotations

import datetime
import json
import logging
import os
import re
import subprocess
import webbrowser

logger = logging.getLogger(__name__)

SAFE_APP_NAME_RE = re.compile(r"^[A-Za-z0-9 ._-]{1,64}$")

# Only apps in this list can be launched. LLM output decides the *choice*
# of app but never reaches a shell, bounding prompt-injection blast radius.
ALLOWED_APPS = {
    "notepad",
    "calculator",
    "calc",
    "explorer",
    "paint",
    "chrome",
    "firefox",
    "edge",
    "terminal",
    "cmd",
}


class ActionManager:
    def __init__(self, companion_name: str = "Miko") -> None:
        self.companion_name = companion_name
        self.available_actions = {
            "open_website": self.open_website,
            "get_time": self.get_time,
            "launch_app": self.launch_app,
        }

    def get_system_prompt_addition(self) -> str:
        name = self.companion_name
        return f"""
        [System: You are an active companion assistant for Koe-no-Kage.
        If the user asks you to open a website, check the time, or launch an app,
        include an action tag at the very end of your response.
        Format: [ACTION: {{"action": "action_name", "param": "parameter"}}]
        Available actions:
        - {{"action": "open_website", "param": "url (e.g., youtube.com, github.com)"}}
        - {{"action": "get_time", "param": ""}}
        - {{"action": "launch_app", "param": "app name (e.g., notepad, calculator, firefox)"}}

        Example 1:
        User: Open youtube
        {name}: Very well, I'll pull up YouTube for you right away. [ACTION: {{"action": "open_website", "param": "youtube.com"}}]

        Example 2:
        User: What time is it?
        {name}: Let me glance at the clock for you. [ACTION: {{"action": "get_time", "param": ""}}]
        ]
        """

    def parse_and_execute(self, response_text: str):
        """Parse an embedded action tag from model output and execute it safely."""
        match = re.search(r"\[ACTION:\s*({.*?})\s*\]", response_text)
        if match:
            action_json_str = match.group(1)
            try:
                action_data = json.loads(action_json_str)
                action_name = action_data.get("action")
                param = action_data.get("param")

                clean_text = response_text.replace(match.group(0), "").strip()

                if action_name in self.available_actions:
                    logger.info("Executing action=%s param=%s", action_name, param)
                    if param:
                        result = self.available_actions[action_name](param)
                    else:
                        result = self.available_actions[action_name]()

                    return clean_text, result
                return clean_text, f"Unknown action: {action_name}"
            except Exception as exc:
                logger.error("Failed to parse or execute action: %s", exc)
                return response_text, None
        return response_text, None

    def open_website(self, url: str) -> str:
        if not url.startswith("http"):
            url = "https://" + url
        webbrowser.open(url)
        return f"Successfully opened {url} in the browser."

    def get_time(self) -> str:
        now = datetime.datetime.now().strftime("%I:%M %p")
        return f"The current system time is {now}."

    def launch_app(self, app_name) -> str:
        if not isinstance(app_name, str) or not SAFE_APP_NAME_RE.match(app_name):
            logger.warning("Rejected launch_app: invalid app name %r", app_name)
            return f"Refused to launch '{app_name}': invalid app name."

        if app_name.lower() not in ALLOWED_APPS:
            logger.warning("Rejected launch_app: %r not in allowlist", app_name)
            return f"Refused to launch '{app_name}': not in the allowed app list."

        try:
            if os.name == "nt":
                subprocess.Popen(["cmd", "/c", "start", "", app_name], shell=False)
            elif os.uname().sysname == "Darwin":
                subprocess.Popen(["open", "-a", app_name], shell=False)
            else:
                subprocess.Popen([app_name], shell=False)
            return f"Successfully launched {app_name}."
        except Exception as exc:
            return f"Failed to launch {app_name}: {exc}"
