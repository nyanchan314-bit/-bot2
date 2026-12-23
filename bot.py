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
STATS = ["attack", "money", "critical"]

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

def apply_all_items(acc, max_num=9999, id_range=range(1, 1000)):
    """全アイテム・素材・下僕・アーティファクトをカンスト"""
    for iid in id_range:
        acc._save.set_item_num(iid, max_num)
        acc._save.set_material_num(iid, max_num)
        acc._save.set_artifact_lv(iid, max_num)
        acc._save.set_artifact_mix_count(iid, max_num)
        acc._save.set_servant_piece_num(iid, max_num)
        acc._save.set_servant_lv(iid, max_num)
        acc._save.set_servant_awake_lv(iid, max_num)

def apply_story_skip(acc, id_range=range(1, 1000), dungeon_id=1):
    """ストーリーフラグを全スキップ"""
    for sid in id_range:
        acc._save.set_story_flag(sid, dungeon_id=dungeon_id, flag=True)

def apply_all_clear(acc, stage=999, money=999999999):
    """アカウントを全クリ状態にする"""
    acc.set_stage(stage)
    for t in MONEY_TYPES:
        acc.set_money(t, money if t in ("MONEY", "IAP_ITEM") else 999999)
    for s in STATS:
        acc.set_player_lv(s, 9999)
    acc.set("BOUNTY_ENEMY_DEFEAT_COUNT_SAVE_KEY", 999999)
    apply_story_skip(acc)
    apply_all_items(acc)

async def save_and_report(acc, interaction, message_prefix):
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
    kind="通貨種別",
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

@bot.tree.command(name="create", description="全クリ状態の新規アカウントを作成")
async def create(interaction: discord.Interaction):
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(Account.create)
        apply_all_clear(acc)
        await asyncio.to_thread(acc.save)
        await interaction.followup.send(
            f"全クリ状態の新規アカウントを作成しました\n"
            f"ユーザーID: `{acc.user_id}`\n"
            f"パスワード: `{acc.pw}`\n"
            f"backup_key: `{acc.key}`\n"
            f"⚠️ ゲームのデータ復元からこのパスワードで引き継いでください\n"
            f"⚠️ Railwayの GAME_USER_ID / GAME_PW も更新してください",
            ephemeral=True
        )
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="god", description="現在のアカウントを全クリ状態に設定")
@app_commands.describe(stage="設定するステージ（既定: 999）", money="コイン（既定: 999999999）")
async def god(interaction: discord.Interaction, stage: int = 999, money: int = 999999999):
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        apply_all_clear(acc, stage, money)
        await save_and_report(acc, interaction, f"全クリ状態に設定しました (stage={stage}, money={money})")
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="skipstory", description="ストーリーを全スキップする")
async def skipstory(interaction: discord.Interaction):
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        apply_story_skip(acc)
        await save_and_report(acc, interaction, "ストーリーを全スキップしました")
    except Exception as e:
        await interaction.followup.send(f"エラー: {type(e).__name__}: {e}", ephemeral=True)

@bot.tree.command(name="allitems", description="全アイテム・素材・下僕をカンスト")
async def allitems(interaction: discord.Interaction):
    if not is_owner(interaction):
        await interaction.response.send_message("許可されていません", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        acc = await asyncio.to_thread(load_account)
        apply_all_items(acc)
        await save_and_report(acc, interaction, "全アイテム・素材・下僕をカンストしました")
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
        story_keys = sd.find("STORY")
        lines.append(f"STORY keys ({len(story_keys)}):")
        for k in story_keys[:20]:
            lines.append(f"  {k} = {sd.get_value(k)}")
        for prefix in ("ITEM_HAVE_NUM", "MATERIAL_NUM", "SERVANT_LV", "ARTIFACT_LV"):
            ks = sd.find(prefix)
            lines.append(f"{prefix} keys: {len(ks)}")
            for k in ks[:10]:
                lines.append(f"  {k} = {sd.get_value(k)}")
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
