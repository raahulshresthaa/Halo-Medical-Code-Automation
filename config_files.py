# config_files.py
"""Where the app's settings and login .txt files live.

They used to sit loose next to the app (nav_*.txt, azure_*.txt, api_key.txt, sp_*.txt,
settings.txt). They now go in a 'config' folder next to it. A file that is still in the old
place is used from there, so an app folder that hasn't been tidied yet - the VM - keeps working
without anyone moving anything first. Anything the app writes goes into the folder.

update_waiting.txt is NOT one of these: it stays next to the exe, where people put it by hand.
"""
import os

CONFIG_FOLDER = 'config'


def config_path(filename):
    """The file to read: in the config folder, or in the old place if it is only there."""
    new = os.path.join(os.getcwd(), CONFIG_FOLDER, filename)
    old = os.path.join(os.getcwd(), filename)
    if not os.path.exists(new) and os.path.exists(old):
        return old
    return new


def config_write_path(filename):
    """The file to write: always in the config folder, which is made if it isn't there yet."""
    folder = os.path.join(os.getcwd(), CONFIG_FOLDER)
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, filename)
