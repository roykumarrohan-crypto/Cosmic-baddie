from pathlib import Path
from zipfile import ZipFile

import discord as d
from discord.ext import commands

from .core import Module, feature, reply, require, trusted
from .panels import publish
from .settings import setting
from .store import now

CONTROLS = dict(
    bitrate="bitrate:int",
    region="region",
    template="preset",
    invite="member:member",
    chat="",
    waiting="",
    rename="name",
    limit="limit:int",
    lock="",
    unlock="",
    hide="",
    reveal="",
    transfer="member:member",
    claim="",
    permit="member:member",
    restrict="member:member",
    disconnect="member:member",
)


ASSETS = Path(__file__).with_name("assets")
LABELS = "Lock Unlock Hide Unhide Limit Invite Ban Permit Rename Bitrate Region Template Chat Waiting Claim Transfer".split()
FALLBACK = "🔒 🔓 🙈 👁️ 👥 📨 🚫 ✅ ✏️ 🎧 🌐 📋 💬 🕒 👑 🔁".split()


async def voice_icons(bot):
    # Use only this application's emoji, never server-owned icons.
    try:
        existing = {e.name.lower(): e for e in await bot.fetch_application_emojis()}
    except d.HTTPException:
        return dict(zip(LABELS, FALLBACK, strict=True)), LABELS
    icons = {}
    missing = []
    with ZipFile(ASSETS / "icons.zip") as pack:
        for label, fallback in zip(LABELS, FALLBACK, strict=True):
            key = label.lower()
            icon = existing.get("sqs_" + key) or existing.get(key)
            if icon is None:
                try:
                    icon = await bot.create_application_emoji(
                        name="sqs_" + key, image=pack.read(key + ".png")
                    )
                except d.HTTPException:
                    missing.append(label)
            icons[label] = icon or fallback
    return icons, missing


class Voice(Module):
    def install(self):
        self.last = {}
        for k, v in CONTROLS.items():
            self.add(
                "voice",
                "voice " + k,
                "",
                k.title() + " • manage your current temporary room",
                v,
            )
        self.add(
            "voice",
            "voice setup",
            "setup",
            "Register a join-to-create hub and optional waiting room",
            "hub:voice waiting?:voice",
        )
        self.add(
            "voice", "voice remove", "setup", "Unregister a voice hub", "hub:voice"
        )
        self.add("voice", "voice hubs", "setup", "List configured hubs")
        self.add(
            "voice",
            "voice publish",
            "setup",
            "Publish the SQS INTERFACE",
            "channel?:text",
        )
        self.add("voice", "voice owner", "", "Show your room owner")

    async def handle(self, ctx, path, **kw):
        g = ctx.guild
        a = ctx.author
        cmd = path.split()[1]
        if cmd == "setup":
            hub = kw["hub"]
            require(kw["waiting"] != hub, "Choose a different waiting room.")
            await self.db.put(
                g.id, "hub", hub.id, dict(waiting=getattr(kw["waiting"], "id", None))
            )
        elif cmd == "hubs":
            return await reply(ctx, str(await self.db.items(g.id, "hub")))
        elif cmd == "remove":
            await self.db.delete(g.id, "hub", kw["hub"].id)
        elif cmd == "publish":
            ch = kw["channel"] or g.get_channel(
                self.cfg(g).get("channels", {}).get("voice") or 0
            )
            require(ch, "Select a text channel.")
            async with self.bot.locks["voice-panel"]:
                icons, missing = await voice_icons(self.bot)
                actions = {}
                for label in LABELS:
                    key = label.lower()
                    command = {"unhide": "reveal", "ban": "restrict"}.get(key, key)
                    field = CONTROLS[command].split(":")[0]
                    actions[label] = [
                        "voice " + command,
                        {"_ask": field} if field else {},
                    ]
                await publish(
                    self.db,
                    ch,
                    "SQS INTERFACE",
                    actions,
                    description="Control and customize your private voice channel.\nUse the matching buttons below to manage your room.",
                    emojis=icons,
                    columns=4,
                    image=ASSETS / "guide.png",
                    kind="voice",
                    footer="Side Quest Studio • Voice controls",
                )
                return await reply(
                    ctx,
                    "SQS INTERFACE updated in "
                    + ch.mention
                    + (
                        ". Standard emoji fallback • " + ", ".join(missing)
                        if missing
                        else "."
                    ),
                )
        else:
            async with self.bot.locks[g.id]:
                room = a.voice and a.voice.channel
                r = room and await self.db.get(g.id, "room", room.id)
                require(r, "Join a managed temporary room first.")
                if cmd == "owner":
                    return await reply(ctx, f"Room owner • <@{r['owner']}>")
                staff = trusted(a, self.cfg(g)) or any(
                    x.id in self.cfg(g).get("staffvoice", []) for x in a.roles
                )
                if cmd == "claim":
                    require(
                        all(x.id != r["owner"] for x in room.members),
                        "Owner is present.",
                    )
                    r["owner"] = a.id
                else:
                    require(
                        r["owner"] == a.id or staff, "Room owner or voice staff only."
                    )
                    m = kw.get("member")
                    if m:
                        require(m != a and not m.bot, "Choose another human.")
                        if cmd in ("restrict", "disconnect"):
                            require(
                                not trusted(m, self.cfg(g))
                                and not m.guild_permissions.administrator
                                and not any(
                                    x.id in self.cfg(g).get("staffvoice", [])
                                    for x in m.roles
                                ),
                                "Protected staff.",
                            )
                            require(g.me.top_role > m.top_role, "Member above the bot.")
                    if cmd == "rename":
                        require(
                            1 <= len(kw["name"]) <= 90
                            and now() - r.get("renamed", 0) >= 300,
                            "Use 1–90 characters and wait five minutes between renames.",
                        )
                        await room.edit(name=kw["name"])
                        r["renamed"] = now()
                    elif cmd == "bitrate":
                        require(
                            8 <= kw["bitrate"] <= g.bitrate_limit // 1000,
                            "Choose a supported bitrate in kbps.",
                        )
                        await room.edit(bitrate=kw["bitrate"] * 1000)
                    elif cmd == "region":
                        region = kw["region"].lower().strip()
                        require(
                            region == "automatic"
                            or region
                            in {
                                "us-east",
                                "us-west",
                                "us-central",
                                "us-south",
                                "europe",
                                "singapore",
                                "india",
                                "japan",
                                "brazil",
                                "sydney",
                                "hongkong",
                                "southafrica",
                                "rotterdam",
                            },
                            "Choose a supported region or automatic.",
                        )
                        await room.edit(
                            rtc_region=None if region == "automatic" else region
                        )
                    elif cmd == "template":
                        op = kw["preset"].strip().lower()
                        require(
                            op in ("save", "apply", "clear"),
                            "Choose save, apply or clear.",
                        )
                        if op == "save":
                            await self.db.put(
                                g.id,
                                "voice_template",
                                a.id,
                                dict(
                                    user_limit=room.user_limit,
                                    bitrate=room.bitrate,
                                    rtc_region=room.rtc_region,
                                ),
                            )
                        elif op == "clear":
                            await self.db.delete(g.id, "voice_template", a.id)
                        else:
                            saved = await self.db.get(g.id, "voice_template", a.id)
                            require(saved, "Save a room template first.")
                            saved["bitrate"] = min(
                                saved["bitrate"], int(g.bitrate_limit)
                            )
                            await room.edit(**saved)
                    elif cmd == "chat":
                        return await reply(
                            ctx,
                            f"[Open voice chat](https://discord.com/channels/{g.id}/{room.id})",
                        )
                    elif cmd == "waiting":
                        waiting = g.get_channel(r.get("waiting") or 0)
                        require(
                            waiting and waiting.permissions_for(a).view_channel,
                            "No accessible waiting room. Configure one with /voice setup.",
                        )
                        return await reply(
                            ctx,
                            f"{waiting.mention} • "
                            + (
                                ", ".join(member.mention for member in waiting.members)
                                or "Nobody waiting."
                            )
                            + "\nUse Permit to grant access.",
                        )
                    elif cmd == "limit":
                        require(0 <= kw["limit"] <= 99, "Use 0–99.")
                        await room.edit(user_limit=kw["limit"])
                    elif cmd == "transfer":
                        require(m in room.members, "Member must be in this room.")
                        r["owner"] = m.id
                    elif cmd in ("lock", "unlock", "hide", "reveal"):
                        ov = room.overwrites_for(g.default_role)
                        if cmd in ("lock", "unlock"):
                            ov.connect = (
                                False if cmd == "lock" else r.get("base_connect")
                            )
                        else:
                            ov.view_channel = (
                                False if cmd == "hide" else r.get("base_view")
                            )
                        await room.set_permissions(g.default_role, overwrite=ov)
                    elif cmd == "invite":
                        require(
                            room.permissions_for(m).view_channel
                            and room.permissions_for(m).connect,
                            "Use Permit first to grant access.",
                        )
                        key = ("voice_invite", g.id, a.id)
                        require(
                            now() - self.last.get(key, 0) >= 60,
                            "Wait one minute between invites.",
                        )
                        self.last[key] = now()
                        await m.send(
                            f"{a.display_name} invited you to {room.mention} in {g.name}.\nhttps://discord.com/channels/{g.id}/{room.id}"
                        )
                    elif cmd == "permit":
                        ov = room.overwrites_for(m)
                        ov.view_channel = ov.connect = True
                        await room.set_permissions(m, overwrite=ov)
                    elif cmd in ("restrict", "disconnect"):
                        if cmd == "disconnect":
                            require(m in room.members, "Member is not in this room.")
                        else:
                            await room.set_permissions(m, connect=False)
                        if m in room.members:
                            await m.move_to(g.get_channel(r.get("waiting") or 0))
                if cmd in ("transfer", "claim"):
                    previous = g.get_member(r["previous"])
                    await room.set_permissions(
                        g.get_member(r["owner"]), view_channel=True, connect=True
                    )
                    if previous and previous.id != r["owner"]:
                        await room.set_permissions(previous, overwrite=None)
                    r["previous"] = r["owner"]
                await self.db.put(g.id, "room", room.id, r)
        await reply(ctx, "SQS INTERFACE • updated.")

    @commands.Cog.listener()
    async def on_voice_state_update(self, m, before, after):
        g = m.guild
        if (
            m.bot
            or before.channel == after.channel
            or not feature(self.cfg(g), "voice")
        ):
            return
        async with self.bot.locks[g.id]:
            if before.channel:
                await self.cleanup(g, before.channel.id)
            ch = after.channel
            hub = ch and await self.db.get(g.id, "hub", ch.id)
            if not hub or not m.voice or m.voice.channel != ch:
                return
            if now() - self.last.get(m.id, 0) < 15:
                return
            self.last[m.id] = now()
            ov = {
                m: d.PermissionOverwrite(view_channel=True, connect=True),
                g.me: d.PermissionOverwrite(
                    view_channel=True,
                    connect=True,
                    manage_channels=True,
                    move_members=True,
                ),
            }
            for rid in self.cfg(g).get("staffvoice", []):
                role = g.get_role(rid)
                if role:
                    ov[role] = d.PermissionOverwrite(view_channel=True, connect=True)
            # Preserve hub visibility. A private hub must never produce a public room.
            for role, overwrite in ch.overwrites.items():
                if isinstance(role, d.Role) and role not in ov:
                    ov[role] = d.PermissionOverwrite(
                        view_channel=overwrite.view_channel, connect=overwrite.connect
                    )
            room = await g.create_voice_channel(
                m.display_name + "’s room", category=ch.category, overwrites=ov
            )
            await self.db.put(
                g.id,
                "room",
                room.id,
                dict(
                    owner=m.id,
                    previous=m.id,
                    hub=ch.id,
                    base_view=ch.overwrites_for(g.default_role).view_channel,
                    base_connect=ch.overwrites_for(g.default_role).connect,
                    **hub,
                ),
            )
            try:
                await m.move_to(room)
            except d.HTTPException:
                await self.cleanup(g, room.id)

    async def cleanup(self, g, cid):
        if not setting(self.cfg(g), "autoclean") or not await self.db.get(
            g.id, "room", cid
        ):
            return
        ch = g.get_channel(cid)
        if ch and ch.members:
            return
        if ch:
            await ch.delete(reason="Empty temporary room")
        await self.db.delete(g.id, "room", cid)

    async def tick(self, g):
        if feature(self.cfg(g), "voice"):
            async with self.bot.locks[g.id]:
                for cid in await self.db.items(g.id, "room"):
                    await self.cleanup(g, int(cid))
