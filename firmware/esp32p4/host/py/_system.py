"""The _system module (modules/esp/mod_system.c), which wipes the memory of the
board and restarts it"""

import umachine

crashed = False  # set by host_main.py


def restart():
    """Ends the program: with an error when Krux stopped with one"""
    if crashed:
        umachine.finish("CRASHED", 2)
    umachine.finish("RESET")
