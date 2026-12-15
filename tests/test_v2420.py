"""v2.42.0: copy-sell alert price decimals (0.04 USDG, not 4E-14)."""
import os, sys
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
os.environ.setdefault("BOT_TOKEN","dummy")
os.environ.setdefault("PRIVATE_KEY","0x"+"0"*63+"1")
os.environ.setdefault("OWNER_ID","1")
os.environ.setdefault("OPENSEA_API_KEY","dummy")
sys.path.insert(0,ROOT)
import mintbot as B
fails=[]
def check(n,c):
    print(("PASS " if c else "FAIL ")+n)
    if not c: fails.append(n)
def alert(price,sym):
    return {"wallet":"0x"+"1"*40,"entry":{},"kind":"sale","name":"Nooddies",
            "token_id":"1642","price_wei":price,"symbol":sym,
            "chain":"robinhood","held":1,"link":"https://opensea.io/x"}
t=B._copy_sell_alert_text(alert(40000,"USDG"))
check("0.04 USDG renders as cents", "0.0400 USDG" in t and "E-14" not in t)
t=B._copy_sell_alert_text(alert(2050000,"USDG"))
check("2.05 USDG", "2.0500 USDG" in t)
t=B._copy_sell_alert_text(alert(10**16,"ETH"))
check("0.01 ETH unchanged", "0.0100 ETH" in t)
t=B._copy_sell_alert_text(alert(30000,"USDC"))
check("0.03 USDC", "0.0300 USDC" in t)
print("FAILURES:",fails)
sys.exit(1 if fails else 0)
