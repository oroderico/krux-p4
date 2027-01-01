"""What Krux Lite adds to the encrypted QR code: a stricter look at the key, and a test of
the copy of the code.
"""

from embit import bip39
from krux.display import BOTTOM_PROMPT_LINE
from krux.krux_settings import t
from krux.pages import Page
from krux.themes import theme

KEY_ADVICE = "Whoever has the code can try keys without limit. Use 6 random words."
MIN_LEN, MIN_DISTINCT = 16, 6
STRONG_WORDS = 6
STRONG_LEN, STRONG_LEN_ONE_KIND = 20, 30


def key_strength(key):
    """Krux counts the kinds of characters, and Password1! has them all. Here only the
    length counts, and spaces separate words"""
    if len(key) < MIN_LEN or len(set(key)) < MIN_DISTINCT:
        return t("Weak")
    words = set(key.split())
    if len(words) > 1:
        strong = len(words) >= STRONG_WORDS and len(key) >= STRONG_LEN
    else:
        # Only letters may be words that are not separated
        one_kind = key.isalpha() or key.isdigit()
        strong = len(key) >= (STRONG_LEN_ONE_KIND if one_kind else STRONG_LEN)
    return t("Strong") if strong else t("Medium")


class CopyCheck(Page):
    """Reads a copy of the encrypted code, to know that it and the key open the seed"""

    def __init__(self, ctx):
        super().__init__(ctx, None)

    def run(self):
        """Asks for a copy until one is right or the user gives up"""
        while True:
            self.ctx.display.clear()
            self.ctx.display.draw_centered_text(
                "Test your copy?\n\nScan the photo or paper you made of the code."
            )
            if not self.prompt("", BOTTOM_PROMPT_LINE):
                return
            error = self._scan()
            if error is None:
                self.flash_success("The copy opens this seed")
                return
            self.flash_error(error)

    def _scan(self):
        """Returns what is wrong with the copy, or None"""
        from krux.pages.encryption_ui import decrypt_kef
        from krux.pages.qr_capture import QRCodeCapture

        data, _ = QRCodeCapture(self.ctx).qr_capture_loop()
        if data is None:  # user left the QR scanner
            return "Copy not tested"
        try:
            data = decrypt_kef(self.ctx, data)
        except KeyError:
            return t("Failed to decrypt")
        except ValueError:  # not encrypted, or declined to decrypt
            return "Copy not tested"
        if data != bip39.mnemonic_to_bytes(self.ctx.wallet.key.mnemonic):
            return "This is another seed"
        return None


def draw_advice(ctx, offset_y):
    """Under a key that is not strong"""
    ctx.display.draw_hcentered_text(KEY_ADVICE, offset_y, theme.fg_color)
