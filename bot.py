import os
import asyncio
import discord
from discord import app_commands
from bokukoro3 import Account
from save_editor import key_current_stage, key_max_stage

OWNER_ID = int(os.environ["OWNER_DISCORD_ID"])
GAME_USER_ID = int(os.environ["GAME_USER_ID"])
GAME_PW = os.environ["GAME_PW"]

class MyBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        await self.tree.sync()
        print("Slash commands synced.")

bot = MyBot()

def is_owner(interaction: discord.Interaction) -> bool:
    return interaction.user.id == OWNER_ID

def load_account():
    return Account.load_pw(GAME_USER_ID, GAME_PW)

@bot.tree.command(name="status", description="セーブ情報を表示")
async def status(interaction: discord.Interaction):
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        msg = f"コイン: {acc.get_money('MONEY')}\nステージ: {acc.get_stage()}"
        await interaction.followup.send(msg, ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="stage", description="ステージを設定")
@app_commands.describe(num="設定するステージ")
async def stage(interaction: discord.Interaction, num: int):
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        acc.set_stage(num)
        await asyncio.to_thread(acc.save)
        # 保存後に再取得して確認
        acc2 = await asyncio.to_thread(load_account)
        await interaction.followup.send(
            f"ステージを {num} に設定しました\n"
            f"(再取得確認: {acc2.get_stage()})",
            ephemeral=True
        )
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="debug", description="セーブの内部キーを確認")
async def debug(interaction: discord.Interaction):
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        sd = acc._save

        cur1 = sd.get_value(key_current_stage(1))
        max1 = sd.get_value(key_max_stage(1))
        cur0 = sd.get_value(key_current_stage(0))
        max0 = sd.get_value(key_max_stage(0))

        # ステージ関連キーを全部拾う
        stage_keys = sd.find("STAGE")
        lines = []
        lines.append(f"USER_ID: {sd.get_value('USER_ID_SAVE_KEY')}")
        lines.append(f"CURRENT_STAGE(d1): {cur1}")
        lines.append(f"MAX_STAGE(d1): {max1}")
        lines.append(f"CURRENT_STAGE(d0): {cur0}")
        lines.append(f"MAX_STAGE(d0): {max0}")
        lines.append("--- STAGE系キー ---")
        for k in stage_keys[:30]:
            lines.append(f"{k} [{sd.get_type(k)}] = {sd.get_value(k)}")
        if len(stage_keys) > 30:
            lines.append(f"...他 {len(stage_keys)-30} キー")

        msg = "\n".join(lines)
        if len(msg) > 1900:
            msg = msg[:1900] + "\n...(省略)"
        await interaction.followup.send(f"```\n{msg}\n```", ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")

bot.run(os.environ["DISCORD_TOKEN"])
