# V2 build and release plan

Audit on 28 December 2026 found only README.md at 3aff1d5 on main. No previous schema, implementation or command inventory was available to migrate. Keep any separate legacy database offline until a migration is mapped against a copy.

1. Establish isolated storage, versioned configuration, backup and restore. Build one hybrid registry for help, permission checks and command documentation.
2. Build resumable setup and admin controls. Verify deny precedence, native permissions, target hierarchy and concurrent edits.
3. Add moderation and filtered purge, evidence-based safety controls and role automation.
4. Add tickets, temporary voice rooms, XP, greetings, community tasks, utilities and attachment playback.
5. Integrate the optional OAuth dashboard. Exercise offline dispatch, configuration, migrations and restart recovery.
6. Before production, use a separate development application and two disposable guilds. Run the acceptance checklist in README.md. Confirm permissions with real members, verify scheduled deliveries across a restart, test voice with the hosting provider, then enable production sync.
