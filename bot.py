import os
import asyncio
import discord
from discord import app_commands
from bokukoro3 import Account, random_key
from save_editor import key_current_stage, key_max_stage
from client import BokukoroClient

OWNER_ID = int(os.environ["OWNER_DISCORD_ID"])
GAME_USER_ID = int(os.environ["GAME_USER_ID"])
GAME_PW = os.environ["GAME_PW"]

MONEY_TYPES = ["MONEY", "IAP_ITEM", "RELIC", "GOD_JUICE", "DUNGEON_PT", "GOD_BALL", "VIP_PT"]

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

async def save_and_report(acc, interaction, message_prefix):
    """新しいキーで保存し、引き継ぎ情報を返す共通処理"""
    if not acc.key:
        acc.new_key()
    await asyncio.to_thread(acc.save)
    acc2 = await asyncio.to_thread(Account.load, acc.user_id, acc.key)
    check = f"再取得ステージ: {acc2.get_stage()} / コイン: {acc2.get_money('MONEY')}"
    await interaction.followup.send(
        f"{message_prefix}\n"
        f"{check}\n"
        f"【引き継ぎ情報】\n"
        f"ユーザーID: `{acc.user_id}`\n"
        f"パスワード: `{acc.pw}`\n"
        f"backup_key: `{acc.key}`\n"
        f"⚠️ ゲームのデータ復元からこのパスワードで引き継ぎ直してください",
        ephemeral=True
    )

@bot.tree.command(name="status", description="セーブ情報を表示")
async def status(interaction: discord.Interaction):
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        await interaction.followup.send(
            f"コイン: {acc.get_money('MONEY')}\nステージ: {acc.get_stage()}",
            ephemeral=True
        )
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
        await save_and_report(acc, interaction, f"ステージを {num} に設定しました")
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="money", description="通貨を設定または加算")
@app_commands.describe(
    kind="通貨種別 (MONEYなど)",
    amount="設定する値、または加算する値",
    add="Trueなら加算、Falseなら上書き設定"
)
@app_commands.choices(kind=[
    app_commands.Choice(name=t, value=t) for t in MONEY_TYPES
])
async def money(interaction: discord.Interaction, kind: app_commands.Choice[str], amount: int, add: bool = False):
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        t = kind.value
        if add:
            acc.add_money(t, amount)
            prefix = f"{t} を {amount} 加算しました"
        else:
            acc.set_money(t, amount)
            prefix = f"{t} を {amount} に設定しました"
        await save_and_report(acc, interaction, prefix)
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="create", description="新規アカウントを作成")
async def create(interaction: discord.Interaction):
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(Account.create)
        await interaction.followup.send(
            f"新規アカウントを作成しました\n"
            f"ユーザーID: `{acc.user_id}`\n"
            f"パスワード: `{acc.pw}`\n"
            f"backup_key: `{acc.key}`\n"
            f"⚠️ この情報は厳重に保管し、Railwayの `GAME_USER_ID` と `GAME_PW` をこの値に更新してください",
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
        lines = [
            f"USER_ID: {sd.get_value('USER_ID_SAVE_KEY')}",
            f"CURRENT_STAGE(d1): {sd.get_value(key_current_stage(1))}",
            f"MAX_STAGE(d1): {sd.get_value(key_max_stage(1))}",
            f"acc.key: {acc.key}",
        ]
        c = BokukoroClient(user_id=GAME_USER_ID)
        raw = await asyncio.to_thread(c.save_migrate, GAME_PW)
        keys = list(raw.keys()) if isinstance(raw, dict) else type(raw).__name__
        lines.append(f"save_migrate keys: {keys}")
        if isinstance(raw, dict):
            for k in ("backup_key", "key", "version", "result_code"):
                if k in raw:
                    lines.append(f"  {k}: {raw[k]}")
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
