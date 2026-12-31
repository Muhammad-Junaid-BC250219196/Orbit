import os

from cryptography.fernet import Fernet


def cipher():
    return Fernet(os.environ["TOKEN_KEY"])
