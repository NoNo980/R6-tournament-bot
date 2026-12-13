# The R6 Tournament Discord Bot

A Discord slash-command bot for managing a Rainbow Six Siege community queue and tournaments.

## Included
- Interactive join/leave queue panel (10 players by default)
- Ready check
- Random captain selection and alternating captain picks
- Ubisoft username profile field (self-reported, not verified)
- Tournament announcement, match result recording, and standings
- SQLite persistence for player profiles and match records

## Deploy overview
1. Create a Discord application and bot in the Discord Developer Portal.
2. Invite it to your server with `bot` and `applications.commands` scopes and the permissions to send messages and embed links.
3. Upload these project files to a private GitHub repository.
4. Deploy as a Python background worker on a hosting provider that supports persistent storage.
5. Set `DISCORD_TOKEN` and `GUILD_ID` as private environment variables in the host dashboard. Never commit a real token to GitHub or share it in chat.
6. Enable the bot's server members intent only if you later add features that require it.

## Commands
- `/post_queue` — staff posts queue buttons
- `/queue_status` — view queue
- `/queue_ready` — mark yourself ready
- `/start_ready_check` — staff begins ready check
- `/start_draft` — staff starts draft after all 10 are ready
- `/draft_pick player` — current captain makes their pick
- `/draft_status` — view teams and remaining players
- `/link_ubisoft username` — save your self-reported Ubisoft username
- `/profile` — view a profile
- `/create_tournament name details` — post an announcement
- `/report_match winner loser` — staff records a result
- `/standings` — view saved records
- `/cancel_queue` — staff clears queue/draft
- `/set_staff_role role` — configure a staff role

## Important limitations
This is a starter community bot, not an official Ubisoft integration. Ubisoft usernames are not verified. Ready checks are manual; there is no automatic timeout or match-making guarantee. Draft state and queue state reset if the process restarts. For reliable 24/7 operation, choose hosting with an always-on worker and persistent disk; check the provider's current plan and pricing.

## Security
Keep your bot token private. Put it only in the hosting provider's environment-variable settings. If it is ever exposed, reset it in the Discord Developer Portal immediately.
