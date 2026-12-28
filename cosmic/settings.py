import re
from copy import deepcopy
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .core import Refused, require

AREAS = "moderation purge security automod roles tickets voice levels greetings community automation notifications music utilities".split()
CHANNELS = "moderation security activity welcome goodbye tickets reports levels giveaways commands voice".split()
PRIVATE = {"moderation", "security", "activity", "tickets", "reports"}
POSITIONS = "administrators senior-moderators moderators trial-moderators support events security custom".split()
# Default, validation bounds or allowed values, description
OPTIONS = {}


def option(group, key, default, domain, desc):
    OPTIONS[key] = (group, default, domain, desc)


def numbers(group, lines):
    for line in lines.splitlines():
        key, default, lo, hi, desc = line.split(" ", 4)
        option(group, key, int(default), (int(lo), int(hi)), desc)


numbers(
    "guard",
    """raid 8 2 100 Join count for a raid alert
window 10 2 300 Seconds in the audit and join window
bans 3 1 50 Ban threshold per actor
kicks 3 1 50 Kick threshold per actor
channelsdeleted 2 1 50 Channel deletion threshold
rolesdeleted 2 1 50 Role deletion threshold
webhooks 1 1 50 Webhook creation threshold
botadds 1 1 50 Bot addition threshold
escalations 1 1 50 Dangerous permission change threshold
guardtimeout 10 1 40320 Security timeout in minutes""",
)
numbers(
    "filter",
    """spam 6 0 100 Messages per filter window, zero disables
duplicates 4 0 100 Repeated messages per window
floodwindow 6 1 120 Seconds per filter window
mentions 6 0 100 Unique mentions per message
emojis 15 0 200 Emoji limit per message
filtertimeout 5 1 40320 AutoMod timeout in minutes""",
)
numbers(
    "progress",
    """chatxp 12 0 500 Chat XP per eligible message
voicexp 5 0 500 Voice XP per eligible minute
cooldown 60 15 3600 Chat XP cooldown in seconds
multiplier 100 1 1000 XP rate in percent
minlength 6 1 500 Minimum characters for chat XP""",
)
numbers(
    "audio",
    """volume 60 1 100 Initial volume percentage
queuesize 20 1 100 Maximum pending tracks
idle 120 15 1800 Idle disconnect delay in seconds""",
)
for group, keys in {
    "guard": "night",
    "filter": "links invites attachments",
    "progress": "announce",
    "audio": "stay autoplay",
    "preferences": "dmcase dmwelcome dmtranscript autoclean snipecache",
}.items():
    for k in keys.split():
        option(
            group,
            k,
            k in ("announce", "autoclean"),
            bool,
            "Toggle "
            + {
                "night": "night watch (lower audit thresholds from 22 to 06)",
                "links": "link blocking",
                "invites": "invite blocking",
                "attachments": "all file blocking",
                "stay": "24/7 voice connection",
                "autoplay": "repeat completed tracks in rotation",
                "announce": "level up messages",
                "autoclean": "empty room deletion",
                "snipecache": "short-lived edit and deletion cache",
            }.get(k, k),
        )
for group, keys in {
    "guard": "whitelist",
    "filter": "words extensions bypassroles bypassusers bypasschannels onlychannels",
    "progress": "noxproles noxpchannels",
    "preferences": "media welcomes goodbyes staffvoice",
    "audio": "dj",
}.items():
    for k in keys.split():
        option(
            group,
            k,
            [],
            list,
            "Comma-separated "
            + ("phrases" if k in ("words", "extensions") else "Discord IDs")
            + " for "
            + k
            + " or - to clear",
        )
for group, k, values in [
    ("guard", "response", "alert timeout strip ban"),
    ("filter", "penalty", "alert delete timeout ban"),
    ("preferences", "language", "english hindi hinglish"),
    ("preferences", "tone", "professional casual"),
    ("preferences", "preset", "custom sqs"),
]:
    option(
        group,
        k,
        values.split()[0],
        values.split(),
        "Choose " + " / ".join(values.split()),
    )
for k, v, desc in [
    ("prefix", "!", "Command prefix"),
    ("timezone", "Asia/Kolkata", "IANA time zone"),
    ("welcome", "Welcome {mention} to {server}!", "Welcome description"),
    ("goodbye", "Goodbye {name}.", "Goodbye description"),
    ("welcometitle", "Welcome", "Welcome title"),
    ("goodbyetitle", "Farewell", "Goodbye title"),
    ("welcomeimage", "", "Welcome HTTPS image"),
    ("goodbyeimage", "", "Goodbye HTTPS image"),
    ("color", "9476ff", "Six-digit embed color"),
]:
    option("preferences", k, v, str, desc)


def setting(c, k):
    return c.get(k, OPTIONS[k][1])


def change(c, key, val):
    require(key in OPTIONS, "Unknown option. See the settings list.")
    _, _, domain, desc = OPTIONS[key]
    val = str(val).strip()
    if isinstance(domain, tuple):
        require(
            val.isdecimal() and domain[0] <= int(val) <= domain[1],
            f"{key} must be between {domain[0]} and {domain[1]}.",
        )
        val = int(val)
    elif domain is bool:
        require(val.lower() in ("true", "false", "on", "off"), "Use on or off.")
        val = val.lower() in ("true", "on")
    elif domain is list:
        val = [
            s.strip().lower() for s in val.split(",") if s.strip() and s.strip() != "-"
        ]
        require(len(val) <= 100, "Limit lists to 100 items.")
        if key not in ("words", "extensions"):
            require(
                all(i.isdecimal() and len(i) <= 20 for i in val),
                "Use comma-separated numeric IDs.",
            )
            val = list(map(int, val))
    elif isinstance(domain, list):
        val = val.lower()
        require(val in domain, desc)
    else:
        require(len(val) <= 1400, "Value too long.")
        if key == "timezone":
            try:
                ZoneInfo(val)
            except (ZoneInfoNotFoundError, ValueError):
                raise Refused("Use an IANA time zone such as Asia/Kolkata.") from None
        if key == "prefix":
            require(
                re.fullmatch(r"[^\s/@]{1,8}", val),
                "Use 1–8 characters without /, @ or whitespace.",
            )
        if key == "color":
            require(
                re.fullmatch("[0-9a-fA-F]{6}", val), "Use a hex color such as 9476ff."
            )
        if key.endswith("image"):
            require(not val or val.startswith("https://"), "Use HTTPS images.")
        if key.endswith("title"):
            require(len(val) <= 256, "Title too long.")
    c[key] = val


def permission(c, registry, role, op, value):
    rules = c.setdefault("rules", {})
    rid = str(role)
    if op == "reset":
        rules.pop(rid, None)
        return
    if op == "copy":
        require(value in rules, "Enter the source role ID with existing grants.")
        rules[rid] = deepcopy(rules[value])
        return
    require(
        op in ("allow", "deny", "remove"), "Choose allow, deny, remove, reset or copy."
    )
    paths = set()
    for token in value.lower().split(","):
        token = token.strip().lstrip("/")
        selection = {
            p
            for p, s in registry.items()
            if token in (p, "@" + s.area) and s.perm not in ("setup", "owner")
        }
        require(
            selection, "Unknown or protected command. Use @moderation for a category."
        )
        paths.update(selection)
    rule = rules.setdefault(rid, {})
    for side in ("allow", "deny"):
        rule[side] = sorted(
            (set(rule.get(side, [])) - paths) | (paths if side == op else set())
        )


def toggle(c, key):
    require(key in AREAS, "Unknown feature.")
    disabled = c.setdefault("disabled", [])
    if key in disabled:
        disabled.remove(key)
    else:
        disabled.append(key)


def suggest(c, registry, position, ids):
    presets = {
        "trial-moderators": "warn,timeout,@purge",
        "moderators": "kick,warn,timeout,untimeout,@purge",
        "senior-moderators": "@moderation,@purge",
        "administrators": "role give,role remove,role temporary,role edit,role delete,role create,role bulkadd,role bulkremove",
        "security": "@security",
        "support": "ticket claim,ticket transfer,ticket unclaim,ticket rename,ticket add,ticket remove,ticket lock,ticket unlock,ticket refresh,ticket reopen,ticket delete",
        "events": "event create,event cancel,giveaway create,giveaway schedule,giveaway end,giveaway reroll,giveaway cancel",
    }
    if position in presets:
        for rid in ids:
            permission(c, registry, rid, "allow", presets[position])
