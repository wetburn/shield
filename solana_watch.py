import os
from solana.rpc.api import Client
from solders.pubkey import Pubkey

from db import get_holder_balance, upsert_holder_balance

RPC_HTTP = os.getenv("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
client = Client(RPC_HTTP)

TOKEN_PROGRAM_ID = Pubkey.from_string("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
ASSOCIATED_TOKEN_PROGRAM_ID = Pubkey.from_string("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL")

def find_associated_token_address(mint: str, owner: str) -> Pubkey:
    mint_pk = Pubkey.from_string(mint)
    owner_pk = Pubkey.from_string(owner)
    seeds = [bytes(owner_pk), bytes(TOKEN_PROGRAM_ID), bytes(mint_pk)]
    (ata, _) = Pubkey.find_program_address(seeds, ASSOCIATED_TOKEN_PROGRAM_ID)
    return ata

def fetch_holder_token_amount(token_mint: str, owner: str) -> str:
    try:
        ata = find_associated_token_address(token_mint, owner)
        resp = client.get_token_account_balance(ata)
        if resp.value is None:
            return "0"
        return resp.value.amount  # entero string (sin decimales)
    except Exception:
        return "0"

def get_token_supply_info(token_mint: str) -> tuple[int, int]:
    """
    Devuelve (supply_int, decimals). Si falla, (0, 0).
    """
    try:
        r = client.get_token_supply(Pubkey.from_string(token_mint))
        v = r.value  # type: ignore[attr-defined]
        supply = int(v.amount)  # entero string
        decimals = int(v.decimals)
        return supply, decimals
    except Exception:
        return 0, 0

def detect_sells(token_mint: str, holders: list[str], percent_drop_threshold: float = 0.02, cb=None):
    """
    Llama cb(event) cuando una wallet baja su balance >= threshold.
    event = { tokenMint, holder, prev:int, now:int, sold:int, drop:float }
    """
    for h in holders:
        now_amt_s = fetch_holder_token_amount(token_mint, h)
        last_amt_s = get_holder_balance(token_mint, h)
        try:
            now = int(now_amt_s)
        except Exception:
            now = 0
        if last_amt_s is not None:
            try:
                prev = int(last_amt_s)
            except Exception:
                prev = 0
            if prev > 0 and now < prev:
                sold = prev - now
                drop = sold / prev
                if drop >= percent_drop_threshold and cb:
                    cb({"tokenMint": token_mint, "holder": h, "prev": prev, "now": now, "sold": sold, "drop": drop})
        # actualizamos el snapshot
        upsert_holder_balance(token_mint, h, now_amt_s)
