# Cosmic Ki Baddie V2

A multi-server Discord bot for Side Quest Studio. One Python process runs the Discord client, the scheduler and an optional OAuth dashboard. Settings, moderation history, panels and jobs live in SQLite.

**Release status** • Development build tested offline with Python 3.12 and discord.py 2.7.1. Live Discord, OAuth, streaming notifications, hosting and voice transport still need staging validation. The supplied repository contained only a README. No legacy bot or database was available.

[319 command paths](COMMANDS.md) · [Build plan and audit](ROADMAP.md) · [Environment template](.env.example)

## Start on a test server

1. Create a dedicated application at the [Discord Developer Portal](https://discord.com/developers/applications). Under Bot, enable Server Members, Presence and Message Content intents. Keep the bot token private. Use the bot token for DISCORD_TOKEN. An OAuth client secret is a separate value.
2. Install to a disposable server with the bot and applications.commands scopes. Grant only permissions needed for enabled modules. Put the bot role above the members and roles it should manage. Use a separate development bot since sync replaces the application's registered commands in the target scope.
3. Use Python 3.12 with FFmpeg and libopus for audio. On Windows install a time zone database with `python -m pip install tzdata` if needed. From the project folder run the following commands.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

In PowerShell use `.venv\Scripts\Activate.ps1` and `Copy-Item .env.example .env`. Enter DISCORD_TOKEN and the test server's numeric DEV_GUILD_ID in the private .env file. Run `python main.py`. The bot does not need an OAuth redirect for Discord commands.

4. As server owner run `/setup start` or `!setup`. Discord groups require a subcommand. Open the wizard again with `/setup edit` after a restart or timeout. The default prefix is `!`. Private prefix replies go to DMs. Use slash commands if DMs are closed. Quote multi-word prefix values, e.g. `!timeout @member 10m "Repeated spam"`.
5. Choose preferences and the custom or SQS preset. Select a position, then its role(s). The SQS preset suggests editable command grants when positions are selected. Review each role, configure destinations and enable features. Use **Reference** for option names and ranges in the source settings table. Check the final JSON before confirming. No channels are created until confirmation. Auto-created staff logs are hidden from everyone by default. Grant appropriate staff access yourself.
6. Use `/dashboard`, `/help`, `/access member`, `/setup export` and `/setup backups` to inspect results. After staging, use a separate production application with DEV_GUILD_ID empty for global registration. Keep SYNC_COMMANDS=1 to synchronize on startup. The wizard also requests sync with a five-minute cooldown. Never post a token, private backup or transcript to this repository.

### Refresh the SQS panels after upgrading

Use the same database and application as the running bot. Sync the commands before publishing. The bot edits the latest matching panel it has recorded in that channel. If the message or record is missing it sends a new panel.

1. Run `/ticket panel` with the public support channel and select **Tickets** in the **parent** field. The default single blue support button opens a private numbered room. Set the support team in setup or via `/ticket category` for General support. Without a selected parent, an existing category mapping takes priority, followed by an unambiguous Discord category named Tickets. Deleted mappings require staff to explicitly select a new destination.
2. Existing tickets keep their history and permissions. Staff can run `/ticket refresh` inside a ticket to install the ten controls. Unlock is for locked tickets, Reopen is for closed ones. Delete requires a closed ticket, staff confirmation and transcript delivery. Use dropdown=true for the multi-category menu.
3. Run `/voice publish` in the existing control channel. The **SQS INTERFACE** guide requires Attach Files and Embed Links. Publishing reuses matching application emojis or installs missing sqs_ icons from the bundled pack. Standard emojis appear for failed uploads. Retry publishing after resolving an upload error. Member buttons open a private Discord picker.
4. The Ban button restricts access to this room only. Permit grants access. Invite sends a room link to a member who already has access. Template accepts save, apply or clear for your per-server limit, bitrate and region. Waiting shows the configured waiting-room roster when visible to you.

### Edit the public ticket description

Run `/ticket panel channel:#support edit:true`. Click **Edit description** on the private preview. The editor starts with the existing text. Paste up to 4,000 characters including headings, emojis, Markdown and blank lines, then submit. The original message, button labels, dropdown options and private ticket destination stay in place. Only the owner and authorized setup administrators can edit.

For a quick change, supply `description` instead of `edit`. For example, `/ticket panel channel:#support description:🎫 **Need help?**\nClick the button below.` accepts literal `\n` for line breaks. This also works when creating a new panel. If several panels share a channel, include `message_id` to select one. Keep layout and parent options out of description-only edits. The bot needs Read Message History to load an existing panel.

### Permissions

| System | Bot permissions to review |
| --- | --- |
| Basic commands and panels | View Channels, Send Messages, Embed Links, Attach Files, Read Message History |
| Moderation and filtering | Manage Messages, Moderate Members, Ban Members, Kick Members, Manage Nicknames |
| Logs and security | View Audit Log, plus permissions for the selected response |
| Roles, channels, tickets and rooms | Manage Roles, Manage Channels, Move Members, Connect, Add Reactions |
| Audio, polls, TTS and emoji | Connect, Speak, Send Polls, Send TTS Messages, Create Expressions, Manage Expressions |

The owner can use `/setup authorize` to delegate setup to a specific native administrator. Revoking Administrator also removes delegated setup access. Only the owner can authorize or revoke. No secondary user receives Discord ownership or a hierarchy bypass.

Public commands are initially open. Staff actions require their native permissions. The first allow entry for a command limits it to roles with explicit allows. A deny on any held role overrides grants. Removing the last allow restores the native default. The owner retains policy control. Staff labels alone never grant Discord permissions. Command visibility in Discord's picker can differ from effective bot authorization. Use `/help` and `/access check` to inspect effective access.

For trial moderators, grant only appropriate native permissions in Discord, then use `/commandrole` with operation `allow` and commands `warn,timeout,@purge`. Add `deny` for `ban,softban,kick,@roles` where desired. Include senior roles in the allow lists too. `copy` expects the source role ID. `reset` clears policy for the selected role. Sensitive setup paths remain protected. Restrict staff roles carefully, especially roles configured for tickets, channel access, exemptions or DJ duties. Reserve self-assignable and automated roles for cosmetics. Removing an automation does not strip existing roles.

### Feature notes

- **Moderation** • Use 10m, 2h or 3d for timeouts, up to 28 days. Mute uses Discord timeout. Chat bans apply to the current channel, voice bans to the target's current room. Purge scans 1–500 messages. Supply message IDs for bounds. Confirm the matching count before deletion. Individual deletion permits older messages and can take time. Pinned messages and system messages are skipped at scan time. Snipe caching is off by default and expires after five minutes.
- **Security** • Both audit response and AutoMod start in alert mode. Set the private security destination first. Tune thresholds via `/guard` and `/filter`. Joins trigger alerts. Audit actions use an identified actor and target. Unknown actors trigger review only. Night mode halves audit thresholds from 22:00 to 06:00 local time. Lockdown restricts @everyone sending in text channels. Explicit role overrides and administrators may still speak. Recovery restores recorded lockdown settings. It cannot recreate deleted Discord resources.
- **Tickets** • Assign support roles or use `/ticket category`, then `/ticket panel`. Use multiple panels for more than 25 categories. Configure a private ticket log before closing requests. Requesters can see closed tickets for feedback. Transcripts are text exports with attachment URLs, subject to upload limits and link expiry. Removing a panel does not delete underlying tickets.
- **SQS INTERFACE** • Register each voice hub with `/voice setup` and publish `/voice publish`. Choose an optional waiting room for removed users. Enable automatic cleanup with `/preferences autoclean`. Check hub visibility and role-specific overwrites before inviting members.
- **Community** • Use `/event create` with a delay and optional reminder interval. Timers and reminders deliver by DM. Giveaways have free entry, optional role and level checks, and no paid entries. Poll choices use a vertical bar separator. YouTube follows a channel ID, Twitch follows a login. Feed polling runs every five minutes. Provide TWITCH_ID and TWITCH_SECRET for Twitch.
- **Progression and greetings** • XP uses calendar weeks starting Monday and local months. Level N starts at 100 × N² combined XP. Voice awards require at least two eligible participants at the minute check. Use `/autorole level` to assign a reward. Greeting templates accept {name}, {mention}, {server} and {count}. Preview with `/welcome preview` or `/goodbye preview`. Language and tone affect selected casual responses. Administrative reports and most command text remain in English.
- **Audio** • Join voice and attach an authorized MP3, WAV, FLAC or OGG to `/play`. Limits are 16 MiB and 30 minutes per track. Autoplay rotates completed uploads. Stay mode keeps an idle connection open while the process runs. Queue and playback state are in memory. Expired attachments must be uploaded again. Host support for outbound voice UDP is required.
- **Settings** • List values accept comma-separated IDs or phrases. Use a dash to clear. The command destination records the preferred commands channel without blocking staff actions elsewhere. A settings reset or rollback preserves delegated admins and operational data, including tickets, XP, roles, panels and jobs. It does not undo created channels. If channel creation partially succeeds, reopen the saved draft to resume and review existing channels.

## Hosting

**Railway** • Deploy this branch using the included Dockerfile and railway.toml. Mount a persistent volume at /data, writable by UID 10001. Set DISCORD_TOKEN in service variables. The image defaults DB_PATH to /data/cosmic.db. Use one replica. If the host supplies a root-owned volume, provision write access for the container user before launch. A public domain is only needed for the dashboard.

**Bot-Hosting.com** • Select a Python 3.12 environment, upload the project including the cosmic directory, install requirements.txt and set the startup file to main.py. Supply secrets through private host variables or a private .env. Keep data/ on persistent storage. Verify FFmpeg, libopus, voice UDP and optional web port availability with the host. Disable music if the host lacks these capabilities.

**Optional dashboard** • Set DISCORD_CLIENT_SECRET and OAUTH_REDIRECT to your app secret and exact public HTTPS URL ending in /callback. Register the same URI in Discord OAuth2. Expose PORT behind HTTPS. Keep access logs for the callback disabled or redact query strings at the reverse proxy. The dashboard uses identify, short-lived server-side sessions and a fresh guild membership and authorization check per request. It can change feature toggles and settings. Use Discord for role and channel selection. Signing out or restarting clears the corresponding session.

## Persistence and recovery

Run one process per database. Keep backups private. SQLite uses WAL and a versioned schema. The first launch initializes schema 1. A newer unknown schema is rejected. Use a fresh filename for each snapshot.

```sh
python -m cosmic.store backup private-backup.db
```

To restore, stop the worker. Retain the original database and any WAL/SHM siblings together. Point DB_PATH at a **new** destination in an existing directory. Then run the following command and restart using the new DB_PATH.

```sh
python -m cosmic.store restore private-backup.db
```

Discord settings rollback is separate. Run `/setup rollback` with a version and confirm the draft. Every successful settings update saves the previous version. Configuration history, incident logs and historical jobs are retained locally. Plan appropriate retention and backup access for your community. The scheduler serializes work within one process. A crash between an external send and the database write can repeat a delivery.

## Verification before launch

```sh
python -m unittest -v
python main.py --docs
```

Offline tests compare all 319 leaf paths across both registries, mock both dispatch styles, check permission rules, run the setup wizard with mocked Discord objects, simulate restarts and test an OAuth flow against a local test server with mocked Discord endpoints. The FFmpeg check uses silence. These checks do not exercise every real Discord operation.

- In two private test guilds, verify sync, prefix changes, owner delegation, conflicting grants, peer and higher-ranked targets, and isolation of exports.
- Confirm purge counts on old, recent and pinned messages. Test warn, timeout, undo, report privacy and alert-only audit behavior before enabling stronger responses.
- Restart with an open ticket, a published panel, a pending reminder and an empty temporary room. Check cleanup, transcript privacy, scores and delivery.
- Test voice playback, skipping and reconnection on the actual host. Verify Twitch and YouTube notifications, OAuth login and access revocation with the deployed URL.
- Restore a private backup to a different path and inspect data before relying on it.

References • [Discord application commands](https://docs.discord.com/developers/interactions/application-commands) · [Permissions](https://docs.discord.com/developers/topics/permissions) · [OAuth2](https://docs.discord.com/developers/topics/oauth2) · [discord.py hybrid commands](https://discordpy.readthedocs.io/en/stable/ext/commands/commands.html)
