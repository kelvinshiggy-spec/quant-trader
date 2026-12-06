"""Forgiving TopstepX API setup (Practice account first). Nothing is traded.

    python -m qt.topstep.setup_key

* the API key can come from the clipboard: copy it with TopstepX's copy button, then just press Enter at the key prompt
  (macOS pbpaste); or paste it at the hidden prompt. The key is never printed: only its length and first/last characters.
* the login is tested BEFORE anything is saved; a failed login explains the ProjectX error code and saves nothing."""
from __future__ import annotations

import getpass
import os
import subprocess
import sys

HELP = {
    "3": "InvalidCredentials: the username + key pair does not match an active key. ProjectX wants your TopstepX "
         "sign-in USERNAME (not your email, not an account name). Check the key is the newest one and pasted whole.",
    "7": "AgreementsNotSigned: open TopstepX / ProjectX, accept the pending agreements, then run this again.",
    "9": "ApiSubscriptionNotFound: the API subscription is not active/linked (dashboard.projectx.com > Subscriptions, "
         "then TopstepX > Settings > API > ProjectX Linking).",
    "10": "ApiKeyAuthenticationDisabled: Topstep has disabled API-key login for this user; contact Topstep.",
}


def _clipboard() -> str:
    try:
        return subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def _mask(k: str) -> str:
    return f"{len(k)} characters, starts '{k[:3]}', ends '{k[-2:]}'" if len(k) >= 6 else f"{len(k)} characters"


def main():
    from .__main__ import ROOT, _local, _save_local
    from .state import AccountState
    print("TopstepX API setup (Practice account first). Nothing is traded by this step.\n")
    if "--saved" in sys.argv:
        from .__main__ import _env
        e = _env()
        user, key0 = e.get("TOPSTEPX_USER", ""), e.get("TOPSTEPX_API_KEY", "")
    else:
        user, key0 = "", ""
    user = user or input("TopstepX username (the one that worked, e.g. your login email): ").strip()
    if not user:
        sys.exit("No username entered; nothing saved.")
    if not key0:
        print("\nAPI key: copy it with the copy button in TopstepX (Settings > API), then press Enter here to use the\n"
          "clipboard. Or paste it now (it stays hidden) and press Enter.")
    key = key0 or getpass.getpass("API key (Enter = use clipboard): ").strip()
    src = "saved file" if key0 else "typed/pasted"
    if not key:
        key, src = _clipboard(), "clipboard"
    if len(key) < 20 or " " in key:
        sys.exit(f"\nThe key from the {src} looks wrong ({_mask(key)}). Copy it again with the copy button and rerun:\n"
                 "  ~/quant-trader/.venv/bin/python -m qt.topstep.setup_key")
    print(f"  Key received from the {src}: {_mask(key)}")
    from .broker import TopstepBroker, name_kind
    env = dict(os.environ, TOPSTEPX_USER=user, TOPSTEPX_API_KEY=key)
    b = TopstepBroker(user=user, api_key=key, env=env)
    print("  Logging in to TopstepX ...")
    try:
        accts = b._post("Account/search", {"onlyActiveAccounts": True}).get("accounts") or []
    except Exception as e:  # noqa: BLE001
        import re
        m = re.search(r"error (\d+)", str(e))
        sys.exit(f"\nLogin failed: {e}\n{HELP.get(m.group(1) if m else '', '')}\nNothing was saved.")
    ROOT.mkdir(parents=True, exist_ok=True)
    p = ROOT / ".env"
    p.write_text(f"TOPSTEPX_USER={user}\nTOPSTEPX_API_KEY={key}\n")
    os.chmod(p, 0o600)
    print("  Login OK. Credentials saved (file readable only by you).\n\nActive accounts on this login:")
    for a in accts:
        print(f"  id {a.get('id')}  {a.get('name')}  balance {a.get('balance')}  canTrade {a.get('canTrade')}"
              f"  (looks like: {name_kind(a.get('name', ''))})")
    prac = [a for a in accts if name_kind(a.get("name", "")) == "practice"]
    if not prac:
        print("\nNo PRACTICE account is listed yet. Activate it in the Topstep dashboard (Accounts > Add-ons >\n"
              "Practice Account), wait a few minutes, then run this again. Nothing will be traded meanwhile.")
        return
    dflt = str(prac[0].get("id")) if len(prac) == 1 else ""
    raw = input(f"\nId of the PRACTICE account{f' [Enter = {dflt}]' if dflt else ''}: ")
    import re
    pid = re.sub(r"[^0-9A-Za-z-]", "", raw) or dflt
    row = next((a for a in accts if pid in (str(a.get("id")), str(a.get("name")))), None)
    if row is None or name_kind(row.get("name", "")) not in ("practice", "unknown"):
        sys.exit(f"{raw!r} is not one of the practice accounts above ({[(a.get('id'), a.get('name')) for a in prac]}); "
                 "credentials kept, account not chosen. Run this again and just press Enter at that question.")
    pid = str(row.get("id"))
    loc = _local()
    loc.update(active_account=pid, active_kind="practice", allowed_kinds=["practice"],
               account_allowlist=sorted(set(loc.get("account_allowlist", []) + [pid])))
    _save_local(loc)
    st = AccountState.load(pid, ROOT)
    if st.start_balance is None:
        st.kind, st.start_balance = "practice", float(row.get("balance") or 150000)
        st.peak_eod = st.expected_balance = st.start_balance
        st.save(ROOT)
    print(f"\nSaved. Practice account {pid} allowlisted. Next:\n  ~/quant-trader/.venv/bin/python -m qt.topstep check")


if __name__ == "__main__":
    main()
