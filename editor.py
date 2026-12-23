"""ぼくころ3 セーブエディタ (BCSFE風・数字メニュー対話CLI)

起動:  python editor.py

流れ: 読み込み方法を数字で選ぶ → メインメニューを数字で選ぶ →
      項目を数字で選ぶ → 値を入れる → 7番でサーバへ保存
テキストコマンド (money / stage 100 など) も今まで通り使える。
依存: requests のみ (client.py / save_editor.py と同じフォルダに置く)
"""
import json
import random
import sys

from client import BokukoroClient, BokukoroError
from save_editor import SaveData, SaveEditorError

MONEY_TYPES = ["MONEY", "IAP_ITEM", "RELIC", "GOD_JUICE",
               "DUNGEON_PT", "GOD_BALL", "VIP_PT"]
MONEY_LABELS = {"MONEY": "コイン", "IAP_ITEM": "課金通貨", "RELIC": "レリック",
                "GOD_JUICE": "ゴッドジュース", "DUNGEON_PT": "ダンジョンPt",
                "GOD_BALL": "ゴッドボール", "VIP_PT": "VIP Pt"}
PLAYER_STATS = ["attack", "money", "critical"]


def ask(prompt):
    return input(prompt).strip()


def ask_int(prompt):
    """数字入力。空/キャンセルは None"""
    s = ask(prompt)
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        print("数字で入力してください")
        return None


class Editor:
    def __init__(self):
        self.save = None          # SaveData
        self.user_id = None
        self.backup_key = None
        self.dirty = False
        self.client = None

    # ---------- 読み込み ----------
    def load_from_server(self):
        uid = ask_int("user_id: ")
        if uid is None:
            return False
        key = ask("backup_key: ")
        c = BokukoroClient(user_id=uid)
        data = c.save_restore(key)
        if not isinstance(data, dict) or "_raw" in data:
            print("セーブ形式が想定と違います:", json.dumps(data)[:300])
            return False
        self.save = SaveData(data)
        self.user_id, self.backup_key, self.client = uid, key, c
        self.dirty = False
        print(f"取得OK: {len(self.save.keys())} キー")
        return True

    def load_from_file(self):
        path = ask("ファイル名 (.b64 / .json): ")
        self.save = SaveData.from_file(path)
        self.user_id = self.save.get_value("USER_ID_SAVE_KEY")
        self.dirty = False
        print(f"読み込みOK: {len(self.save.keys())} キー (user_id={self.user_id})")
        return True

    def create_account(self):
        for _ in range(20):
            uid = random.randint(100000000, 999999999)
            c = BokukoroClient(user_id=uid,
                               device_id="".join(random.choices(
                                   "0123456789abcdef", k=32)))
            r = c.login()
            if isinstance(r, dict) and r.get("result_code") == 0:
                break
        else:
            print("作成に失敗しました")
            return False
        self.user_id = uid
        self.client = c
        self.save = SaveData({})
        self.save.set_user_id(uid)
        import uuid
        self.backup_key = str(uuid.uuid4())  # 本物と同じGUID形式で自動生成
        self.dirty = True
        print(f"アカウント作成OK: user_id={uid}")
        print(f"backup_key: {self.backup_key}")
        print(f"引き継ぎパスワード: {self.backup_key[:8]} (backup_keyの先頭8文字)")
        print("ゲームで使うには: メニューの 7 で保存 → ゲームの引き継ぎ画面で")
        print(f"  ユーザーID {uid} と パスワード {self.backup_key[:8]} を入力")
        return True

    # ---------- 保存 ----------
    def upload(self):
        if self.user_id is None or not self.backup_key:
            print("user_id / backup_key が無いので保存できません。"
                  "8番でファイルに保存してください")
            return
        c = self.client or BokukoroClient(user_id=self.user_id)
        self.save.save_file(f"bokukoro_{self.user_id}_upload.b64")
        res = c.save_backup(self.backup_key, self.save.data)
        print("サーバ保存結果:", json.dumps(res, ensure_ascii=False)[:300])
        self.dirty = False

    def save_to_file(self):
        name = ask("ファイル名: ")
        if not name:
            return
        self.save.save_file(name)
        print("保存しました:", name)
        self.dirty = False

    def _changed(self, msg):
        self.dirty = True
        print("OK:", msg)

    # ---------- メニュー ----------
    def run(self):
        while True:
            print(f"\n=== メインメニュー (user_id: {self.user_id}) ===")
            print("1: 通貨")
            print("2: ステージ・進行")
            print("3: プレイヤーレベル")
            print("4: 下僕")
            print("5: アイテム・素材")
            print("6: キー検索・直接編集")
            print("7: サーバへ保存")
            print("8: ファイルに保存")
            print("0: 終了")
            sel = ask("番号: ")
            if sel == "":
                continue
            if not sel.isdigit():
                self._text_command(sel)   # テキストコマンド互換
                continue
            n = int(sel)
            try:
                if n == 0:
                    if self.dirty:
                        ans = ask("未保存の変更があります。終了しますか? (y/N): ")
                        if ans.lower() != "y":
                            continue
                    break
                elif n == 1:
                    self._menu_money()
                elif n == 2:
                    self._menu_stage()
                elif n == 3:
                    self._menu_player_lv()
                elif n == 4:
                    self._menu_servant()
                elif n == 5:
                    self._menu_items()
                elif n == 6:
                    self._menu_direct()
                elif n == 7:
                    self.upload()
                elif n == 8:
                    self.save_to_file()
                else:
                    print("その番号はありません")
            except (SaveEditorError, BokukoroError) as e:
                print("エラー:", e)

    def _menu_money(self):
        while True:
            print("\n--- 通貨 ---")
            for i, t in enumerate(MONEY_TYPES, 1):
                print(f"{i}: {MONEY_LABELS[t]} ({t}) = {self.save.get_game_money(t)}")
            print("0: 戻る")
            n = ask_int("番号: ")
            if n is None or n == 0:
                return
            if not (1 <= n <= len(MONEY_TYPES)):
                print("その番号はありません")
                continue
            t = MONEY_TYPES[n - 1]
            v = ask_int(f"{MONEY_LABELS[t]} の新しい値 (空で取消): ")
            if v is None:
                continue
            self.save.set_game_money(t, v)
            self._changed(f"{t}={v}")

    def _menu_stage(self):
        while True:
            cur = self.save.get_value("CURRENT_STAGE_SAVE_KEY1")
            mx = self.save.get_value("MAX_STAGE_SAVE_KEY1")
            df = self.save.get_value("BOUNTY_ENEMY_DEFEAT_COUNT_SAVE_KEY")
            print("\n--- ステージ・進行 (ダンジョン1) ---")
            print(f"1: 現在ステージ = {cur}")
            print(f"2: 最大到達ステージ = {mx}")
            print(f"3: 撃破数 = {df}")
            print("0: 戻る")
            n = ask_int("番号: ")
            if n is None or n == 0:
                return
            v = ask_int("新しい値 (空で取消): ")
            if v is None:
                continue
            if n == 1:
                self.save.set_current_stage(v, 1)
                self._changed(f"現在ステージ={v}")
            elif n == 2:
                self.save.set_max_stage(v, 1)
                self._changed(f"最大ステージ={v}")
            elif n == 3:
                self.save.set_bounty_defeat_count(v)
                self._changed(f"撃破数={v}")
            else:
                print("その番号はありません")

    def _menu_player_lv(self):
        while True:
            print("\n--- プレイヤーレベル (ダンジョン1) ---")
            for i, s in enumerate(PLAYER_STATS, 1):
                from save_editor import key_player_lv
                print(f"{i}: {s} = {self.save.get_value(key_player_lv(s, 1))}")
            print("0: 戻る")
            n = ask_int("番号: ")
            if n is None or n == 0:
                return
            if not (1 <= n <= 3):
                print("その番号はありません")
                continue
            v = ask_int("新しいレベル (空で取消): ")
            if v is None:
                continue
            s = PLAYER_STATS[n - 1]
            self.save.set_player_lv(s, v, 1)
            self._changed(f"{s} LV={v}")

    def _menu_servant(self):
        while True:
            print("\n--- 下僕 ---")
            print("1: レベル変更")
            print("2: 覚醒レベル変更")
            print("3: ピース数変更")
            print("0: 戻る")
            n = ask_int("番号: ")
            if n is None or n == 0:
                return
            sid = ask_int("下僕ID: ")
            if sid is None:
                continue
            v = ask_int("値 (空で取消): ")
            if v is None:
                continue
            if n == 1:
                self.save.set_servant_lv(sid, v)
                self._changed(f"下僕{sid} LV={v}")
            elif n == 2:
                self.save.set_servant_awake_lv(sid, v)
                self._changed(f"下僕{sid} 覚醒={v}")
            elif n == 3:
                self.save.set_servant_piece_num(sid, v)
                self._changed(f"下僕{sid} ピース={v}")
            else:
                print("その番号はありません")

    def _menu_items(self):
        while True:
            print("\n--- アイテム・素材 ---")
            print("1: アイテム所持数")
            print("2: 素材所持数")
            print("3: アーティファクト レベル")
            print("0: 戻る")
            n = ask_int("番号: ")
            if n is None or n == 0:
                return
            iid = ask_int("ID: ")
            if iid is None:
                continue
            v = ask_int("値 (空で取消): ")
            if v is None:
                continue
            if n == 1:
                self.save.set_item_num(iid, v)
                self._changed(f"アイテム{iid}={v}")
            elif n == 2:
                self.save.set_material_num(iid, v)
                self._changed(f"素材{iid}={v}")
            elif n == 3:
                self.save.set_artifact_lv(iid, v)
                self._changed(f"アーティファクト{iid} LV={v}")
            else:
                print("その番号はありません")

    def _menu_direct(self):
        while True:
            print("\n--- キー検索・直接編集 ---")
            print("1: キーワードでキーを探す")
            print("2: 全キー一覧")
            print("3: キーを指定して値を変える")
            print("4: キーを指定して加算する")
            print("0: 戻る")
            n = ask_int("番号: ")
            if n is None or n == 0:
                return
            if n == 1:
                word = ask("キーワード: ")
                for k in self.save.find(word):
                    print(" ", self.save.describe(k))
            elif n == 2:
                for k in self.save.keys():
                    print(" ", self.save.describe(k))
            elif n in (3, 4):
                key = ask("キー名: ")
                if not self.save.has(key):
                    print("そのキーはありません (1番で検索できます)")
                    continue
                print("現在:", self.save.describe(key))
                v = ask_int("値 (空で取消): ")
                if v is None:
                    continue
                if n == 3:
                    self.save.set_value(key, v)
                else:
                    self.save.add_value(key, v)
                self._changed(f"{key} -> {self.save.get_value(key)}")
            else:
                print("その番号はありません")

    # ---------- テキストコマンド互換 ----------
    def _text_command(self, line):
        parts = line.split()
        cmd, args = parts[0].lower(), parts[1:]
        try:
            if cmd == "money" and not args:
                for t in MONEY_TYPES:
                    print(f"  {t}: {self.save.get_game_money(t)}")
            elif cmd.upper() in MONEY_TYPES and args:
                t, v = cmd.upper(), args[0]
                if v.startswith("+"):
                    self.save.add_game_money(t, int(v[1:]))
                else:
                    self.save.set_game_money(t, int(v))
                self._changed(f"{t}={self.save.get_game_money(t)}")
            elif cmd == "stage" and args:
                self.save.set_current_stage(int(args[0]), 1)
                self._changed(f"現在ステージ={args[0]}")
            elif cmd == "upload":
                self.upload()
            else:
                print("番号で選んでください (テキスト入力は money / MONEY 999 / "
                      "stage 100 / upload のみ対応)")
        except (SaveEditorError, BokukoroError, ValueError) as e:
            print("エラー:", e)


def main():
    ed = Editor()
    print("ぼくころ3 セーブエディタ")
    print("1: サーバから取得 (user_id + backup_key)")
    print("2: ローカルファイルから読み込み")
    print("3: 新規アカウント作成")
    choice = ask("番号: ")
    try:
        ok = {"1": ed.load_from_server,
              "2": ed.load_from_file,
              "3": ed.create_account}.get(choice, lambda: False)()
    except (BokukoroError, SaveEditorError, ValueError) as e:
        print("読み込みエラー:", e)
        sys.exit(1)
    if not ok or ed.save is None:
        print("終了します")
        sys.exit(1)
    ed.run()


if __name__ == "__main__":
    main()
