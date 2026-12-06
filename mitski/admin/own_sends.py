import discord.utils

from mitski.core.collections import BoundedSet

SENT = BoundedSet(5000)


def track():
    make = discord.utils._generate_nonce
    if getattr(make, "tracked", False):
        return

    def tracked():
        nonce = make()
        SENT.add(str(nonce))
        return nonce

    tracked.tracked = True
    discord.utils._generate_nonce = tracked


def sent_by_us(msg):
    nonce = getattr(msg, "nonce", None)
    return nonce is not None and str(nonce) in SENT
