import asyncio
import json
import math
import os
import random
import time
import urllib
from datetime import datetime, timedelta

import aiohttp
import discord
from Cryptodome.SelfTest.Hash.test_cSHAKE import descr
from mpmath import mp, mpf, exp
from Music.BlueshellBot import BlueshellBot
from Music.BlueshellBot import blueshell_entire_bot_startup_timestamp
from discord import ApplicationContext, Option, Member, option, Interaction, WebhookMessage, HTTPException, Forbidden
from discord.ext import tasks
from discord.ext.commands import slash_command, Cog
from Config.Helper import Helper
from Config.Embeds import BEmbeds
from Config.Colors import BColors
from Config.Configs import BConfigs
from Utils.Utils import Utils, is_not_banned
from Utils import rr_api

helper = Helper()

def save_alerts(alerts_list) -> None:
    file_path = "Storage/alerts.json"
    with open(file_path, "w") as f:
        json.dump(alerts_list, f, indent=4)

def get_alerts() -> list:
    file_path = "Storage/alerts.json"
    if not os.path.exists(file_path):
        return []
    with open(file_path, "r") as f:
        return json.load(f)

def save_diddybluds(diddy_list) -> None:
    file_path = "Storage/diddybluds.json"
    with open(file_path, "w") as f:
        json.dump(diddy_list, f, indent=4)

def get_diddybluds() -> list:
    file_path = "Storage/diddybluds.json"
    if not os.path.exists(file_path):
        with open("Storage/diddybluds.json", "w") as f:
            json.dump([], f, indent=4)
        return []
    with open(file_path, "r") as f:
        return json.load(f)

class MiscSlashCog(Cog):
    def __init__(self, bot: BlueshellBot) -> None:
        self.__bot: BlueshellBot = bot
        self.__embeds = BEmbeds()
        self.__colors = BColors()
        self.__config = BConfigs()
        self.check_alerts.start()
        self.check_diddybluds.start()

    @slash_command(name='uptime', description="get time since last restart")
    async def uptime(self, ctx: ApplicationContext):
        return await ctx.respond(embed=self.__embeds.UPTIME(str(datetime.now() - blueshell_entire_bot_startup_timestamp)[:-7]))

    @slash_command(name='alert', description="set a reminder for yourself or others")
    @option(name="time_input", type=str, description="time (10m, 1h, t20:00, d2026-11-02;20:00:00, etc.)")
    @option(name="message", type=str, description="alert description", default=None)
    @option(name="target_user", type=Member, description="Target user", default=None)
    @is_not_banned()
    async def alert(self, ctx: ApplicationContext, time_input: str, message: str | None, target_user: Member | None) -> Interaction | WebhookMessage:
        await ctx.defer()

        seconds = Utils.convert_time_input_to_seconds(time_input)
        time_info = Utils.convert_seconds_to_time_info(seconds)

        if seconds is None:
            return await ctx.respond(embed=self.__embeds.BAD_ALERT(time_input))

        alerts = get_alerts()
        alerts.append({
            "user_id": target_user.id if target_user else ctx.author.id,
            "author_id": ctx.author.id,
            "channel_id": ctx.channel_id,
            "text": message,
            "send_at": time.time() + seconds,
            "original_time": time_input
        })
        save_alerts(alerts)

        return await ctx.respond(embed=self.__embeds.ALERT_SET(time_info))

    @tasks.loop(seconds=10)
    async def check_alerts(self):
        now = time.time()
        alerts = get_alerts()
        if not alerts: return

        updated_alerts = []
        if_sent_alerts = False

        for alert in alerts:
            if now >= alert['send_at']:
                if_sent_alerts = True
                channel = self.__bot.get_channel(alert['channel_id'])

                if channel:
                    mention = f"<@{alert['user_id']}>"
                    embed = self.__embeds.ALERT_DONE(
                        time_str=alert['original_time'],
                        message=alert['text'],
                    )
                    try:
                        await channel.send(content=mention, embed=embed)
                    except (HTTPException, Forbidden) as e:
                        print(f"error sending alert: {e.__type__}, {e}")  # finally after all this time

            else:
                updated_alerts.append(alert)

        if if_sent_alerts:
            save_alerts(updated_alerts)

    @check_alerts.before_loop
    async def before_check_alerts(self):
        await self.__bot.wait_until_ready()

    @slash_command(name='festgelegte_vertrege', description='vertrag mit der bank ausrechnen')
    @option(name='geld', type=int, description="Geld")
    @option(name='rate', type=int, description="Rückzahlrate in %")
    async def vertrege(self, ctx: ApplicationContext, geld: int, rate: int) -> None:
        if rate > 100 or rate < 1:
            await ctx.respond("prozent von 1 bis 100")
            return
        if geld < 1000:
            await ctx.respond("1000 ist untergrenze für geld bratan")
            return
        if geld > 1000000:
            await ctx.respond("du kannst dir nicht mehr als 1e6 geld leihen")
            return

        def regerplatz(geld2, rate2):
            return math.ceil(geld2 ** 0.5 / 10) / (4 * rate2)

        result = geld, rate, int(regerplatz(geld, rate)*100), int(geld*(1+regerplatz(geld, rate)))
        await ctx.respond(embed=self.__embeds.FESTGELEGTE_VERTREGE_EMBED(result[0], result[1], result[2], result[3]))
        return

    @slash_command(name='trophy_chance_calculator', description='check how likely you are to win a trophy')
    @option(name='number', type=int, description="number to calculate rate for")
    async def trophy_chance_calculator(self, ctx: ApplicationContext, number: int) -> Interaction | WebhookMessage:
        if number < 1 or number > 25000000:
            return await ctx.respond("zahl von 1 bis 2.5e7 bitte")

        def formula(n, precision, inverse):
            mp.dps = precision
            formula_result = (
                    mpf('100') +
                    mpf('300') * exp(mpf('-0.05') * mpf(n)) +
                    mpf('100') * exp(mpf('-0.01') * mpf(n))
            )
            return 1 / formula_result if inverse else formula_result

        def get_trophy_chance(n, inverse):
            precision = 1500
            value = formula(n, precision, inverse)
            value_string = mp.nstr(value, precision)
            for i, digit in enumerate(value_string):
                if i < 4 and not inverse or i < 5 and inverse:
                    continue
                else:
                    if not inverse:
                        if digit != "0":
                            return i + 5, str(formula(n, i + 5, inverse))
                    else:
                        if digit != "9":
                            return i + 5, str(formula(n, i + 5, inverse))
            return -1, str(mpf('1') / mpf('150')) if inverse else "150"

        result = get_trophy_chance(number, False)
        result_inverse = get_trophy_chance(number, True)
        if result[0] == -1:
            return await ctx.respond("this is so precise, 1500 digits of precision couldn't handle it, the message would've been too long")

        output_string = f"chance for a trophy for number {number} is {result_inverse[1]}%, or 1 in {result[1]} with precision of {result[0]} digits"
        if number > 10000:
            output_string = "This is a big number so the numbers can get very huge and long. Be careful\n" + output_string
        return await ctx.respond(output_string)

    @slash_command(name='rr_rooms', description='returns good rr rooms')
    async def good_rooms(self, ctx: ApplicationContext):
        vr_data = rr_api.readable_average_vr(rr_api.calculate_average_vr())
        await ctx.respond(vr_data)
        return

    @slash_command(name='join_best_room', description='provides all fcs of the best room with open host on')
    async def join_best_room(self, ctx: ApplicationContext):
        best_room = rr_api.get_room_by_id(rr_api.get_highest_room_id())
        if not best_room:
            await ctx.respond("the api seems to be down or there are no players at the moment, please start a room!")
            return
        openhost_codes = rr_api.get_all_openhost_fcs_by_room(best_room)
        best_room_vr_count = rr_api.get_average_room_vr(best_room)
        best_room_player_count = rr_api.get_room_player_count(best_room)
        output_string = f"fcs in the room (Avg VR: {round(best_room_vr_count)}, {best_room_player_count} players) with openhost on:\n"
        output_string += "\n".join(openhost_codes) if openhost_codes else "no codes have openhost on in this room."
        await ctx.respond(output_string)
        return

    @slash_command(name='join_a_room', description='lists all fcs with openhost on in a specific room')
    @option(name='room_id', type=str, description='Room ID (6 digits)')
    async def join_a_room(self, ctx: ApplicationContext, room_id: str):
        room = rr_api.get_room_by_id(room_id)
        openhost_codes = rr_api.get_all_openhost_fcs_by_room(room)
        room_vr_count = rr_api.get_average_room_vr(room)
        is_private_room = True if room_vr_count == -1 else False
        room_player_count = rr_api.get_room_player_count(room)
        output_string = f"fcs in the room (Avg VR: {round(room_vr_count)}, {room_player_count} players) with openhost on:\n"
        output_string += "\n".join(openhost_codes) if openhost_codes else "no codes have openhost on in this room."
        if is_private_room:
            output_string += "\nnote that this is a private room and maybe a mogi!"
        await ctx.respond(output_string)
        return

    @slash_command(name='clean', description=helper.HELP_CLEAN)
    @option(name="limit", type=int, description="how many messages to delete", default=20)
    @option(name="who", type=str, description="whose messages to clean", choices=["all", "bot", "user", "saul", "any"], default="all")
    @is_not_banned()
    async def clean(self, ctx: ApplicationContext, limit: int, who: str):
        if not ctx.guild:
            return await ctx.respond("this command is restricted to servers.")
        if who == "any" and not (ctx.guild.id == 995966314877300737 or ctx.author.guild_permissions.administrator):
            return await ctx.respond("you are not authorised to delete everyone's messages, only your own and the bot's.")
        if limit > self.__config.CLEAN_AMOUNT:
            return await ctx.respond(embed=self.__embeds.TOO_MANY_CLEAN_QUERIES(limit))

        await ctx.defer(ephemeral=True)

        def should_delete(msg: discord.Message):
            # only delete messages from the bot itself
            if who in ("bot", "all") and msg.author.id == ctx.bot.user.id:
                return True
            if who in ("user", "all") and msg.content.startswith(self.__config.BOT_PREFIX):
                return True
            if who == "any":
                return True
            return False

        inspect_amount = limit if who == "any" else self.__config.CLEAN_AMOUNT
        to_delete = []

        async for message in ctx.channel.history(limit=inspect_amount):
            if len(to_delete) >= limit:
                break
            if should_delete(message):
                to_delete.append(message)

        if to_delete:
            from datetime import datetime, timedelta, timezone
            two_weeks_ago = datetime.now(timezone.utc) - timedelta(days=14)

            bulk_deletable = [m for m in to_delete if m.created_at > two_weeks_ago]
            manual_deletable = [m for m in to_delete if m.created_at <= two_weeks_ago]

            if bulk_deletable:
                await ctx.channel.delete_messages(bulk_deletable)

            if manual_deletable:
                for i, msg in enumerate(manual_deletable):
                    await msg.delete()
                    if (i + 1) % 5 == 0:
                        await asyncio.sleep(1)

        await ctx.channel.send(embed=self.__embeds.CLEANED(limit, len(to_delete), who, inspect_amount), delete_after=10)
        return await ctx.respond("messages cleaned.")

    @slash_command(name='restart_compcount', description='compcount gets restarted and all streaks are saved. only runnable by admin')
    async def restart_compcount(self, ctx: ApplicationContext):
        if ctx.interaction.user.id not in (422800248935546880, 468786219258740756):
            return await ctx.respond("you are not authorised to do this.")
        await ctx.defer()
        env_variables = os.environ.copy()

        message = await ctx.followup.send("deploying...\n```bash\n\n```", wait=True)

        path = os.getcwd()
        target_path = os.path.abspath(os.path.join(path, "..", "compcountdeploy.sh"))

        process = await asyncio.create_subprocess_exec(
            'sh', target_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=env_variables
        )

        async def HURRAH_ICH_VERWENDE_DAS_WAS_MAGGDA_GEZEIGT_HAT(stdout):
            while True:
                line = await stdout.readline()
                if not line:
                    break
                yield line.decode('utf-8')  # leeeeeeeel

        log_lines = []
        last_update_time = asyncio.get_event_loop().time()
        update_interval = 1.5

        async for line in HURRAH_ICH_VERWENDE_DAS_WAS_MAGGDA_GEZEIGT_HAT(process.stdout):
            log_lines.append(line)
            current_time = asyncio.get_event_loop().time()

            if current_time - last_update_time > update_interval:
                full_log = "".join(log_lines)
                
                if len(full_log) > 1900:
                    full_log = "...\n" + full_log[-1850:]
                
                try:
                    await message.edit(content=f"deploying...\n```bash\n{full_log}```")
                except Exception as e:
                    print(f"reingeschissen: {e}")
                
                last_update_time = current_time

        await process.wait()

        full_log = "".join(log_lines)
        if len(full_log) > 1900:
            full_log = "...\n" + full_log[-1850:]
            
        return await message.edit(content=f"deployment completed with code {process.returncode}:\n```bash\n{full_log}```")

    @slash_command(name='restart_blueshellbot', description='restart the bot. only runnable by admin')
    async def restart_blueshellbot(self, ctx: ApplicationContext):
        await ctx.defer()
        if ctx.interaction.user.id != 422800248935546880:
            return await ctx.respond("you are not authorised to run this command as you are not the bot admin.")

        await ctx.respond("restarting...")
        await asyncio.sleep(0.25)
        path = os.getcwd()
        target_path = os.path.abspath(os.path.join(path, "..", "restart-blueshelly.sh"))

        await asyncio.create_subprocess_exec(
            'sh', target_path,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL
        )

    @slash_command(name='diddenbludden', description='manage a service (start/stop/restart/status).')
    @option(name='action', type=str, description="systemctl action", choices=["start", "stop", "restart", "status"])
    @option(name='time_input', type=str, description="when to run this action", required=False, default=None)
    async def diddenbludden(self, ctx: ApplicationContext, action: str, time_input: str):
        if ctx.interaction.user.id not in (422800248935546880, 640985620948189186):
            return await ctx.respond("you are not authorised to do this.")

        await ctx.defer()
        if time_input is None:
            return await self.do_diddenbludden(ctx, action)
        seconds = Utils.convert_time_input_to_seconds(time_input)
        time_info = Utils.convert_seconds_to_time_info(seconds)
        run_at = datetime.now() + timedelta(seconds=seconds)

        if seconds is None:
            await ctx.respond(f"ran `{action}`.")
            return await self.do_diddenbludden(ctx.channel, action)

        bluds = get_diddybluds()
        bluds.append({
            "action": action,
            "run_at": run_at.timestamp(),
            "original_time": time_info,
        })
        save_diddybluds(bluds)
        return await ctx.respond(f"queued `{action}` to run at {run_at.strftime('%Y-%m-%d %H:%M:%S')}.")

    @staticmethod
    async def do_diddenbludden(channel, action: str):
        env = os.environ.copy()
        env['XDG_RUNTIME_DIR'] = f"/run/user/{os.getuid()}"

        process = await asyncio.create_subprocess_exec(
            'systemctl', '--user', action, 'diddenbludden.service',
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=env
        )

        stdout, _ = await process.communicate()
        output = stdout.decode('utf-8').strip()

        if action in ("start", "stop", "restart"):
            if process.returncode == 0:
                return await channel.send(f"ran `{action}`.")
            else:
                return await channel.send(
                    f"could not `{action}` service. code {process.returncode}:\n```bash\n{output[:1900]}```")

        else:
            if not output:
                output = "no output."

            return await channel.send(f"status:\n```bash\n{output[:1900]}```")

    @tasks.loop(seconds=10)
    async def check_diddybluds(self):
        now = time.time()
        bluds = get_diddybluds()
        if not bluds: return

        updated_bluds = []
        ran_action = False

        for blud in bluds:
            if now >= blud['run_at']:
                ran_action = True
                channel = self.__bot.get_channel(1511906207164530868)

                if channel:
                    await self.do_diddenbludden(channel, blud['action'])
                    embed = self.__embeds.SENT_DIDDYBLUDS(
                        blud['action'],
                        blud['original_time']
                    )
                    try:
                        await channel.send(embed=embed)
                    except (HTTPException, Forbidden) as e:
                        print(f"error running blud: {e.__type__}, {e}")

            else:
                updated_bluds.append(blud)

        if ran_action:
            save_diddybluds(updated_bluds)

    @check_diddybluds.before_loop
    async def before_check_diddybluds(self):
        await self.__bot.wait_until_ready()

    @slash_command(name="base_kakera_calculator", description="calculate a character's ka value based on rank, claims, and keys.")
    @option(name="r", type=int, description="claim rank ($top)", min_value=1)
    @option(name="l", type=int, description="like rank ($topl)", min_value=1)
    @option(name="left", type=int, description="total number of claimed characters (with $left), 0 for base value", min_value=0)
    @option(name="keys", type=int, description="number of keys on the character", min_value=0)
    @is_not_banned()
    async def base_kakera_calculator(self, ctx: ApplicationContext, r: int, l: int, left: int, keys: int):
        if keys == 0: ym = 1.0
        elif 1 <= keys < 3: ym = 1.0 + 0.1 * (keys - 1)
        elif 3 <= keys < 6: ym = 1.1 + 0.1 * (keys - 3)
        elif 6 <= keys < 10: ym = 1.3 + 0.1 * (keys - 6)
        else: ym = 1.6 + 0.05 * (keys - 10)
        rl = (r + l) / 2.0
        cm = 1.0 + (left / 5500.0)
        inner_val = 25000 * math.pow(rl + 70, -0.75) + 20
        bv = math.floor(inner_val * cm + 0.5)
        kv = math.floor(bv * ym + 0.5)
        await ctx.respond(f"r: {r}, rl: {rl}, l: {l}, $left: {left}, y: {keys}\n"f"value: {kv}")

    @slash_command(name="lounge_role_request", guild_ids=[1494713422271746139])
    @is_not_banned()
    async def lounge_role_request(self, ctx: ApplicationContext, leaderboard_name = Option(str, "leaderboard name")):
        await ctx.defer(ephemeral=True)

        api_url = "https://gb.hlorenzi.com/api/v1/graphql"
        headers = {
            "Content-Type": "text/plain",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36"
        }
        graphql_query = f"""{{
            team(teamId: "k3_uU0") {{
                tiers {{
                    name
                    lowerBound
                }}
                player(name: "{leaderboard_name}") {{
                    name
                    rating
                }}
            }}
        }}"""

        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(api_url, data=graphql_query, headers=headers) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        print(f"API error status {response.status}: {error_text} trying to submit lounge role request")
                        return await ctx.respond(f"the leaderboard api is returning an error (code {response.status}).")
                    data = await response.json()
                    team_data = data.get("data", {}).get("team", {})
                    player_data = team_data.get("player")

                    if not team_data or player_data is None:
                        return await ctx.respond(
                            f"couldn't find a player named `{leaderboard_name}` on the leaderboard. double-check the spelling on <https://gb.hlorenzi.com/reg/k3_uU0>.\n"
                            f"leaderboard names are case-sensitive!")
                    player_rating = player_data.get("rating", 0)
                    tiers = team_data.get("tiers", [])
                    tiers.sort(key=lambda t: t.get("lowerBound", -99999), reverse=True)

                    player_rank = "unknown"
                    for tier in tiers:
                        if player_rating >= tier.get("lowerBound", -99999):
                            player_rank = tier.get("name")
                            break

            except aiohttp.ClientError as e:
                print(f"Network error trying to submit lounge role request: {e}")
                return await ctx.respond("the leaderboard site is currently unreachable. try again later.")

        target_channel_id = 1512468097649348658
        target_user_ids = 422800248935546880, 640985620948189186
        safe_name = urllib.parse.quote(leaderboard_name)
        check_url = f"https://gb.hlorenzi.com/reg/k3_uU0/player/{safe_name}"

        await self.__bot.get_channel(target_channel_id).send(
            f"<@{target_user_ids[0]}> <@{target_user_ids[1]}>\n"
            f"<@{ctx.author.id}> has submitted a lounge role request with leaderboard name **{leaderboard_name}**.\n"
            f"their rank is {player_rank} with a rating of {round(player_rating)}.\n"
            f"You can check this player's rating here: <{check_url}>"
        )

        return await ctx.respond("your request has been submitted successfully. please be patient as it has to be processed manually.")
    
    @slash_command(name="maggdacyka")
    async def maggdacyka(self, ctx: ApplicationContext):
        await ctx.defer()
        try:
            async with aiohttp.ClientSession() as s:
                async with s.get("http://127.0.0.1:6767/maggdacyka") as r:
                    if r.status == 200:
                        d = await r.text()
                        dingens = d[:1990] if len(d) > 1990 else d
                    else:
                        dingens = "error, status code {r.status}"
        except aiohttp.ClientConnectionError:
            dingens = "kant connect."
        except Exception as e:
            dingens = "zu faul für error handling. error ist " + str(e)

        print(dingens)
        if "|" in dingens:
            value, trend = dingens.split("|")
            trend_emojis = {"1": "⬇️", "2": "↘️", "3": "➡️", "4": "↗️", "5": "⬆️"}
            output = f"BZ: {value.strip()} | {trend_emojis.get(trend.strip(), 'kp')}"
        else: output = f"input given from maggdacyka.java was not correctly formatted: `{dingens if dingens else ' '}` (if this was empty, maggdacyka.java did not return anything)"

        return await ctx.respond(output)

    @slash_command(name="dnd_dice")
    @option(name="dice", type=str, description="example: 1d6, 2d4, 1d20")
    @option(name="advantage", type=str, description="whether you have advantage or disadvantage", choices=["advantage", "disadvantage", "none"], default="none")
    @option(name="modifier", type=int, description="your modifier going into the roll (like strength +2 or sum)", min=-20, max=999, default=0)
    @option(name="why_roll", type=str, description="what you rolled for (example: 'initiative', 'attack')", default="")
    @option(name="secret", type=bool, description="roll in secret? (should only be used by the dm)", choices=[True, False], default=False)
    async def dnd_dice(self, ctx: ApplicationContext, dice: str, advantage: str, modifier: int, why_roll: str, secret: bool):
        await ctx.defer(ephemeral=secret)
        if not any(d in dice.lower() for d in ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"]): return await ctx.respond(f"please include a digit in your input ({dice}).")
        try:
            dice.strip().lower()
            # if user entered "20"
            try:
                dice_sides = int(dice)
                dice_amount = 1
            except: pass
            if dice[0] == "d":
                dice_amount = 1
                dice_sides = int(dice.split("d")[1])
            elif "d" in dice:
                dice_amount, dice_sides = int(dice.split("d")[0]), int(dice.split("d")[1])
            if dice_amount < 1:
                return await ctx.respond("you cannot roll no dice or a negative dice. you put the int in integer.")
            if dice_sides < 1:
                return await ctx.respond("you cannot roll a dice with less than one side. what is blud doing.")
            elif dice_sides == 1:
                return await ctx.respond("the dice landed on 1. what did you think was gonna happen when you rolled a d1")
        except Exception as e:
            return await ctx.respond(f"failed to sanitise input `{dice}` with exception `{e}`.")

        dice_result_list = []
        for i in range(dice_amount):
            temp_advantage_list = [random.randint(1, dice_sides), random.randint(1, dice_sides)]
            if "advantage" in advantage:
                dice_result_list.append(sorted(temp_advantage_list, reverse=advantage=="advantage"))
            else:
                dice_result_list.append(temp_advantage_list)

        if len(dice_result_list) < 10:
            message = ""
            name = ctx.interaction.user.name
            for idx, entry in enumerate(dice_result_list):
                message += f"\n{name+chr(39)}{'s' if name[-1] not in ('s', 'x') else ''} d{dice_sides}{' ' + chr(34)+why_roll.strip()+chr(34) if why_roll else ''}"
                result = entry[0]
                if advantage != "none":
                    message += f" ({advantage}): **{result}** | ~~{entry[1]}~~"
                else: message += f": **{result}**"
                if modifier != 0 and idx == 0:
                    message += f" with modifier {'+' if modifier > 0 else ''}{modifier} => {result + modifier}"
        else:
            message = f"{ctx.interaction.user.name}'s {dice_amount} d{dice_sides}s:\n"
            for idx, entry in enumerate(dice_result_list):
                if idx != 0: message += ", "
                result = entry[0]
                if advantage != "none":
                    message += f"**{result}** | ~~{entry[1]}~~"
                else: message += f"{result:03d}"
                if modifier != 0 and idx == 0:
                    message += f"{'+' if modifier > 0 else ''}{modifier} => {result + modifier}"

        if len(message) > 2000:
            return await ctx.respond(f"message too long with {len(message)} characters. please chill")

        return await ctx.respond(message, ephemeral=secret) if message else ctx.respond("response is empty. was input bad?", ephemeral=secret)

def setup(bot):
    bot.add_cog(MiscSlashCog(bot))
