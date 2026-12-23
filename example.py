"""bokukoro3 ラッパーの使い方サンプル。

    python example.py

下の3パターンのうち、使うものだけ残して他は消してOK。
"""
from bokukoro3 import Account

# ===== パターン1: 新規アカウントを作る =====
acc = Account.create()
print("新規アカウント")
print("  user_id :", acc.user_id)
print("  パスワード:", acc.pw)          # ゲームの引き継ぎ用 (8文字)
print("  backup_key:", acc.key)        # CLI / load() 用 (全部)

# ===== パターン2: 既存アカウントを開いて編集して保存 =====
# acc = Account.load(user_id=384593992,
#                    key="6d98aeab-b709-47a7-87b8-8058340074f6")
#
# acc.set_money("MONEY", 999999)       # コイン
# acc.set_money("IAP_ITEM", 5000)      # 課金通貨
# acc.set_stage(100)                   # ステージ (現在+最大)
# acc.set_player_lv("attack", 50)      # プレイヤーレベル
# acc.set_servant_lv(1, 99)            # 下僕レベル
# acc.save()                           # サーバへ保存
#
# print("コイン:", acc.get_money("MONEY"))

# ===== パターン3: 引き継ぎパスワードだけで開く =====
# acc = Account.load_pw(user_id=384593992, pw="6d98aeab")
# acc.set_money("MONEY", 12345)
# acc.save()   # このとき新しい backup_key が acc.key に入る
