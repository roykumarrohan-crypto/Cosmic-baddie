import asyncio
import inspect
import io
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch
from urllib.parse import parse_qs, urlsplit

import discord as d
from aiohttp.test_utils import TestClient, TestServer
from discord.ext import commands

from cosmic.core import Refused, allowed, hierarchy, period, safe_role
from cosmic.levels import level
from cosmic.moderation import FILTERS, match
from cosmic.music import Player
from cosmic.security import violation
from cosmic.settings import OPTIONS, change, permission
from cosmic.setup import Wizard
from cosmic.store import Store, restore
from cosmic.utility import calculate
from cosmic.web import COOKIE, application
from main import Cosmic


class BotTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        b = self.b = Cosmic()
        self.db = b.store = await Store(self.path / "test.db").open()
        self.addAsyncCleanup(self.db.db.close)
        await b.load_modules()
        self.reg = b.registry
        self.g = g = NS(
            id=100,
            owner_id=1,
            name="Guild",
            member_count=3,
            me=Mock(id=42, top_role=10),
            get_channel=Mock(return_value=None),
            default_role=NS(id=100, permissions=d.Permissions.none()),
            get_role=lambda rid: NS(id=rid, permissions=d.Permissions.none()),
        )
        self.owner = NS(
            id=1, guild=g, roles=[], guild_permissions=d.Permissions.all(), top_role=20
        )
        self.member = NS(
            id=2,
            guild=g,
            roles=[NS(id=7)],
            guild_permissions=d.Permissions.none(),
            top_role=3,
        )
        self.ch = NS(id=5, guild=g, permissions_for=lambda u: u.guild_permissions)
        g.get_member = lambda uid: {1: self.owner, 2: self.member}.get(uid)
        self.ctx = NS(
            bot=b,
            author=self.owner,
            guild=g,
            channel=self.ch,
            interaction=NS(response=NS(defer=AsyncMock())),
            send=AsyncMock(),
            prefix="/",
        )

    async def test_registration_and_both_dispatch_styles(self):
        b = self.b
        self.assertLessEqual(len(b.tree.get_commands()), 100)
        self.assertGreaterEqual(len(self.reg), 309)
        for root in b.tree.get_commands():
            self.assertFalse(root.to_dict(b.tree)["dm_permission"])
            self.assertLessEqual(len(getattr(root, "commands", [])), 25)
        slash = {
            x.qualified_name
            for x in b.tree.walk_commands()
            if isinstance(x, d.app_commands.Command)
        }
        prefix = {
            x.qualified_name
            for x in b.walk_commands()
            if not isinstance(x, commands.Group)
        }
        self.assertEqual(slash, prefix)
        self.assertEqual(slash, set(b.registry))
        for p, s in self.reg.items():
            cmd = b.get_command(p)
            self.assertEqual(
                list(cmd.clean_params), [x.name for x in cmd.app_command.parameters], p
            )
            self.assertEqual(
                [k for k, v in s.args.items() if v.default is not None],
                [x.name for x in cmd.app_command.parameters if x.required],
                p,
            )
            kwargs = {k: object() for k in s.args}
            inspect.signature(s.handler).bind(self.ctx, p, **kwargs)
            with patch.object(s, "handler", AsyncMock()) as f:
                self.ctx.command = cmd
                self.ctx.interaction = None
                b.cool.clear()
                await cmd.callback(self.ctx, *kwargs.values())
                f.assert_awaited_once_with(self.ctx, p, **kwargs)
                self.ctx.interaction = NS(response=NS(defer=AsyncMock()))
                b.cool.clear()
                await cmd.app_command._do_call(self.ctx, kwargs)
                self.assertEqual(f.await_count, 2)
                f.assert_awaited_with(self.ctx, p, **kwargs)

    async def test_all_policies(self):
        m = self.member
        for path, s in self.reg.items():
            self.assertTrue(allowed(self.owner, s, {}), path)
            self.assertFalse(allowed(m, s, {}, NS(guild=NS(id=444))))
            if s.perm in ("owner", "setup"):
                m.guild_permissions = d.Permissions.all()
                self.assertFalse(allowed(m, s, {}))
                self.assertEqual(allowed(m, s, {"admins": [2]}), s.perm == "setup")
                continue
            c = {}
            permission(c, self.reg, 7, "allow", path)
            m.guild_permissions = d.Permissions.none()
            self.assertEqual(allowed(m, s, c), not s.perm, path)
            m.guild_permissions = d.Permissions.all()
            self.assertTrue(allowed(m, s, c))
            self.assertFalse(allowed(m, s, {"disabled": [s.area]}))
            self.assertFalse(allowed(m, s, {"blocked": [path]}))
            permission(c, self.reg, 8, "deny", path)
            m.roles.append(NS(id=8))
            self.assertFalse(allowed(m, s, c))
            m.roles.pop()
            permission(c, self.reg, 7, "copy", "8")
            self.assertFalse(allowed(m, s, c))
            permission(c, self.reg, 7, "reset", "")
            self.assertTrue(allowed(m, s, c))

    async def test_hierarchy(self):
        for target in [
            self.member,
            self.owner,
            self.g.me,
            NS(guild=self.g, id=3, top_role=3),
            NS(guild=self.g, id=4, top_role=12),
        ]:
            target.guild = self.g
            with self.assertRaises(Refused):
                hierarchy(self.member, target)
        hierarchy(self.owner, self.member)
        with self.assertRaises(Refused):
            hierarchy(self.owner, NS(guild=self.g, id=4, top_role=11))

        class Role(int):
            guild = self.g
            managed = False
            permissions = d.Permissions(administrator=True)

            def is_default(self):
                return False

        with self.assertRaises(Refused):
            safe_role(self.owner, Role(1))
        self.g.channels = []
        role = Role(1)
        role.permissions = d.Permissions.none()
        safe_role(self.owner, role)

    async def test_setup_resume_and_apply(self):
        ctx = self.ctx
        ctx.command = self.b.get_command("setup start")
        await ctx.command.callback(ctx)
        panel = ctx.send.await_args.kwargs["view"]
        i = NS(
            user=self.owner,
            response=NS(defer=AsyncMock()),
            followup=NS(send=AsyncMock()),
            edit_original_response=AsyncMock(),
        )
        self.b.sync_commands = AsyncMock(return_value="synced")
        self.g.create_text_channel = AsyncMock(return_value=NS(id=99))
        for action, params in [
            ("general", ["?", "hinglish", "Asia/Kolkata", "sqs", "casual"]),
            ("move", [1]),
            ("position", ["trial-moderators"]),
            ("roles", [7]),
            ("move", [1]),
            ("roles", [7]),
            ("access", ["deny", "ban"]),
            ("category", ["purge"]),
            ("move", [1]),
            ("purpose", ["welcome"]),
            ("channel", ["create"]),
            ("move", [1]),
            ("toggle", ["music"]),
            ("option", ["chatxp", "27"]),
            ("move", [1]),
        ]:
            await panel.update(i, action, *params)
            self.assertEqual(
                i.followup.send.await_count, 0, (action, i.followup.send.await_args)
            )
            self.assertEqual(self.db.config(100), {"version": 0})
            self.g.create_text_channel.assert_not_awaited()
            self.assertLessEqual(len(panel.to_components()), 5)
            panel = Wizard(
                self.b.get_cog("Setup"), self.g, 1, await self.db.get(100, "draft", 1)
            )
        self.assertEqual(panel.step, 5)
        await panel.update(i, "apply")
        c = self.db.config(100)
        self.assertEqual(c["prefix"], "?")
        self.assertIn("purge all", c["rules"]["7"]["allow"])
        self.assertIn("ban", c["rules"]["7"]["deny"])
        self.assertEqual(c["channels"]["welcome"], 99)
        self.assertEqual(c["chatxp"], 27)
        self.assertIn("music", c["disabled"])
        self.assertIsNone(await self.db.get(100, "draft", 1))
        self.b.sync_commands.assert_awaited_once()

    async def test_store_migration_resume_rollback(self):
        await self.db.put(1, "room", 2, {"owner": 3})
        await self.db.put(2, "room", 2, {"owner": 5})
        await self.db.apply(1, {"version": 0, "prefix": "!"})
        await self.db.apply(1, {"version": 1, "prefix": "*"})
        with self.assertRaises(ValueError):
            await self.db.apply(1, {"version": 1})
        bak = self.path / "copy.db"
        await self.db.backup(bak)
        dest = self.path / "restored.db"
        restore(bak, dest)
        with self.assertRaises(FileExistsError):
            restore(bak, dest)
        db = await Store(dest).open()
        self.addAsyncCleanup(db.db.close)
        self.assertEqual(db.config(1)["prefix"], "*")
        c = await db.get(1, "backup", 1)
        self.assertEqual(c["prefix"], "!")
        self.assertEqual((await db.get(1, "room", 2))["owner"], 3)
        self.assertEqual((await db.get(2, "room", 2))["owner"], 5)
        self.assertEqual(db.config(2), {"version": 0})

    async def test_purge_and_filters(self):
        m = NS(
            type=d.MessageType.default,
            pinned=False,
            content="https://discord.gg/test 😄",
            author=NS(bot=False),
            attachments=[NS(content_type="image/png", filename="sample.png")],
            embeds=[1],
            reactions=[1],
            mentions=[1],
            role_mentions=[],
            mention_everyone=False,
        )
        for k in FILTERS:
            m.author.bot = k == "bots"
            self.assertTrue(match(m, k, dict(member=m.author, keyword="TEST")), k)
            m.pinned = True
            self.assertFalse(match(m, k, {}))
            m.pinned = False
        self.assertEqual(violation(m, {"invites": True}, []), "invitation")
        self.assertEqual(violation(m, {"spam": 2}, [(0, "a"), (1, "b")]), "spam")

    async def test_warn_and_timeout(self):
        for path, kwargs in [("warn", {}), ("timeout", dict(duration="2h"))]:
            self.b.cool.clear()
            self.member.timeout = AsyncMock()
            cmd = self.ctx.command = self.b.get_command(path)
            await cmd.callback(self.ctx, member=self.member, reason="test", **kwargs)
        self.member.timeout.assert_awaited_once()
        self.assertEqual(
            [
                tuple(x)
                for x in await self.db.rows(
                    "select action,duration from cases order by id"
                )
            ],
            [("warn", 0), ("timeout", 7200)],
        )

    async def test_levels(self):
        await self.b.get_cog("Levels").award(self.member, 10, 5)
        self.assertEqual(await self.b.get_cog("Levels").totals(self.member), (10, 5))
        self.assertEqual(level(399), 1)
        self.assertEqual(level(400), 2)

    async def test_web(self):
        b = self.b
        b.get_guild = lambda gid: self.g if gid == 100 else None
        client = TestClient(
            TestServer(application(b, "https://test/callback", "secret"))
        )
        await client.start_server()
        self.addAsyncCleanup(client.close)
        r = await client.get("/guild/100")
        self.assertEqual(r.status, 403)
        r = await client.get("/login", allow_redirects=False)
        self.assertTrue(r.cookies[COOKIE]["httponly"] and r.cookies[COOKIE]["secure"])
        sid = r.cookies[COOKIE].value
        state = parse_qs(urlsplit(r.headers["Location"]).query)["state"][0]

        async def callback(state):
            return await client.get(
                "/callback?state=" + state + "&code=test",
                cookies={COOKIE: sid},
                allow_redirects=False,
            )

        self.assertEqual((await callback("wrong")).status, 403)
        b.session = Mock()
        for method, result in [
            (b.session.post, {"access_token": "local"}),
            (b.session.get, {"id": "1"}),
        ]:
            method.return_value.__aenter__ = AsyncMock(
                return_value=NS(status=200, json=AsyncMock(return_value=result))
            )
            method.return_value.__aexit__ = AsyncMock(return_value=False)
        r = await callback(state)
        self.assertEqual(r.status, 302)
        self.assertEqual((await callback(state)).status, 403)
        cookies = {COOKIE: r.cookies[COOKIE].value}
        self.assertEqual((await client.get("/guild/101", cookies=cookies)).status, 403)
        r = await client.get("/guild/100", cookies=cookies)
        self.assertEqual(r.status, 200)
        csrf = (await r.text()).split('name="csrf" value="')[1].split('"')[0]
        data = {"key": "prefix", "version": "0", "value": "?"}

        async def post():
            return await client.post(
                "/guild/100", cookies=cookies, data=data, allow_redirects=False
            )

        self.assertEqual((await post()).status, 403)
        data["csrf"] = csrf
        self.assertEqual((await post()).status, 303)
        self.assertEqual(self.db.config(100)["prefix"], "?")
        self.assertEqual((await post()).status, 409)
        self.g.owner_id = 2
        self.assertEqual((await post()).status, 403)

    async def test_durations_math_and_config(self):
        self.assertEqual(period("28d", 2419200), 2419200)
        for t in ("29d", "1.1h", "0m", "-1m", "12"):
            with self.assertRaises(Refused):
                period(t, 2419200)
        self.assertEqual(calculate("(1+3)**2"), 16)
        for exp in ("2**100000", "x.y", "1/0", "open('a')"):
            with self.assertRaises(Refused):
                calculate(exp)
        for key, (_, v, _, _) in OPTIONS.items():
            c = {}
            change(c, key, "-" if v == [] else str(v))
            self.assertEqual(c[key], v)

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requires FFmpeg")
    async def test_local_silent_audio(self):
        data = io.BytesIO()
        with wave.open(data, "wb") as wav:
            wav.setparams((1, 2, 48000, 0, "NONE", ""))
            wav.writeframes(bytes(48000))
        track = NS(read=AsyncMock(return_value=data.getvalue()))
        player = Player(queue=[track])
        self.g.voice_client = Mock()
        await self.b.get_cog("Music").advance(self.g, player)
        audio = self.g.voice_client.play.call_args.args[0]
        try:
            self.assertEqual(len(await asyncio.to_thread(audio.read)), 3840)
        finally:
            audio.cleanup()

    async def test_saved_panel_and_job_after_restart(self):
        await self.db.put(
            100,
            "panel",
            555,
            dict(channel=5, actions=[["ticket open", {"category": "General support"}]]),
        )
        await self.db.put(
            100,
            "job",
            "key",
            dict(
                type="reminder", channel=5, user=2, text="test", due=1, state="pending"
            ),
        )
        b = Cosmic()
        b.store = await Store(self.db.path).open()
        self.addAsyncCleanup(b.store.db.close)
        await b.load_modules()
        b._connection.user = NS(id=42)
        message = NS(
            id=555, author=b.user, guild=self.g, channel=self.ch, _state=b._connection
        )
        i = NS(
            guild=self.g,
            channel_id=5,
            user=self.member,
            type=d.InteractionType.component,
            data={"custom_id": "ck:0"},
            message=message,
            response=NS(defer=AsyncMock()),
        )
        with patch.object(b.registry["ticket open"], "handler", AsyncMock()) as handler:
            await b.get_cog("Panels").on_interaction(i)
            handler.assert_awaited_once()
            self.assertEqual(
                handler.await_args.kwargs, dict(category="General support")
            )
        self.g.get_channel_or_thread = lambda cid: self.ch
        self.member.send = AsyncMock()
        await asyncio.gather(*(b.get_cog("Community").tick(self.g) for _ in range(2)))
        self.member.send.assert_awaited_once_with("Guild • test")

    async def test_real_prefix_parsing(self):
        b = self.b
        b._connection.user = NS(id=42)
        self.owner.send = AsyncMock()
        for command in ['!calculator "2 + 2"', "!setup status", "!purge bots 12"]:
            b.cool.clear()
            message = NS(
                author=self.owner,
                content=command,
                guild=self.g,
                channel=self.ch,
                _state=b._connection,
                attachments=[],
                id=1000,
            )
            ctx = await b.get_context(message)
            if command.startswith("!purge"):
                with patch.object(self.reg["purge bots"], "handler", AsyncMock()) as f:
                    await ctx.command.invoke(ctx)
                    f.assert_awaited_once_with(
                        ctx, "purge bots", limit=12, channel=None, reason=None
                    )
            else:
                await ctx.command.invoke(ctx)
        self.assertEqual(self.owner.send.await_args_list[0].args[0], "4")
        self.assertIn("Version 0", self.owner.send.await_args_list[1].args[0])

    async def test_setup_permissions_and_stale_draft(self):
        draft = {"step": 5, "settings": {"version": 0, "prefix": "?"}}
        await self.db.put(100, "draft", 1, draft)
        view = Wizard(self.b.get_cog("Setup"), self.g, 1, draft)
        interaction = NS(
            user=self.member,
            response=NS(defer=AsyncMock()),
            followup=NS(send=AsyncMock()),
        )
        await view.update(interaction, "apply")
        self.assertEqual(self.db.config(100)["version"], 0)
        interaction.user = self.owner
        await self.db.apply(100, {"version": 0, "prefix": "#"})
        await view.update(interaction, "apply")
        self.assertEqual(self.db.config(100)["prefix"], "#")
        self.assertEqual(interaction.followup.send.await_count, 2)

    async def test_audit_no_actor_never_punished(self):
        security = self.b.get_cog("Security")
        security.act = AsyncMock(return_value="ban")
        entry = NS(
            id=456,
            guild=self.g,
            created_at=d.utils.utcnow(),
            action=d.AuditLogAction.ban,
            user_id=None,
            target=NS(id=10),
        )
        await self.db.apply(100, {"version": 0, "bans": 1, "response": "ban"})
        await security.on_audit_log_entry_create(entry)
        security.act.assert_not_awaited()
        self.assertIn(
            "incomplete evidence", (await self.db.get(100, "incident", 456))["event"]
        )
        entry.id = 457
        entry.user_id = 2
        await security.on_audit_log_entry_create(entry)
        await security.on_audit_log_entry_create(entry)
        security.act.assert_awaited_once()
