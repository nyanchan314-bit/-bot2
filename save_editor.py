"""ぼくころ3 セーブデータ編集ツール

セーブ形式 (apk/API_SPEC.md, SAVE_FORMAT.md):
  backup_data = Base64( UTF-8( セーブJSON ) )   暗号化なし
  セーブJSON は EasySaveJsonConverter が生成するフラットな辞書:
      { "<キー>": {"type": "<型タグ>", "value": <値>}, ... }
  型タグ: "bool" / "int" / "BigInteger" / "float" / "string" / "DateTime"
          / "List<string>" / "List<int>" / "List<bool>"
  値の表現: bool=JSON真偽値, int=JSON数値, BigInteger=文字列(推定),
            float=JSON数値, string=文字列, DateTime=文字列,
            List系=JSON配列

使い方 (CLI):
  # 一覧表示 (キーワードで絞り込み可)
  python save_editor.py inspect save.b64
  python save_editor.py inspect save.json --filter ruby stage MONEY

  # 汎用編集 (入力は Base64テキストファイル or JSONファイル, 自動判定)
  python save_editor.py get   save.b64 CURRENT_STAGE_SAVE_KEY1
  python save_editor.py set   save.b64 SOME_KEY 123 -o out.b64
  python save_editor.py add   save.b64 SOME_KEY 10  -o out.b64

  # 専用操作 (特定済みキー)
  python save_editor.py set-user-id      save.b64 123456 -o out.b64
  python save_editor.py set-stage        save.b64 100 --dungeon-id 1 -o out.b64
  python save_editor.py set-max-stage    save.b64 100 --dungeon-id 1 -o out.b64
  python save_editor.py set-story-flag   save.b64 3 --dungeon-id 1 -o out.b64
  python save_editor.py set-player-lv    save.b64 attack 50 --dungeon-id 1 -o out.b64
  python save_editor.py set-servant-lv   save.b64 1001 80 -o out.b64
  python save_editor.py set-servant-awake-lv save.b64 1001 5 -o out.b64
  python save_editor.py set-item         save.b64 5 99 -o out.b64
  python save_editor.py set-material     save.b64 5 99 -o out.b64
  python save_editor.py set-artifact-lv  save.b64 2001 10 -o out.b64
  python save_editor.py set-defeat-count save.b64 12345 -o out.b64

  # 通貨 (GameMoney.TYPE。MONEY=コイン, IAP_ITEM=課金通貨)
  python save_editor.py money            save.b64 [--dungeon-id 1]
  python save_editor.py set-money        save.b64 MONEY 999999 --dungeon-id 1 -o out.b64
  python save_editor.py set-money        save.b64 IAP_ITEM 1000 -o out.b64
  python save_editor.py add-money        save.b64 MONEY 1000 --dungeon-id 1 -o out.b64

  出力形式は -o の拡張子 (.b64/.txt=Base64, .json=JSON) か --format で決まる。
  ライブラリとしても使える: from save_editor import SaveData
"""
import argparse
import base64
import json
import re
import sys

# --- 型タグ (EasySaveJsonConverter の TYPE_* 定数。値=定数名ではない点に注意) ---
TYPE_BOOL = "bool"
TYPE_INT = "int"
TYPE_BIG_INTEGER = "BigInteger"
TYPE_FLOAT = "float"
TYPE_STRING = "string"
TYPE_DATE_TIME = "DateTime"
TYPE_STRING_LIST = "List<string>"
TYPE_INT_LIST = "List<int>"
TYPE_BOOL_LIST = "List<bool>"

ENTRY_TYPE_KEY = "type"    # EasySaveJsonConverter.TYPE_KEY の値
ENTRY_VALUE_KEY = "value"  # EasySaveJsonConverter.VALUE_KEY の値

# --- 特定済みのキー生成パターン (逆アセンブルで確認) ---
KEY_USER_ID = "USER_ID_SAVE_KEY"                       # int, そのまま
KEY_CURRENT_DUNGEON_ID = "CURRENT_DUNGEON_ID_SAVE_KEY"  # int, そのまま
KEY_BOUNTY_DEFEAT_COUNT = "BOUNTY_ENEMY_DEFEAT_COUNT_SAVE_KEY"  # int

# --- 通貨 (GameMoney。GameMoney.GetSaveKey の逆アセンブルで特定) ---
# キーは "GAME_MONEY_STRING_SAVE_KEY" + TYPE enum名 (+ dungeonId)。
# 旧メモの「1つの文字列に全通貨がまとまっている」は誤りで、
# 実際は種別ごとに別キーで、値は BigInteger (10進文字列)。
#   MONEY / DUNGEON_PT のみ dungeonId 付き ((type|4)==5 の分岐)。
#   dungeonId=0 のときゲームは現在のダンジョンIDを使う。
#   MONEY は GetGameMoneyName で DEFINE_COIN (コイン) と確認済み。
#   IAP_ITEM は課金通貨 (表示名は実セーブで要確認)。
GAME_MONEY_PREFIX = "GAME_MONEY_STRING_SAVE_KEY"
GAME_MONEY_TYPES = ("MONEY", "IAP_ITEM", "RELIC", "GOD_JUICE",
                    "DUNGEON_PT", "GOD_BALL", "VIP_PT")
GAME_MONEY_DUNGEON_TYPES = ("MONEY", "DUNGEON_PT")


def key_current_stage(dungeon_id):
    """CURRENT_STAGE_SAVE_KEY + dungeonId (区切りなし, Concat確認済み)"""
    return f"CURRENT_STAGE_SAVE_KEY{dungeon_id}"


def key_max_stage(dungeon_id):
    """MAX_STAGE_SAVE_KEY + dungeonId (区切りなし, Concat確認済み)"""
    return f"MAX_STAGE_SAVE_KEY{dungeon_id}"


def key_story_flag(story_id, dungeon_id):
    """STORY_FLAG_SAVE_KEY_{storyId}_{dungeonId} (Concat確認済み)"""
    return f"STORY_FLAG_SAVE_KEY_{story_id}_{dungeon_id}"


def key_player_lv(status_type, dungeon_id):
    """PLAYER_LV_SAVE_KEY_{type名}_{dungeonId}。type は enum 名 (attack/money/critical)"""
    return f"PLAYER_LV_SAVE_KEY_{status_type}_{dungeon_id}"


def key_game_money(money_type, dungeon_id=1):
    """GameMoney.GetSaveKey と同じキー生成。

    money_type: GameMoney.TYPE の enum 名
        (MONEY / IAP_ITEM / RELIC / GOD_JUICE / DUNGEON_PT / GOD_BALL / VIP_PT)。
    dungeon_id: MONEY / DUNGEON_PT のときだけ末尾に付く (区切りなし10進)。
        ゲーム内では 0 を渡すと現在のダンジョンIDになるが、
        編集ツール側は既定 1 (DEFAULT_DUNGEON)。別ダンジョンのコインを
        触るときは --dungeon-id で明示すること。
    """
    t = str(money_type).upper()
    if t not in GAME_MONEY_TYPES:
        raise SaveEditorError(
            f"未知の通貨種別です: {money_type!r} (使えるのは {', '.join(GAME_MONEY_TYPES)})")
    key = GAME_MONEY_PREFIX + t
    if t in GAME_MONEY_DUNGEON_TYPES:
        key += str(int(dungeon_id))
    return key


def key_servant_lv(servant_id):
    return f"SERVANT_LV_SAVE_KEY_{servant_id}"


def key_servant_awake_lv(servant_id):
    return f"SERVANT_AWAKE_LV_SAVE_KEY_{servant_id}"


def key_item_num(item_id):
    return f"ITEM_HAVE_NUM_SAVE_KEY_{item_id}"


def key_material_num(material_id):
    """MATERIAL_NUM_SAVE_KEY + materialId (区切りなし推定)"""
    return f"MATERIAL_NUM_SAVE_KEY{material_id}"


def key_servant_piece_num(piece_id):
    """SERVANT_PIECE_NUM_SAVE_KEY + pieceId (区切りなし推定)"""
    return f"SERVANT_PIECE_NUM_SAVE_KEY{piece_id}"


def key_artifact_lv(artifact_id):
    return f"ARTIFACT_LV_SAVE_KEY_{artifact_id}"


def key_artifact_mix_count(artifact_id):
    return f"ARTIFACT_MIX_COUNT_SAVE_KEY_{artifact_id}"


class SaveEditorError(Exception):
    pass


def _infer_type_tag(value):
    if isinstance(value, bool):
        return TYPE_BOOL
    if isinstance(value, int):
        return TYPE_INT
    if isinstance(value, float):
        return TYPE_FLOAT
    if isinstance(value, str):
        return TYPE_STRING
    if isinstance(value, list):
        if value and all(isinstance(v, bool) for v in value):
            return TYPE_BOOL_LIST
        if value and all(isinstance(v, int) and not isinstance(v, bool) for v in value):
            return TYPE_INT_LIST
        return TYPE_STRING_LIST
    return TYPE_STRING


class SaveData:
    """セーブJSON ( {key: {"type": tag, "value": v}} ) のラッパ。

    未編集時は元のバイト列を保持し、to_bytes()/to_b64() が完全な往復一致になる。
    編集時はキー順を保持したまま再シリアライズする (未知キーはそのまま残る)。
    """

    def __init__(self, data, raw_bytes=None):
        if not isinstance(data, dict):
            raise SaveEditorError("セーブJSONのトップレベルがオブジェクトではありません")
        self.data = data
        self._raw = raw_bytes
        self._dirty = False

    # ---------- 入出力 ----------
    @classmethod
    def from_bytes(cls, raw):
        """復号済みセーブJSONのバイト列から読む"""
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as e:
            raise SaveEditorError(f"UTF-8として読めません: {e}")
        try:
            obj = json.loads(text)
        except ValueError as e:
            raise SaveEditorError(f"JSONとして読めません: {e}")
        return cls(obj, raw_bytes=raw)

    @classmethod
    def from_b64(cls, b64_text):
        """backup_data (Base64文字列) から読む"""
        if isinstance(b64_text, bytes):
            b64_text = b64_text.decode("ascii")
        cleaned = "".join(b64_text.split())
        try:
            raw = base64.b64decode(cleaned, validate=True)
        except ValueError as e:
            raise SaveEditorError(f"Base64として読めません: {e}")
        return cls.from_bytes(raw)

    @classmethod
    def from_file(cls, path):
        """ファイルから読む。中身が Base64 か JSON かを自動判定する"""
        with open(path, "rb") as f:
            content = f.read()
        stripped = content.strip()
        if stripped.startswith(b"{"):
            return cls.from_bytes(content)
        return cls.from_b64(content.decode("ascii", errors="strict"))

    def to_bytes(self):
        """セーブJSONのバイト列。未編集なら元のバイト列そのまま"""
        if not self._dirty and self._raw is not None:
            return self._raw
        text = json.dumps(self.data, ensure_ascii=False, separators=(",", ":"))
        return text.encode("utf-8")

    def to_b64(self):
        """backup_data 形式 (Base64文字列)"""
        return base64.b64encode(self.to_bytes()).decode("ascii")

    def save_file(self, path, fmt=None):
        """fmt: 'b64' or 'json'。省略時は拡張子から判定 (既定 json)"""
        if fmt is None:
            fmt = "b64" if str(path).lower().endswith((".b64", ".txt")) else "json"
        with open(path, "wb") as f:
            if fmt == "b64":
                f.write(self.to_b64().encode("ascii"))
            else:
                f.write(self.to_bytes())

    # ---------- 参照 ----------
    def keys(self):
        return list(self.data.keys())

    def has(self, key):
        return key in self.data

    def get_entry(self, key):
        """{"type":..., "value":...} を返す。無い場合は None"""
        return self.data.get(key)

    def get_value(self, key, default=None):
        e = self.data.get(key)
        if isinstance(e, dict) and ENTRY_VALUE_KEY in e:
            return e[ENTRY_VALUE_KEY]
        return default

    def get_type(self, key):
        e = self.data.get(key)
        if isinstance(e, dict):
            return e.get(ENTRY_TYPE_KEY)
        return None

    def find(self, *keywords):
        """キーワード (部分一致, 大文字小文字無視) のいずれかを含むキー一覧"""
        if not keywords:
            return self.keys()
        pats = [k.lower() for k in keywords]
        return [k for k in self.data if any(p in k.lower() for p in pats)]

    def describe(self, key):
        e = self.data.get(key)
        if e is None:
            return f"{key}: (なし)"
        if isinstance(e, dict) and ENTRY_TYPE_KEY in e:
            v = e.get(ENTRY_VALUE_KEY)
            s = json.dumps(v, ensure_ascii=False, default=str)
            if len(s) > 80:
                s = s[:77] + "..."
            return f"{key} [{e[ENTRY_TYPE_KEY]}] = {s}"
        s = json.dumps(e, ensure_ascii=False, default=str)
        if len(s) > 80:
            s = s[:77] + "..."
        return f"{key} (型タグなし) = {s}"

    # ---------- 編集 ----------
    def set_value(self, key, value, type_tag=None):
        """値を書き換える。既存エントリがあれば型タグと値の表現形式を維持する"""
        e = self.data.get(key)
        if isinstance(e, dict) and ENTRY_TYPE_KEY in e:
            tag = type_tag or e[ENTRY_TYPE_KEY]
            e[ENTRY_VALUE_KEY] = self._coerce(value, tag, e.get(ENTRY_VALUE_KEY))
            if type_tag:
                e[ENTRY_TYPE_KEY] = type_tag
        else:
            tag = type_tag or _infer_type_tag(value)
            self.data[key] = {ENTRY_TYPE_KEY: tag,
                              ENTRY_VALUE_KEY: self._coerce(value, tag, None)}
        self._dirty = True

    def add_value(self, key, delta):
        """数値キーに加算する (int / BigInteger / float 対応)"""
        e = self.data.get(key)
        if not (isinstance(e, dict) and ENTRY_VALUE_KEY in e):
            raise SaveEditorError(f"キーが存在しません: {key}")
        tag = e.get(ENTRY_TYPE_KEY)
        cur = e[ENTRY_VALUE_KEY]
        if tag == TYPE_BIG_INTEGER or isinstance(cur, str):
            try:
                new = int(cur) + int(delta)
            except (TypeError, ValueError):
                raise SaveEditorError(f"数値として加算できません: {key} = {cur!r}")
            e[ENTRY_VALUE_KEY] = str(new) if isinstance(cur, str) else new
        elif isinstance(cur, (int, float)) and not isinstance(cur, bool):
            e[ENTRY_VALUE_KEY] = cur + delta
        else:
            raise SaveEditorError(f"数値キーではありません: {key} [{tag}] = {cur!r}")
        self._dirty = True
        return e[ENTRY_VALUE_KEY]

    @staticmethod
    def _coerce(value, tag, old_value):
        """型タグに合わせて値の表現を揃える (既存の表現形式を優先)"""
        if tag == TYPE_BIG_INTEGER:
            return str(int(value)) if not isinstance(old_value, (int, float)) \
                else int(value)
        if tag == TYPE_INT:
            return int(value)
        if tag == TYPE_FLOAT:
            return float(value)
        if tag == TYPE_BOOL:
            if isinstance(value, str):
                return value.lower() in ("true", "1", "yes")
            return bool(value)
        if tag in (TYPE_STRING, TYPE_DATE_TIME):
            return value if isinstance(value, str) else str(value)
        return value

    def delete(self, key):
        if key in self.data:
            del self.data[key]
            self._dirty = True

    # ---------- 専用操作 (特定済みキー) ----------
    def set_user_id(self, user_id):
        self.set_value(KEY_USER_ID, int(user_id), TYPE_INT)

    def set_current_stage(self, stage, dungeon_id=1):
        self.set_value(key_current_stage(dungeon_id), int(stage), TYPE_INT)

    def set_max_stage(self, stage, dungeon_id=1):
        self.set_value(key_max_stage(dungeon_id), int(stage), TYPE_INT)

    def set_story_flag(self, story_id, dungeon_id=1, flag=True):
        self.set_value(key_story_flag(story_id, dungeon_id), bool(flag), TYPE_BOOL)

    def set_player_lv(self, status_type, lv, dungeon_id=1):
        """status_type: attack / money / critical (PLAYER_STATUS_TYPE の enum 名)"""
        self.set_value(key_player_lv(status_type, dungeon_id), int(lv), TYPE_INT)

    def set_servant_lv(self, servant_id, lv):
        self.set_value(key_servant_lv(servant_id), int(lv), TYPE_INT)

    def set_servant_awake_lv(self, servant_id, lv):
        self.set_value(key_servant_awake_lv(servant_id), int(lv), TYPE_INT)

    def set_item_num(self, item_id, num):
        self.set_value(key_item_num(item_id), int(num), TYPE_INT)

    def set_material_num(self, material_id, num):
        self.set_value(key_material_num(material_id), int(num), TYPE_INT)

    def set_servant_piece_num(self, piece_id, num):
        self.set_value(key_servant_piece_num(piece_id), int(num), TYPE_INT)

    def set_artifact_lv(self, artifact_id, lv):
        self.set_value(key_artifact_lv(artifact_id), int(lv), TYPE_INT)

    def set_artifact_mix_count(self, artifact_id, count):
        self.set_value(key_artifact_mix_count(artifact_id), int(count), TYPE_INT)

    def set_bounty_defeat_count(self, count):
        self.set_value(KEY_BOUNTY_DEFEAT_COUNT, int(count), TYPE_INT)

    # ---------- 通貨 (GameMoney) ----------
    def get_game_money(self, money_type, dungeon_id=1):
        """通貨残高を int で返す。キーが無ければゲームと同じく 0
        (SaveWrapper.GetBigInteger は未保存キーを 0 と読む)"""
        key = key_game_money(money_type, dungeon_id)
        e = self.data.get(key)
        if not isinstance(e, dict) or ENTRY_VALUE_KEY not in e:
            return 0
        try:
            return int(e[ENTRY_VALUE_KEY])
        except (TypeError, ValueError):
            raise SaveEditorError(f"通貨の値が数値ではありません: {key} = {e[ENTRY_VALUE_KEY]!r}")

    def set_game_money(self, money_type, amount, dungeon_id=1):
        """通貨残高を書き換える。値は BigInteger (10進文字列) で保存する"""
        self.set_value(key_game_money(money_type, dungeon_id),
                       int(amount), TYPE_BIG_INTEGER)

    def add_game_money(self, money_type, delta, dungeon_id=1):
        """通貨残高に加算する。キーが無ければ 0 からの加算として新規作成する"""
        key = key_game_money(money_type, dungeon_id)
        if key not in self.data:
            self.set_value(key, int(delta), TYPE_BIG_INTEGER)
            return int(delta)
        return self.add_value(key, int(delta))

    def game_money_all(self, dungeon_id=1):
        """全通貨種別の {種別: 残高}。dungeon_id は MONEY / DUNGEON_PT 用"""
        return {t: self.get_game_money(t, dungeon_id) for t in GAME_MONEY_TYPES}


# ---------------- CLI ----------------

def _parse_scalar(text):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    if text.lower() in ("true", "false"):
        return text.lower() == "true"
    try:
        return json.loads(text)
    except ValueError:
        return text


def main(argv=None):
    p = argparse.ArgumentParser(prog="save_editor", description="ぼくころ3 セーブ編集")
    sub = p.add_subparsers(dest="cmd", required=True)

    def out_args(sp):
        sp.add_argument("-o", "--out", required=True, help="出力ファイル")
        sp.add_argument("--format", choices=["b64", "json"], default=None)

    ip = sub.add_parser("inspect", help="キー一覧")
    ip.add_argument("file")
    ip.add_argument("--filter", nargs="*", default=[], help="キーワード (部分一致)")

    gp = sub.add_parser("get", help="1キーの値を表示")
    gp.add_argument("file")
    gp.add_argument("key")

    sp = sub.add_parser("set", help="汎用 set")
    sp.add_argument("file"); sp.add_argument("key"); sp.add_argument("value")
    sp.add_argument("--type", dest="type_tag", default=None)
    out_args(sp)

    ap = sub.add_parser("add", help="汎用 add (数値)")
    ap.add_argument("file"); ap.add_argument("key"); ap.add_argument("delta", type=float)
    out_args(ap)

    def dedicated(name, args, help_text):
        dp = sub.add_parser(name, help=help_text)
        dp.add_argument("file")
        for an, kw in args:
            dp.add_argument(an, **kw)
        out_args(dp)
        return dp

    dedicated("set-user-id", [("user_id", dict(type=int))], "USER_ID_SAVE_KEY")
    d = dedicated("set-stage", [("stage", dict(type=int))], "現在ステージ")
    d.add_argument("--dungeon-id", type=int, default=1)
    d = dedicated("set-max-stage", [("stage", dict(type=int))], "最大到達ステージ")
    d.add_argument("--dungeon-id", type=int, default=1)
    d = dedicated("set-story-flag", [("story_id", dict(type=int))], "ストーリーフラグ")
    d.add_argument("--dungeon-id", type=int, default=1)
    d.add_argument("--off", action="store_true")
    d = dedicated("set-player-lv", [("status_type", {}), ("lv", dict(type=int))],
                  "プレイヤーLV (attack/money/critical)")
    d.add_argument("--dungeon-id", type=int, default=1)
    dedicated("set-servant-lv", [("servant_id", dict(type=int)), ("lv", dict(type=int))], "下僕LV")
    dedicated("set-servant-awake-lv", [("servant_id", dict(type=int)), ("lv", dict(type=int))], "下僕覚醒LV")
    dedicated("set-item", [("item_id", dict(type=int)), ("num", dict(type=int))], "アイテム所持数")
    dedicated("set-material", [("material_id", dict(type=int)), ("num", dict(type=int))], "素材所持数")
    dedicated("set-artifact-lv", [("artifact_id", dict(type=int)), ("lv", dict(type=int))], "アーティファクトLV")
    dedicated("set-defeat-count", [("count", dict(type=int))], "バウンティ魔神撃破数")
    d = dedicated("set-money",
                  [("money_type", {}), ("amount", dict(type=int))],
                  "通貨残高 (MONEY/IAP_ITEM/RELIC/GOD_JUICE/DUNGEON_PT/GOD_BALL/VIP_PT)")
    d.add_argument("--dungeon-id", type=int, default=1)
    d = dedicated("add-money",
                  [("money_type", {}), ("delta", dict(type=int))],
                  "通貨残高に加算")
    d.add_argument("--dungeon-id", type=int, default=1)
    mp = sub.add_parser("money", help="全通貨の残高一覧")
    mp.add_argument("file")
    mp.add_argument("--dungeon-id", type=int, default=1)

    a = p.parse_args(argv)
    try:
        sd = SaveData.from_file(a.file)
    except (OSError, SaveEditorError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1

    if a.cmd == "inspect":
        keys = sd.find(*a.filter) if a.filter else sd.keys()
        for k in keys:
            print(sd.describe(k))
        print(f"-- {len(keys)} keys", file=sys.stderr)
        return 0
    if a.cmd == "get":
        e = sd.get_entry(a.key)
        if e is None:
            print(f"キーが存在しません: {a.key}", file=sys.stderr)
            return 1
        print(json.dumps(e, ensure_ascii=False, indent=2))
        return 0
    if a.cmd == "money":
        for t, v in sd.game_money_all(a.dungeon_id).items():
            print(f"{t:12s} {key_game_money(t, a.dungeon_id)} = {v}")
        return 0

    # 編集系
    if a.cmd == "set":
        sd.set_value(a.key, _parse_scalar(a.value), a.type_tag)
    elif a.cmd == "add":
        delta = int(a.delta) if float(a.delta).is_integer() else a.delta
        sd.add_value(a.key, delta)
    elif a.cmd == "set-user-id":
        sd.set_user_id(a.user_id)
    elif a.cmd == "set-stage":
        sd.set_current_stage(a.stage, a.dungeon_id)
    elif a.cmd == "set-max-stage":
        sd.set_max_stage(a.stage, a.dungeon_id)
    elif a.cmd == "set-story-flag":
        sd.set_story_flag(a.story_id, a.dungeon_id, not a.off)
    elif a.cmd == "set-player-lv":
        sd.set_player_lv(a.status_type, a.lv, a.dungeon_id)
    elif a.cmd == "set-servant-lv":
        sd.set_servant_lv(a.servant_id, a.lv)
    elif a.cmd == "set-servant-awake-lv":
        sd.set_servant_awake_lv(a.servant_id, a.lv)
    elif a.cmd == "set-item":
        sd.set_item_num(a.item_id, a.num)
    elif a.cmd == "set-material":
        sd.set_material_num(a.material_id, a.num)
    elif a.cmd == "set-artifact-lv":
        sd.set_artifact_lv(a.artifact_id, a.lv)
    elif a.cmd == "set-defeat-count":
        sd.set_bounty_defeat_count(a.count)
    elif a.cmd == "set-money":
        sd.set_game_money(a.money_type, a.amount, a.dungeon_id)
    elif a.cmd == "add-money":
        sd.add_game_money(a.money_type, a.delta, a.dungeon_id)
    else:
        p.error("unknown command")

    sd.save_file(a.out, a.format)
    print(f"書き出しました: {a.out}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SaveEditorError as e:
        print(f"エラー: {e}", file=sys.stderr)
        sys.exit(1)
