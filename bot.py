import os, sqlite3, random
import discord
from discord import app_commands
from discord.ext import commands

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = int(os.getenv("GUILD_ID", "0"))
QUEUE_SIZE = int(os.getenv("QUEUE_SIZE", "10"))
DB_PATH = os.getenv("DB_PATH", "tournament.db")

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree
queue = []
ready_players = set()
draft = {"players": [], "captains": [], "teams": [[], []], "turn": 0, "active": False}
staff_role_id = 0
queue_channel_id = 0

def db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS profiles
        (user_id INTEGER PRIMARY KEY, ubisoft TEXT, wins INTEGER DEFAULT 0, losses INTEGER DEFAULT 0)""")
    con.commit()
    return con

def is_staff(interaction: discord.Interaction):
    if interaction.user.guild_permissions.manage_guild or interaction.user.guild_permissions.administrator:
        return True
    if staff_role_id and isinstance(interaction.user, discord.Member):
        return any(r.id == staff_role_id for r in interaction.user.roles)
    return False

def staff_only():
    async def predicate(interaction: discord.Interaction):
        if not is_staff(interaction):
            raise app_commands.CheckFailure("You need tournament staff permissions.")
        return True
    return app_commands.check(predicate)

class QueueView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    @discord.ui.button(label="Join queue", style=discord.ButtonStyle.success, custom_id="r6queue:join")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id in queue:
            return await interaction.response.send_message("You're already in the queue.", ephemeral=True)
        if len(queue) >= QUEUE_SIZE:
            return await interaction.response.send_message("The queue is full.", ephemeral=True)
        queue.append(interaction.user.id)
        await interaction.response.send_message(f"Joined! Queue: {len(queue)}/{QUEUE_SIZE}", ephemeral=True)
    @discord.ui.button(label="Leave queue", style=discord.ButtonStyle.danger, custom_id="r6queue:leave")
    async def leave(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in queue:
            return await interaction.response.send_message("You're not in the queue.", ephemeral=True)
        queue.remove(interaction.user.id)
        ready_players.discard(interaction.user.id)
        await interaction.response.send_message("You left the queue.", ephemeral=True)

@bot.event
async def on_ready():
    try:
        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)
            tree.copy_global_to(guild=guild)
            await tree.sync(guild=guild)
        else:
            await tree.sync()
    except Exception as e:
        print("Command sync error:", e)
    bot.add_view(QueueView())
    print(f"Online as {bot.user}")

@tree.command(name="link_ubisoft", description="Save your Ubisoft username to your tournament profile")
async def link_ubisoft(interaction: discord.Interaction, username: str):
    if len(username) > 32:
        return await interaction.response.send_message("Username must be 32 characters or fewer.", ephemeral=True)
    with db() as con:
        con.execute("INSERT INTO profiles(user_id,ubisoft) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET ubisoft=excluded.ubisoft",
                    (interaction.user.id, username))
    await interaction.response.send_message(f"Saved Ubisoft username: **{discord.utils.escape_markdown(username)}**. This is self-reported, not verified.", ephemeral=True)

@tree.command(name="profile", description="View your tournament profile")
async def profile(interaction: discord.Interaction, member: discord.Member = None):
    member = member or interaction.user
    with db() as con:
        row = con.execute("SELECT ubisoft,wins,losses FROM profiles WHERE user_id=?", (member.id,)).fetchone()
    if not row:
        return await interaction.response.send_message("No profile yet. Use /link_ubisoft first.", ephemeral=True)
    embed = discord.Embed(title=f"{member.display_name}'s tournament profile", color=discord.Color.blue())
    embed.add_field(name="Ubisoft username", value=row[0] or "Not set")
    embed.add_field(name="Record", value=f"{row[1]} wins - {row[2]} losses")
    await interaction.response.send_message(embed=embed)

@tree.command(name="post_queue", description="Post the interactive 10-man queue panel")
@staff_only()
async def post_queue(interaction: discord.Interaction):
    embed = discord.Embed(title="R6 10-Man Queue", description=f"Press Join to enter. First {QUEUE_SIZE} players are selected.", color=discord.Color.blurple())
    await interaction.channel.send(embed=embed, view=QueueView())
    await interaction.response.send_message("Queue panel posted.", ephemeral=True)

@tree.command(name="queue_status", description="See the current queue")
async def queue_status(interaction: discord.Interaction):
    names = []
    for uid in queue:
        user = interaction.guild.get_member(uid) if interaction.guild else None
        names.append(user.display_name if user else f"User {uid}")
    await interaction.response.send_message(f"**Queue ({len(queue)}/{QUEUE_SIZE})**\n" + ("\n".join(f"{i+1}. {n}" for i,n in enumerate(names)) if names else "Empty"))

@tree.command(name="start_ready_check", description="Start a ready check for queued players")
@staff_only()
async def start_ready_check(interaction: discord.Interaction):
    if len(queue) != QUEUE_SIZE:
        return await interaction.response.send_message(f"Need {QUEUE_SIZE} players; currently have {len(queue)}.", ephemeral=True)
    ready_players.clear()
    await interaction.response.send_message("Ready check started! Each queued player should use **/queue_ready**.")

@tree.command(name="queue_ready", description="Mark yourself ready")
async def queue_ready(interaction: discord.Interaction):
    if interaction.user.id not in queue:
        return await interaction.response.send_message("You're not in the queue.", ephemeral=True)
    ready_players.add(interaction.user.id)
    await interaction.response.send_message(f"You're ready ({len(ready_players)}/{len(queue)}).", ephemeral=True)

@tree.command(name="start_draft", description="Choose two captains and begin the draft")
@staff_only()
async def start_draft(interaction: discord.Interaction):
    if len(queue) != QUEUE_SIZE:
        return await interaction.response.send_message(f"Need exactly {QUEUE_SIZE} queued players.", ephemeral=True)
    if len(ready_players) != len(queue):
        return await interaction.response.send_message("Everyone must mark ready first with /queue_ready.", ephemeral=True)
    players = queue.copy()
    random.shuffle(players)
    caps = players[:2]
    draft.update(players=players, captains=caps, teams=[[caps[0]], [caps[1]]], turn=0, active=True)
    await interaction.response.send_message(
        f"Draft started! Captains: <@{caps[0]}> and <@{caps[1]}>\n"
        f"Team 1: <@{caps[0]}>\nTeam 2: <@{caps[1]}>\n"
        f"Captain picks are made using **/draft_pick player**. Picks alternate.")

@tree.command(name="draft_pick", description="Current captain picks a player")
async def draft_pick(interaction: discord.Interaction, player: discord.Member):
    if not draft["active"]:
        return await interaction.response.send_message("There isn't an active draft.", ephemeral=True)
    team_index = draft["turn"] % 2
    captain = draft["captains"][team_index]
    if interaction.user.id != captain:
        return await interaction.response.send_message("It's not your turn to pick.", ephemeral=True)
    if player.id not in draft["players"] or any(player.id in team for team in draft["teams"]):
        return await interaction.response.send_message("That player isn't available to pick.", ephemeral=True)
    draft["teams"][team_index].append(player.id)
    draft["turn"] += 1
    remaining = [uid for uid in draft["players"] if not any(uid in t for t in draft["teams"])]
    if not remaining:
        draft["active"] = False
        result = "\n".join(f"**Team {i+1}:** " + ", ".join(f"<@{u}>" for u in team) for i,team in enumerate(draft["teams"]))
        queue.clear(); ready_players.clear()
        await interaction.response.send_message("**Draft complete!**\n" + result)
    else:
        next_cap = draft["captains"][draft["turn"] % 2]
        await interaction.response.send_message(f"<@{player.id}> picked. Next pick: <@{next_cap}>. {len(remaining)} players remain.")

@tree.command(name="draft_status", description="View current draft teams and available players")
async def draft_status(interaction: discord.Interaction):
    if not draft["players"]:
        return await interaction.response.send_message("No draft has started yet.")
    lines = [f"**Team {i+1}:** " + ", ".join(f"<@{u}>" for u in team) for i,team in enumerate(draft["teams"])]
    taken = [u for team in draft["teams"] for u in team]
    available = [f"<@{u}>" for u in draft["players"] if u not in taken]
    await interaction.response.send_message("\n".join(lines) + "\n**Available:** " + (", ".join(available) or "None"))

@tree.command(name="cancel_queue", description="Clear the current queue and draft")
@staff_only()
async def cancel_queue(interaction: discord.Interaction):
    queue.clear(); ready_players.clear()
    draft.update(players=[], captains=[], teams=[[],[]], turn=0, active=False)
    await interaction.response.send_message("Queue and draft cleared.")

@tree.command(name="set_staff_role", description="Set the role allowed to manage tournaments")
@staff_only()
async def set_staff_role(interaction: discord.Interaction, role: discord.Role):
    global staff_role_id
    staff_role_id = role.id
    await interaction.response.send_message(f"Tournament staff role set to {role.mention}.", ephemeral=True)

@tree.command(name="create_tournament", description="Post a tournament announcement")
@staff_only()
async def create_tournament(interaction: discord.Interaction, name: str, details: str):
    embed = discord.Embed(title=name, description=details, color=discord.Color.gold())
    await interaction.channel.send(embed=embed)
    await interaction.response.send_message("Tournament announcement posted.", ephemeral=True)

@tree.command(name="report_match", description="Staff records a match result")
@staff_only()
async def report_match(interaction: discord.Interaction, winner: discord.Member, loser: discord.Member):
    with db() as con:
        for user_id, field in [(winner.id,"wins"),(loser.id,"losses")]:
            con.execute("INSERT OR IGNORE INTO profiles(user_id) VALUES(?)", (user_id,))
            con.execute(f"UPDATE profiles SET {field}={field}+1 WHERE user_id=?", (user_id,))
    await interaction.response.send_message(f"Recorded: {winner.mention} defeated {loser.mention}.")

@tree.command(name="standings", description="Show saved tournament win-loss standings")
async def standings(interaction: discord.Interaction):
    with db() as con:
        rows = con.execute("SELECT user_id,wins,losses FROM profiles ORDER BY wins DESC, losses ASC LIMIT 20").fetchall()
    if not rows:
        return await interaction.response.send_message("No results have been recorded yet.")
    text = "\n".join(f"<@{uid}> — {w}-{l}" for uid,w,l in rows)
    await interaction.response.send_message("**Tournament standings**\n" + text)

@tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    message = str(error)
    if isinstance(error, app_commands.CheckFailure):
        message = str(error) or "You don't have permission to use that command."
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)

if not TOKEN:
    raise RuntimeError("Set DISCORD_TOKEN in your hosting provider's environment variables.")
bot.run(TOKEN)
