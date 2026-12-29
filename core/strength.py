"""Pure offline estimator shared by the vault and classroom."""
from zxcvbn import zxcvbn

LEVELS = ("Very weak", "Weak", "Fair", "Strong", "Very strong")


def strength(password):
    # Bound offline estimation cost, including for imported long passphrases.
    return zxcvbn(password[:72])["score"] if password else 0


