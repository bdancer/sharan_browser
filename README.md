<div align="center">

<img src="docs/icon.png" width="112" alt="The app's icon">

# Sharan Browser

### The address bar is where your thumb is.

A web browser for Sailfish OS.<br>
Part of [Sharan](https://github.com/bdancer/sharan). Built on [Helium](https://github.com/imputnet/helium), but not an official Helium build.

<br>

<img src="docs/browser.png" width="880" alt="Six open tabs, the article about the carp with the address bar below it, and a video playing on YouTube">

<sub>Pictures from the phone. The articles are from Wikipedia. <i>Шаран</i>, the name of this browser, is Bulgarian for carp.</sub>

</div>

## Install

The package is at [sailfish.bnblab.io](https://sailfish.bnblab.io/), with [all steps](https://sailfish.bnblab.io/install.html).

## What You Can Do

- **Reach everything with one thumb.** The address, the tabs and the menu are at the bottom. Scroll down and the bar leaves; scroll up and it is back. Websites use the whole screen, up to the space beside the camera.
- **Switch tabs quickly.** Swipe along the bar for the next tab, or swipe it up to see all tabs as cards. A tab you closed by mistake comes back with Undo, for 4 seconds. At the next start your tabs are there again; a setting turns that off.
- **Browse without ads.** uBlock Origin is built in and on. Tap the shield to see how much it blocked, or to allow ads on one website.
- **Keep some tabs private.** They are purple, so you always know. History, cookies and what you typed are gone when you close the last of them. Downloads and bookmarks stay.
- **Type less.** Suggestions appear right above the keyboard, the best one nearest to your thumb. Searches go to DuckDuckGo until you choose another one.
- **Watch videos in full screen.** Turn the phone for a wide picture, swipe down to leave. The screen stays on while a video plays.
- **Send photos and files.** When a website asks for one, choose it from the phone or open the camera.
- **Settings, history, bookmarks and downloads** have pages made for the phone.
- **Keep websites away from the rest of your phone.** The browser runs in Sailfish's own sandbox, and each website in Chromium's inside it. Of your folders it sees three: Downloads, where it saves files, and Pictures and Videos, which it can only read, and the same three of your Android apps. Your documents, music and memory cards stay out of reach.

The bar, the cards and the menus wear your Sharan theme and change along with it, and websites learn whether it is light or dark. Without Sharan the browser uses Tokyo Night, a dark blue theme.

## Not There Yet

- Share copies the address. The phone's share menu does not open yet.
- No tab groups, and no page for adding extensions.
- Websites get no camera, no location and no notifications: the answer is no, without a question. The microphone works.
- Passwords you let the browser save are in its folder without a key of the phone's. Who can read that folder can read them.
- No printing.
- English only.
- Tested on the Jolla Phone (2026) with Sailfish OS 5.2 only; other phones may have problems.
- One package for every phone. On a system without user namespaces, as some community ports are, the browser starts without Chromium's own sandbox and says so in its log.

Not made or supported by the maker of Sailfish OS or by Helium.

## Build

You need a Linux PC (x86_64) with Docker, [uv](https://docs.astral.sh/uv/), and patience. `build.py` fetches Helium's own Linux packaging, builds it for the phone, and puts the changes from `patches` on top. The sources of Chromium and Helium are not stored here; the script downloads them and checks them the way Helium does.

| | What you need | Our PC |
|---|---|---|
| Processor | x86_64, the more cores the better | Intel Core i5-12600H, 12 cores and 16 threads. The build used 12 threads at low priority |
| Memory | 32 GB | 32 GB. The build may use 24 GB, the rest goes to swap |
| Free disk space | 60 GB, on an SSD | 50 GB used on an NVMe SSD, and about 0.7 GB more for each packed version |
| Download | 4 GB of sources, and the build container | 4 GB |
| First build | plan 5 to 10 hours | just under 5 hours |
| Build after a small change | a few minutes | 2 to 4 minutes |

With fewer cores the first build takes longer: with 6 threads we would expect about 10 hours, but haven't measured it. We haven't tried less than 32 GB of memory either. The limits for threads and memory are in `LIMITS` at the top of `build.py`. Change them to fit your PC.

    uv run --no-project build.py            # lists the steps
    uv run --no-project build.py image
    uv run --no-project build.py prepare
    uv run --no-project build.py patch
    uv run --no-project build.py compile    # runs on its own for hours
    uv run --no-project build.py status
    uv run --no-project build.py pack NAME  # dist/NAME.tar.gz
    uv run --no-project test/release.py NAME      # all checks below, about half an hour; package.py wants them passed
    uv run --no-project package.py NAME VERSION   # dist/rpm/sharan-browser-VERSION-1.aarch64.rpm and .tar.gz

On the phone, with developer mode on:

    devel-su rpm -U sharan-browser-VERSION-1.aarch64.rpm  # install
    devel-su rpm -e sharan-browser                        # remove; your data stay in ~/.local/share/helium

The package brings what Sailfish OS lacks: a few libraries and a small Python from Debian (their versions are in `licenses/debian-packages.txt` in the package), and the Wayland relay of [obsidian-sailfish](https://github.com/solboki/obsidian-sailfish) (MPL-2.0), which lets the browser use the phone's keyboard. It needs nothing from other package sources.

You can also unpack the `.tar.gz` anywhere and start `helium/helium.sh`. Its data then stay in `helium/data`. Such a copy has a name of its own for the home screen (its relay runs under the path of `helium.sh`): it is not the installed browser's window, and it does not get the height beside the camera hole.

## Test

All of these run on the PC, which imitates the phone's processor:

    uv run --no-project test/emulated.py NAME                # starts, and websites see a phone
    uv run --no-project test/phone_window.py NAME            # the phone interface in a window of the phone's size
    uv run --no-project test/phone_window.py NAME --full     # into full screen and out of it, each way
    uv run --no-project test/phone_window.py NAME --look     # places and colors, measured in the pictures
    uv run --no-project test/phone_window.py NAME --hidden   # a window that nobody sees draws nothing
    uv run --no-project test/phone_window.py NAME --newtab   # the start page: Remove for what a finger holds, the switches
    uv run --no-project test/release.py NAME                 # these and the other parts in a row
    uv run --no-project test/package.py dist/rpm/....tar.gz  # launcher, relay, a second start

How the phone interface works, and what was measured on the phone, is in [docs/phone-interface.md](docs/phone-interface.md).

License: GPL-3.0, like Helium.
