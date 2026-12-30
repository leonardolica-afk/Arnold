"""0.80: no password is built into the vault any more."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.80",
    short="The vault for private details no longer has a built-in password: you choose your own the first time you open it. A vault from an earlier version opens once more with the old one, and shows nothing until you have replaced it.",
    deep="The vault is one encrypted file. Until now it opened for the first time with a password that stood in my source code, and my source code is public. That password is gone. The first time you open the vault, the page asks for a password twice, at least eight characters, and only then makes the file.\n"
         "The password itself is never stored: a slow calculation turns it into the key, and wrong attempts must wait longer and longer. "
         "A vault made by an earlier version may still be on the old temporary password. It opens with that one, because nothing else can decrypt it, but then it shows a single page: choose a new password. Until that is done no detail is shown, saved or given to a model. The mark that says so is protected by the encryption, so editing the file does not remove it.",
    before="A new vault opened with a published temporary password, and a banner asked to change it. Whoever ignored the banner had a locked box whose key hung beside it.",
    why="A secret that everybody can read protects nothing. The change had been finished on another branch since 18 December and waited for a decision; the owner said to go on with it.",
    cost="There is one more step before the first use, and no recovery: a forgotten password means the details are lost.",
    checked="Tests cover creating, refusing short or repeated passwords, an old vault before and after its new password, and that no detail reaches a model before it. The three pages were looked at. Nobody has yet created a vault in the real window.",
    files=("src/arnold/core/vault.py", "src/arnold/ui/vault_page.py"),
    see=("part.vault",),
    words="vault password first use temporary default encryption security cofre senha primeira vez segurança",
    draw=(
        draw.system("From your password to your details", "What happens when you open the vault.",
                    [("you", "Your password", "Only you know it.", "person", "you"), ("slow", "Slow calculation", "Makes guessing expensive.", "clock", "lock"), ("key", "Key", "In memory while it is open.", "lock", "lock"), ("file", "Encrypted file", "On your disk.", "database", "lock"),
                     ("page", "Your details", "On the page, until it locks.", "document", "use"), ("model", "Local model", "Only if you allow it.", "brain", "use")],
                    [("you", "slow"), ("slow", "key"), ("key", "file", "opens"), ("file", "page"), ("page", "model", "if allowed", "control")],
                    [("The first time", [("you", "Choose", "You choose a password and type it twice."), ("slow", "Calculate", "A slow calculation turns it into a key."), ("file", "Create", "An empty vault is written, encrypted with that key.")]),
                     ("Every other time", [("you", "Type", "You type your password."), ("key", "Try the key", "A wrong key opens nothing, and the next try must wait."), ("page", "Open", "Your details appear, and the vault closes by itself after a while.")])],
                    [("you", "You"), ("lock", "The lock"), ("use", "What it opens")]),
        draw.versus("Before and now", "What protects a new vault.", ["Until 0.79", "Since 0.80"], [("First password", "Built in, public", "Yours"), ("On the old password", "Works, with a banner", "Nothing is shown"), ("Shortest password", "8 characters", "8 characters"), ("Forgotten password", "Details are lost", "Details are lost")]),
        draw.graph("What the page shows", "Three doors, one after the other.", [("a", "Is there a vault?", "One file on this computer.", "decision"), ("c", "Create it", "With your password.", "end"), ("b", "The old temporary one?", "Marked in the file.", "decision"), ("n", "Choose a new one", "Nothing else works before.", "end"), ("d", "Your details", "Until it locks.", "end")],
                   [("a", "c", "no"), ("a", "b", "yes"), ("b", "n", "yes"), ("b", "d", "no")], layout="flow"),
    ),
)
