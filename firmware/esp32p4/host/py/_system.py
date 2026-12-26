"""The _system module (modules/esp/mod_system.c), which wipes the memory of the
board and restarts it"""

import umachine

crashed = False  # set by host_main.py


def restart():
    """Ends the program: with an error when Krux stopped with one"""
    if crashed:
        umachine.finish("CRASHED", 2)
    umachine.finish("RESET")


def power_off():
    """Ends the program, on a board that sleeps until BOOT is pressed"""
    umachine.finish("POWER OFF")
