"""Makes the folder dist/ for the public website: the pages from site/, and the app's own pages with online.js.
Run: python build_online.py. Vercel runs it after every change."""
import pathlib
import shutil

HERE = pathlib.Path(__file__).parent
OUT = HERE / "dist"
PAGES = {"chat.html": "chat", "call.html": "call", "login.html": "login", "my.html": "my", "desk.html": "desk", "warn.html": "warn", "team.html": "team",
         "map.html": "map", "page.html": "rules", "privacy.html": "privacy"}
SCRIPT = '<script src="/storm.js"></script>'
# Words that are only true when the app runs on your own computer.
WORDS = {
    "The app is not running. Start app.py and reload this page.": "The website does not answer. Please reload this page.",
    "The app is not running. Start app.py and try again.": "The website does not answer. Please try again.",
    "The app is not running.": "The website does not answer. Please try again.",
    "A voice is turned into words on this computer. The sound is not sent out.": "Your browser turns a voice into words. Some browsers, such as Chrome, send the sound to their maker for that.",
    "Rules decide on this computer": "Rules decide",
    "The claim is saved on this computer": "The claim is saved in your own browser",
    "In one database file. Staff who sign in can open all claims. Customers who sign in can open only their own.":
        "Every visitor gets a private copy of the whole app. Our server opens it for a moment, does the work and forgets it. Other visitors never see it. Press Start over to delete it.",
    "Your voice stays on this computer.": "Your browser turns your voice into words. Some browsers, such as Chrome, send the sound to their maker for that.",
    " The AI can also run only on this computer, but slower. ": " ",
}


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(HERE / "site", OUT)
    used = set()
    for file, name in PAGES.items():
        text = (HERE / file).read_text()
        assert text.count(SCRIPT) == 1, file
        for old, new in WORDS.items():
            used |= {old} if old in text else set()
            text = text.replace(old, new)
        assert "app.py" not in text and "on this computer" not in text.replace("The AI runs on this computer", ""), file
        (OUT / f"{name}.html").write_text(text.replace(SCRIPT, '<script src="/online.js"></script>\n' + SCRIPT))
    assert used == set(WORDS), set(WORDS) - used
    for file in ("style.css", "storm.js", "house.js", "online.js"):
        shutil.copy(HERE / file, OUT / file)
    shutil.copytree(HERE / "photo", OUT / "photo", ignore=shutil.ignore_patterns("original*"))
    print("dist/ is ready")


if __name__ == "__main__":
    main()
