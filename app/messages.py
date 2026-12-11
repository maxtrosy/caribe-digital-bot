"""Platform-neutral message types used by the conversation engine.

The engine never talks to Meta directly: it receives an ``Incoming`` and returns
a list of outgoing messages. ``app.whatsapp`` turns those into Cloud API payloads,
and ``app.simulate`` prints them in a terminal.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# WhatsApp Cloud API limits for interactive messages
LIST_MAX_ROWS = 10
ROW_TITLE_MAX = 24
ROW_DESC_MAX = 72
BUTTON_TEXT_MAX = 20
REPLY_BUTTONS_MAX = 3
BODY_MAX = 1024
TEXT_MAX = 4096


@dataclass(frozen=True)
class Incoming:
    wa_id: str  # sender phone number, digits only
    text: str = ""  # free text typed by the user
    choice_id: str = ""  # id of a tapped list row / reply button
    profile_name: str = ""
    message_id: str = ""


@dataclass(frozen=True)
class Text:
    body: str


@dataclass(frozen=True)
class Option:
    id: str
    title: str
    description: str = ""


@dataclass(frozen=True)
class ListMenu:
    body: str
    button: str
    options: list[Option] = field(default_factory=list)
    section_title: str = "Opciones"


@dataclass(frozen=True)
class Buttons:
    body: str
    options: list[Option] = field(default_factory=list)


Outgoing = Text | ListMenu | Buttons
