# Cosmic Ki Baddie command reference

Use / or your server prefix. In prefix mode quote multi-word arguments and supply optional arguments in order. ID arguments are text. Setup requires the owner or an explicitly authorized Discord administrator. Grants are additional restrictions.

## Automation

Usage | Required Discord permission | Description
---|---|---
`/autoreact list` | setup | List autoreact by keyword
`/autoreact remove <keyword (str)>` | setup | Remove autoreact by keyword
`/autoreact set <keyword (str)> <value (str)>` | setup | Set autoreact by keyword
`/autoresponse list` | setup | List autoresponse by keyword
`/autoresponse remove <keyword (str)>` | setup | Remove autoresponse by keyword
`/autoresponse set <keyword (str)> <value (str)>` | setup | Set autoresponse by keyword

## Community

Usage | Required Discord permission | Description
---|---|---
`/announce <channel (TextChannel)> <text (str)>` | manage_messages | Publish a custom announcement
`/event cancel <code (str)>` | manage_events | Cancel event
`/event create <delay (str)> <text (str)> [remind (str)]` | manage_events | Create event with optional advance reminder
`/event list` | manage_events | List event
`/giveaway cancel <code (str)>` | manage_events | Cancel a giveaway
`/giveaway create <duration (str)> <prize (str)> [winners (int)] [role (Role)] [level (int)]` | manage_events | Start a free giveaway, optionally requiring a role or level
`/giveaway end <code (str)>` | manage_events | Finish and draw now
`/giveaway enter <code (str)>` | Member | Enter a running giveaway
`/giveaway leave <code (str)>` | Member | Withdraw an entry
`/giveaway list` | Member | List scheduled and active giveaways
`/giveaway reroll <code (str)>` | manage_events | Pick new eligible winners
`/giveaway schedule <delay (str)> <duration (str)> <prize (str)> [winners (int)] [role (Role)] [level (int)]` | manage_events | Schedule a free giveaway
`/poll <question (str)> <choices (str)> [hours (int)]` | Member | Start a poll with 2–10 choices separated by a vertical bar
`/reminder cancel <code (str)>` | Member | Cancel reminder
`/reminder create <delay (str)> <text (str)>` | Member | Create reminder
`/reminder list` | Member | List reminder
`/report <member (Member)> <reason (str)>` | Member | Send a private report to configured staff
`/timer cancel <code (str)>` | Member | Cancel timer
`/timer create <delay (str)> <text (str)>` | Member | Create timer
`/timer list` | Member | List timer

## Configuration

Usage | Required Discord permission | Description
---|---|---
`/access admins` | setup | Show authorized administrators
`/access category <area (str)>` | setup | Show command policies within a category
`/access check <member (Member)> <command (str)> [channel (TextChannel)]` | setup | Check a member's access to a path
`/access disabled` | setup | Show disabled features and blocked paths
`/access member <member (Member)> [channel (TextChannel)]` | setup | Export allowed paths for a member
`/access role <role (Role)>` | setup | Preview guild-level access with one role
`/access rules <role (Role)>` | setup | Inspect explicit grants and restrictions
`/access staff` | setup | Show assigned staff positions
`/audio autoplay <value (bool)>` | setup | Toggle repeat completed tracks in rotation
`/audio dj <value (str)>` | setup | Comma-separated Discord IDs for dj or - to clear
`/audio idle <value (int)>` | setup | Idle disconnect delay in seconds
`/audio queuesize <value (int)>` | setup | Maximum pending tracks
`/audio stay <value (bool)>` | setup | Toggle 24/7 voice connection
`/audio volume <value (int)>` | setup | Initial volume percentage
`/commandrole <role (Role)> <operation (str)> [commands (str)]` | setup | Edit a role allow or deny list, copy or reset access
`/dashboard` | setup | Inspect server features, permissions and open setup
`/destination activity [channel (TextChannel)]` | setup | Set or clear the activity destination
`/destination commands [channel (TextChannel)]` | setup | Set or clear the commands destination
`/destination giveaways [channel (TextChannel)]` | setup | Set or clear the giveaways destination
`/destination goodbye [channel (TextChannel)]` | setup | Set or clear the goodbye destination
`/destination levels [channel (TextChannel)]` | setup | Set or clear the levels destination
`/destination moderation [channel (TextChannel)]` | setup | Set or clear the moderation destination
`/destination reports [channel (TextChannel)]` | setup | Set or clear the reports destination
`/destination security [channel (TextChannel)]` | setup | Set or clear the security destination
`/destination tickets [channel (TextChannel)]` | setup | Set or clear the tickets destination
`/destination voice [channel (TextChannel)]` | setup | Set or clear the voice destination
`/destination welcome [channel (TextChannel)]` | setup | Set or clear the welcome destination
`/feature automation <enabled (bool)>` | setup | Enable or disable automation
`/feature automod <enabled (bool)>` | setup | Enable or disable automod
`/feature community <enabled (bool)>` | setup | Enable or disable community
`/feature greetings <enabled (bool)>` | setup | Enable or disable greetings
`/feature levels <enabled (bool)>` | setup | Enable or disable levels
`/feature moderation <enabled (bool)>` | setup | Enable or disable moderation
`/feature music <enabled (bool)>` | setup | Enable or disable music
`/feature notifications <enabled (bool)>` | setup | Enable or disable notifications
`/feature purge <enabled (bool)>` | setup | Enable or disable purge
`/feature roles <enabled (bool)>` | setup | Enable or disable roles
`/feature security <enabled (bool)>` | setup | Enable or disable security
`/feature tickets <enabled (bool)>` | setup | Enable or disable tickets
`/feature utilities <enabled (bool)>` | setup | Enable or disable utilities
`/feature voice <enabled (bool)>` | setup | Enable or disable voice
`/filter attachments <value (bool)>` | setup | Toggle all file blocking
`/filter bypasschannels <value (str)>` | setup | Comma-separated Discord IDs for bypasschannels or - to clear
`/filter bypassroles <value (str)>` | setup | Comma-separated Discord IDs for bypassroles or - to clear
`/filter bypassusers <value (str)>` | setup | Comma-separated Discord IDs for bypassusers or - to clear
`/filter duplicates <value (int)>` | setup | Repeated messages per window
`/filter emojis <value (int)>` | setup | Emoji limit per message
`/filter extensions <value (str)>` | setup | Comma-separated phrases for extensions or - to clear
`/filter filtertimeout <value (int)>` | setup | AutoMod timeout in minutes
`/filter floodwindow <value (int)>` | setup | Seconds per filter window
`/filter invites <value (bool)>` | setup | Toggle invite blocking
`/filter links <value (bool)>` | setup | Toggle link blocking
`/filter mentions <value (int)>` | setup | Unique mentions per message
`/filter onlychannels <value (str)>` | setup | Comma-separated Discord IDs for onlychannels or - to clear
`/filter penalty <value (str)>` | setup | Choose alert / delete / timeout / ban
`/filter spam <value (int)>` | setup | Messages per filter window, zero disables
`/filter words <value (str)>` | setup | Comma-separated phrases for words or - to clear
`/guard bans <value (int)>` | setup | Ban threshold per actor
`/guard botadds <value (int)>` | setup | Bot addition threshold
`/guard channelsdeleted <value (int)>` | setup | Channel deletion threshold
`/guard escalations <value (int)>` | setup | Dangerous permission change threshold
`/guard guardtimeout <value (int)>` | setup | Security timeout in minutes
`/guard kicks <value (int)>` | setup | Kick threshold per actor
`/guard night <value (bool)>` | setup | Toggle night watch (lower audit thresholds from 22 to 06)
`/guard raid <value (int)>` | setup | Join count for a raid alert
`/guard response <value (str)>` | setup | Choose alert / timeout / strip / ban
`/guard rolesdeleted <value (int)>` | setup | Role deletion threshold
`/guard webhooks <value (int)>` | setup | Webhook creation threshold
`/guard whitelist <value (str)>` | setup | Comma-separated Discord IDs for whitelist or - to clear
`/guard window <value (int)>` | setup | Seconds in the audit and join window
`/panel list` | setup | List persistent panels
`/panel remove <message_id (str)>` | setup | Remove a published interactive panel
`/preferences autoclean <value (bool)>` | setup | Toggle empty room deletion
`/preferences color <value (str)>` | setup | Six-digit embed color
`/preferences dmcase <value (bool)>` | setup | Toggle dmcase
`/preferences dmtranscript <value (bool)>` | setup | Toggle dmtranscript
`/preferences dmwelcome <value (bool)>` | setup | Toggle dmwelcome
`/preferences goodbye <value (str)>` | setup | Goodbye description
`/preferences goodbyeimage <value (str)>` | setup | Goodbye HTTPS image
`/preferences goodbyes <value (str)>` | setup | Comma-separated Discord IDs for goodbyes or - to clear
`/preferences goodbyetitle <value (str)>` | setup | Goodbye title
`/preferences language <value (str)>` | setup | Choose english / hindi / hinglish
`/preferences media <value (str)>` | setup | Comma-separated Discord IDs for media or - to clear
`/preferences prefix <value (str)>` | setup | Command prefix
`/preferences preset <value (str)>` | setup | Choose custom / sqs
`/preferences snipecache <value (bool)>` | setup | Toggle short-lived edit and deletion cache
`/preferences staffvoice <value (str)>` | setup | Comma-separated Discord IDs for staffvoice or - to clear
`/preferences timezone <value (str)>` | setup | IANA time zone
`/preferences tone <value (str)>` | setup | Choose professional / casual
`/preferences welcome <value (str)>` | setup | Welcome description
`/preferences welcomeimage <value (str)>` | setup | Welcome HTTPS image
`/preferences welcomes <value (str)>` | setup | Comma-separated Discord IDs for welcomes or - to clear
`/preferences welcometitle <value (str)>` | setup | Welcome title
`/progress announce <value (bool)>` | setup | Toggle level up messages
`/progress chatxp <value (int)>` | setup | Chat XP per eligible message
`/progress cooldown <value (int)>` | setup | Chat XP cooldown in seconds
`/progress minlength <value (int)>` | setup | Minimum characters for chat XP
`/progress multiplier <value (int)>` | setup | XP rate in percent
`/progress noxpchannels <value (str)>` | setup | Comma-separated Discord IDs for noxpchannels or - to clear
`/progress noxproles <value (str)>` | setup | Comma-separated Discord IDs for noxproles or - to clear
`/progress voicexp <value (int)>` | setup | Voice XP per eligible minute
`/setup authorize <member (Member)>` | owner | Authorize a native administrator for setup
`/setup backups` | setup | List available versions
`/setup disable <command (str)>` | setup | Disable one command path
`/setup discard` | setup | Discard your pending draft
`/setup edit` | setup | Edit a saved draft
`/setup enable <command (str)>` | setup | Enable one command path
`/setup export` | setup | Download active settings
`/setup reset` | setup | Stage default settings for review
`/setup revoke <member (Member)>` | owner | Revoke setup authorization
`/setup rollback <version (int)>` | setup | Review a previous configuration
`/setup start` | setup | Open or resume the setup wizard
`/setup status` | setup | Show current version and draft progress
`/setup sync` | setup | Synchronize application commands

## Greetings

Usage | Required Discord permission | Description
---|---|---
`/goodbye preview` | setup | Preview the configured goodbye embed
`/goodbye send <member (Member)>` | setup | Publish a goodbye embed for a member
`/welcome preview` | setup | Preview the configured welcome embed
`/welcome send <member (Member)>` | setup | Publish a welcome embed for a member

## Levels

Usage | Required Discord permission | Description
---|---|---
`/leaderboard alltime [page (int)]` | Member | Show the alltime XP leaderboard
`/leaderboard monthly [page (int)]` | Member | Show the monthly XP leaderboard
`/leaderboard weekly [page (int)]` | Member | Show the weekly XP leaderboard
`/profile [member (Member)]` | Member | View XP and level progress
`/rank [member (Member)]` | Member | View XP and level progress
`/xp chat [member (Member)]` | Member | Inspect chat points
`/xp combined [member (Member)]` | Member | Inspect combined points
`/xp grant <member (Member)> <amount (int)>` | manage_guild | Grant bonus chat XP
`/xp reset <member (Member)>` | setup | Reset a member's XP history
`/xp voice [member (Member)]` | Member | Inspect voice points

## Moderation

Usage | Required Discord permission | Description
---|---|---
`/ban <member (Member)> [reason (str)]` | ban_members | Ban • server moderation
`/chatban <member (Member)> [reason (str)]` | manage_roles | Deny sending messages in this channel
`/clearwarnings <member (Member)> [reason (str)]` | moderate_members | Clearwarnings • server moderation
`/editsnipe` | manage_messages+read_message_history | Inspect the last cached edit in this channel
`/kick <member (Member)> [reason (str)]` | kick_members | Kick • server moderation
`/lock [reason (str)]` | manage_roles | Lock • server moderation
`/modhistory <member (Member)>` | moderate_members | Modhistory • server moderation
`/mute <member (Member)> <duration (str)> [reason (str)]` | moderate_members | Apply a Discord timeout
`/nickname <member (Member)> <name (str)> [reason (str)]` | manage_nicknames | Set a nickname, or - to clear
`/reason <case_id (int)> <reason (str)>` | moderate_members | Update a case reason with an audit trail
`/slowmode <seconds (int)> [reason (str)]` | manage_channels | Slowmode • server moderation
`/snipe` | manage_messages+read_message_history | Inspect the last cached deletion in this channel
`/softban <member (Member)> [reason (str)]` | ban_members | Softban • server moderation
`/timeout <member (Member)> <duration (str)> [reason (str)]` | moderate_members | Timeout • server moderation
`/unban <user_id (str)> [reason (str)]` | ban_members | Unban • server moderation
`/unchatban <member (Member)> [reason (str)]` | manage_roles | Unchatban • server moderation
`/unlock [reason (str)]` | manage_roles | Unlock • server moderation
`/unmute <member (Member)> [reason (str)]` | moderate_members | Unmute • server moderation
`/unslowmode [reason (str)]` | manage_channels | Unslowmode • server moderation
`/untimeout <member (Member)> [reason (str)]` | moderate_members | Untimeout • server moderation
`/vcban <member (Member)> [reason (str)]` | manage_roles | Deny connection to the member's current voice channel
`/vcunban <member (Member)> [reason (str)]` | manage_roles | Restore access to the last restricted voice channel
`/warn <member (Member)> [reason (str)]` | moderate_members | Warn • server moderation
`/warnings <member (Member)>` | moderate_members | Warnings • server moderation

## Music

Usage | Required Discord permission | Description
---|---|---
`/autoplay <enabled (bool)>` | Member | Rotate completed uploads through the queue
`/clear` | Member | Clear queued audio
`/join` | Member | Connect to your voice channel
`/leave` | Member | Disconnect and clear playback
`/loop <enabled (bool)>` | Member | Repeat the current track
`/nowplaying` | Member | Show the current track
`/pause` | Member | Pause playback
`/play <track (Attachment)>` | Member | Play an authorized audio attachment • MP3, WAV, FLAC or OGG
`/queue` | Member | View upcoming audio
`/remove <position (int)>` | Member | Remove a pending track by position
`/resume` | Member | Resume playback
`/shuffle` | Member | Shuffle pending tracks
`/skip` | Member | Skip current audio
`/stop` | Member | Clear the queue and disconnect
`/volume <percent (int)>` | Member | Change volume from 1 to 100

## Notifications

Usage | Required Discord permission | Description
---|---|---
`/twitch follow <source (str)> <channel (TextChannel)>` | setup | Follow twitch upload or live alerts
`/twitch list` | setup | List twitch upload or live alerts
`/twitch remove <source (str)>` | setup | Remove twitch upload or live alerts
`/youtube follow <source (str)> <channel (TextChannel)>` | setup | Follow youtube upload or live alerts
`/youtube list` | setup | List youtube upload or live alerts
`/youtube remove <source (str)>` | setup | Remove youtube upload or live alerts

## Purge

Usage | Required Discord permission | Description
---|---|---
`/purge after <limit (int)> <after (str)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • after
`/purge all <limit (int)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • all
`/purge before <limit (int)> <before (str)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • before
`/purge between <limit (int)> <after (str)> <before (str)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • between
`/purge bots <limit (int)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • bots
`/purge contains <limit (int)> <keyword (str)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • contains
`/purge embeds <limit (int)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • embeds
`/purge emojis <limit (int)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • emojis
`/purge files <limit (int)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • files
`/purge humans <limit (int)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • humans
`/purge images <limit (int)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • images
`/purge invites <limit (int)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • invites
`/purge links <limit (int)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • links
`/purge mentions <limit (int)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • mentions
`/purge reactions <limit (int)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • reactions
`/purge user <limit (int)> <member (Member)> [channel (TextChannel)] [reason (str)]` | manage_messages+read_message_history | Preview and delete matching unpinned messages • user

## Roles

Usage | Required Discord permission | Description
---|---|---
`/autorole activity <role (Role)> <match (str)>` | setup | Set activity role using match text or level
`/autorole bot <role (Role)>` | setup | Set bot role
`/autorole game <role (Role)> <match (str)>` | setup | Set game role using match text or level
`/autorole level <role (Role)> <match (str)>` | setup | Set level role using match text or level
`/autorole list` | setup | List role automations
`/autorole member <role (Role)>` | setup | Set member role
`/autorole remove <role (Role)>` | setup | Remove a role automation
`/autorole spotify <role (Role)>` | setup | Set spotify role
`/autorole status <role (Role)> <match (str)>` | setup | Set status role using match text or level
`/autorole vanity <role (Role)> <match (str)>` | setup | Set vanity role using match text or level
`/role bulkadd <role (Role)>` | manage_roles | Add a role to eligible human members
`/role bulkremove <role (Role)>` | manage_roles | Remove a role from eligible human members
`/role create <name (str)> [preset (str)]` | manage_roles | Create a member, chat, voice or empty role
`/role delete <role (Role)>` | manage_roles | Delete an unmanaged role
`/role edit <role (Role)> <name (str)> <color (str)>` | manage_roles | Edit role name and hex color
`/role give <member (Member)> <role (Role)>` | manage_roles | Assign a basic member role
`/role info <role (Role)>` | Member | Inspect membership and permissions
`/role list` | Member | List role IDs and positions
`/role remove <member (Member)> <role (Role)>` | manage_roles | Remove a role from a member
`/role temporary <member (Member)> <role (Role)> <duration (str)>` | manage_roles | Grant a time-limited role
`/selfrole button <channel (TextChannel)> <role_ids (str)>` | setup | Post opt-in cosmetic roles using button
`/selfrole dropdown <channel (TextChannel)> <role_ids (str)>` | setup | Post opt-in cosmetic roles using dropdown
`/selfrole reaction <channel (TextChannel)> <role (Role)> <emoji (str)>` | setup | Post opt-in cosmetic roles using reaction
`/selfrole revoke <role (Role)>` | setup | Unpublish a cosmetic role
`/selfrole toggle <role_id (str)>` | Member | Toggle a published cosmetic role

## Security

Usage | Required Discord permission | Description
---|---|---
`/security incidents` | view_audit_log | Export security reports
`/security lockdown` | manage_roles+manage_channels | Restrict everyone sending in text channels
`/security recover` | manage_roles+manage_channels | Restore saved lockdown overwrites
`/security status` | view_audit_log | Show current watch settings

## Tickets

Usage | Required Discord permission | Description
---|---|---
`/ticket add <member (Member)>` | Member | Add a participant
`/ticket categories` | Member | List the available support categories
`/ticket category <name (str)> <staff (Role)> [parent (CategoryChannel)]` | setup | Set a support role and optional parent for a category
`/ticket claim` | Member | Claim this ticket as category staff
`/ticket close` | Member | Close and archive the conversation
`/ticket delete` | Member | Delete a closed ticket after saving its transcript
`/ticket feedback <stars (int)> [comment (str)]` | Member | Rate your closed ticket from 1 to 5
`/ticket list` | setup | List active tickets
`/ticket lock` | Member | Pause participant messages
`/ticket open <category (str)>` | Member | Open a private support ticket
`/ticket panel <channel (TextChannel)> [dropdown (bool)] [categories (str)] [parent (CategoryChannel)] [description (str)] [edit (bool)] [message_id (str)]` | setup | Publish a ticket panel, set its description or use edit for a multiline editor
`/ticket refresh` | Member | Update the controls in this ticket
`/ticket remove <member (Member)>` | Member | Remove a participant
`/ticket rename <name (str)>` | Member | Rename this ticket
`/ticket reopen` | Member | Reopen a ticket
`/ticket stats` | setup | Summarize ticket activity
`/ticket transcript` | Member | Download this conversation
`/ticket transfer <member (Member)>` | Member | Pass a claim to another staff member
`/ticket uncategorize <name (str)>` | setup | Remove a custom category
`/ticket unclaim` | Member | Release the current claim
`/ticket unlock` | Member | Restore messaging in a locked ticket

## Utilities

Usage | Required Discord permission | Description
---|---|---
`/afk [reason (str)]` | Member | Set AFK until you next chat
`/avatar [member (Member)]` | Member | View a member avatar
`/banner [member (Member)]` | Member | View a user banner
`/boosts` | Member | Show server boost statistics
`/botinfo` | Member | View bot runtime and command counts
`/calculator <expression (str)>` | Member | Calculate a bounded arithmetic expression
`/channelinfo [channel (TextChannel)]` | Member | Show channel metadata
`/embed create <channel (TextChannel)> <title (str)> <body (str)> [color (str)] [image (str)]` | manage_messages | Publish a custom embed
`/embed delete <channel (TextChannel)> <message_id (str)>` | manage_messages | Remove one of your embeds
`/embed edit <channel (TextChannel)> <message_id (str)> <title (str)> <body (str)> [color (str)] [image (str)]` | manage_messages | Edit an embed you published
`/embed preview <title (str)> <body (str)> [color (str)] [image (str)]` | Member | Preview an embed privately
`/emoji create <name (str)> <image (Attachment)>` | create_expressions | Create an emoji from a small image
`/emoji delete <emoji_id (str)>` | manage_expressions | Delete a custom emoji
`/emoji info <emoji_id (str)>` | Member | Show an emoji image and ID
`/emoji list` | Member | List server emoji
`/emoji rename <emoji_id (str)> <name (str)>` | manage_expressions | Rename a custom emoji
`/help [search (str)]` | Member | Browse available commands by category or search
`/members` | Member | Count humans and bots
`/ping` | Member | Measure Discord gateway latency
`/serverinfo` | Member | Inspect server creation, ID and count
`/stats cases` | moderate_members | Count cases by action
`/stats channels` | Member | Count channels by type
`/stats commands` | Member | Count registered commands by category
`/stats emojis` | Member | Show static and animated emoji counts
`/stats joins` | Member | Count members who joined this week
`/stats online` | Member | Count non-offline members
`/stats roles` | Member | Show role member counts
`/stats voice` | Member | List public voice occupancy
`/timestamp <duration (str)>` | Member | Create a relative timestamp
`/tts <text (str)>` | send_tts_messages | Send a Discord text-to-speech message
`/uptime` | Member | Show elapsed runtime
`/userinfo [member (Member)]` | Member | Inspect a member's profile

## Voice

Usage | Required Discord permission | Description
---|---|---
`/voice bitrate <bitrate (int)>` | Member | Bitrate • manage your current temporary room
`/voice chat` | Member | Chat • manage your current temporary room
`/voice claim` | Member | Claim • manage your current temporary room
`/voice disconnect <member (Member)>` | Member | Disconnect • manage your current temporary room
`/voice hide` | Member | Hide • manage your current temporary room
`/voice hubs` | setup | List configured hubs
`/voice invite <member (Member)>` | Member | Invite • manage your current temporary room
`/voice limit <limit (int)>` | Member | Limit • manage your current temporary room
`/voice lock` | Member | Lock • manage your current temporary room
`/voice owner` | Member | Show your room owner
`/voice permit <member (Member)>` | Member | Permit • manage your current temporary room
`/voice publish [channel (TextChannel)]` | setup | Publish the SQS INTERFACE
`/voice region <region (str)>` | Member | Region • manage your current temporary room
`/voice remove <hub (VoiceChannel)>` | setup | Unregister a voice hub
`/voice rename <name (str)>` | Member | Rename • manage your current temporary room
`/voice restrict <member (Member)>` | Member | Restrict • manage your current temporary room
`/voice reveal` | Member | Reveal • manage your current temporary room
`/voice setup <hub (VoiceChannel)> [waiting (VoiceChannel)]` | setup | Register a join-to-create hub and optional waiting room
`/voice template <preset (str)>` | Member | Template • manage your current temporary room
`/voice transfer <member (Member)>` | Member | Transfer • manage your current temporary room
`/voice unlock` | Member | Unlock • manage your current temporary room
`/voice waiting` | Member | Waiting • manage your current temporary room
