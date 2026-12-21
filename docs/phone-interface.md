# Phone interface

Engineering note, 2026-12-12, for Chromium 159.0.8154.58 / Helium 0.23.1.1. Facts come from reading that
source. All patches are built, and `test/phone_window.py` passes under emulation. What ran on the phone is in
"On the phone"; what is only assumed is marked *(guess)* or *(untested)*.

Goal: the address bar at the bottom (a setting moves it to the top), a swipe along it changes tabs, a swipe
up opens the tabs as cards, the bar leaves while scrolling, menu and shield as sheets from the bottom,
suggestions right above the keyboard. The website reaches the upper edge, beside and behind the notch.
Not included: tab groups, extensions (the extension system stays in the build, the ad blocker runs on it).

## Decision

| Part | Built as |
|---|---|
| Window, address bar, its motion, suggestions | Chromium's own Views, in a normal browser window with a layout class of ours |
| Tab cards, menu, shield | one HTML page, `chrome://phone`, over the website |
| Start page | `chrome://phone-start`, in the place of `chrome://newtab`; shows the phone's own history only |
| Settings, history, downloads, bookmarks, the file chooser | pages of ours at Chromium's addresses, see below |

All of it is behind `--phone-ui`. Without the switch the desktop layout runs unchanged.

**Why not Chromium's HTML browser window (kWebium).** It is an unfinished experiment:
- about 55 functions of the window and 30 of the address bar are `NOTIMPLEMENTED` stubs;
- its websites are embedded child views. Those never report how far the bar has been scrolled away, so a
  bar that leaves with the finger would need new engine code;
- it needs a second renderer process before anything is visible;
- Helium removes its pages from the build, and Chromium's older touch tab strip no longer exists.

**Why not the Android interface.** It is Java on Android's own toolkit and cannot be built for Linux.

## The bar that leaves: the first test

The engine has most of what is needed. `cc::BrowserControlsOffsetManager` handles bars at the top and the
bottom and reports the visible share with every frame on desktop Linux too (ChromeOS uses it for its top bar).

- The website always has the full height and lies behind the bar.
- `BrowserWebContentsDelegate` tells the renderer the heights of the bar (64) and of the strip beside the
  notch (27), which is a "top bar" for the engine.
- `PhoneBarSlide` receives the visible shares and moves the bar's layer. Nothing is laid out or painted.
- When the bar comes to rest, the website is laid out once for the new height.

Changed in the engine: the bar at the bottom reports its share on Linux as it does on Android, and the two
move apart from each other, because the bar comes back with any scroll up and the strip only at the top of
the page.

The bar is 12 + 40 + 12 high. A finger in the 12 above and below the address counts for the address and what is
in it, and the buttons are as high as the bar. A swipe that starts in the lowest 41 units belongs to the shell
(101 px), so the swipe up for the tabs ignores it.

Cost that only the phone can show: each change of the share makes a new surface id for the website, so the
browser and renderer frames must wait for each other.

**Measured on the phone**, 13 December 2026, `test/scroll.py` with `--swipes=back,bar,back,bar,back,bar,back,bar`, once as it
is and once with `--phone-bar-top` (the bar stays). The limits were chosen before: at most 5 % more refreshes without a
new picture, and never two in a row.

| Middle of 8 swipes | Bar moves | Bar stays |
|---|---|---|
| Refreshes without a new picture, of about 94 | 4.9 | 1.8 |
| Two of them in a row | never | never |
| Unevenness of the steps, units | 3.5 | 2.1 |

So the bar keeps following the finger. The way out, if a later Chromium fails this: the bar leaves in one 0.2 s
animation after the direction changes, which needs no new surface for each frame.

## Scrolling

Release 11 scrolled unevenly and did not glide. `test/scroll.py` writes the swipes of a finger into the touch screen's device,
with the rhythm of a real one, and compares what each refresh of the screen showed with the finger. It fails beyond its
limits. Run it after each update of Chromium.

| Middle of 10 swipes | Release 11 | Release 12 |
|---|---|---|
| Page behind the finger | 42 ms | 31 ms |
| Unevenness of the steps | 11.9 units | 2.0 units |
| Frames that were never shown | 13 % | 1.5 % |
| Glide after a normal swipe (an iPhone: about 720) | 0 units | 645 units |
| Time constant of the glide (an iPhone: 500) | none | 490 ms |

The causes, in the order in which they were found:

- **No glide:** Sailfish numbers fingers as the kernel does, without an end. Chromium's `VelocityTracker` knows 0 to 31 and forgot
  the others. `wayland_touch.cc` hands out small numbers.
- **The rhythm of the screen** is 90.4 Hz, not the 90 that `wl_output` says, and nobody told the browser when a refresh is.
  `gl_surface_wayland.cc` learns both from the frame callbacks (the best fit over the last 5 seconds), and a frame
  begins 2 ms after a refresh. It has the whole interval then.
- **The touch screen reports 84.5 times a second**, so about every 180 ms there is a refresh without a report: the page stood still and
  jumped twice as far at the next one. `UpdateScrollPredictorInputMapping` and `ScrollPredictorRefinedHasPrediction`, which
  Chromium has on for Android only, put the finger's place at the time of each frame, 5 ms in the past. Reports that came late
  get the time they should have had (`steady_ticks.h`).
- **At the lift** the last piece of the way was put on top of the glide's first step. `ResampleScrollEventsForFling`.
- **The first 30 units** of a swipe did nothing. `--touch-slop-distance=5` makes that 10, as on an iPhone.
- **The glide** has the iPhone's curve in the phone interface: the speed falls by 0.2 % each millisecond.

## Patches

| Patch | Step |
|---|---|
| 0010, 0011 | Switch, window without a frame, layout with the bar at the bottom |
| 0012 | The bar that leaves: the first thing to measure |
| 0013, 0014 | Contents of the bar, sizes, the phone's theme |
| 0015, 0016 | `chrome://phone`: tab cards, Undo, Close All Tabs, search in tabs, private tabs, menu |
| 0017, 0018 | Shield: count and switch per site |
| 0019 | Suggestions above the keyboard, best match nearest to the thumb |
| 0020 | Swipes on the bar; the tab beside this one does not slide in yet, it is there at once |
| 0021 | Dialogs, permissions, downloads, Find in Page at 413 units width; each dialog has to be looked at |
| 0022 | The bar's margins, and the lower edge left to the shell |
| 0023 | The website up to the upper edge |
| 0024 | The start page |
| 0025 | A window comes to the front |
| 0026 | Full screen: the hint, the swipe down, the display stays on |
| 0027 | The pictures on the tab cards |
| 0028 | The built-in pages and the file chooser |
| 0029-0031 | The rhythm of the screen, the finger's times, and how a page glides |
| 0032-0033 | A media player on the bus only while there is media; the window ends without a question |
| 0034-0035, 0038 | Landscape; menus and dialogs for a finger |
| 0036 | Error pages, the camera for the file chooser |
| 0037 | No size is kept from one start to the next |
| 0039 | The lower address |
| 0040, 0041 | The package's version and the browser's name on the page about it |
| 0042 | Tab cards and menu come once they are drawn |
| 0043 | A window that the shell hides draws nothing |
| 0044 | Private tabs end with the last one; a sheet whose process died comes back; Desktop Site in the hints too |
| 0045 | The tabs of the last time at the start |
| 0046 | An open lock without encryption, no address for the built-in pages, the button that clears the address |
| 0047 | Buttons of 48 units, sides of 18, the filled tabs button of a private window |
| 0048 | The shield and the switches for Helium's services say what is true |
| 0049 | The folders of Android apps, and only folders that can be written to for saving |
| 0050 | Messages from the built-in pages are checked; History knows its end |
| 0051 | A window rests when the shell has shown it once: on the phone the surface never "has a picture" |
| 0052 | The shield follows the blocker, which says what it does after the page has loaded |
| 0053 | The start page: Recently Viewed, Remove for what a finger holds, a switch in Settings for each list |
| 0060 | Website tiles in RGBA where the graphics layer has no BGRA textures (Qualcomm); before, the window stayed black |

## What a window is told, and what the launcher decides

- **Hidden:** the shell tells each window whether somebody sees it (`qt_surface_extension`, `onscreen_visibility`):
  it is hidden or minimized when another app or the home screen is in front. The browser takes that as X11's
  occlusion: websites get `visibilitychange` and their timers slow down, and the compositor of the window stops,
  so nothing is drawn. It did draw before, as fast as it could, because `--disable-gpu-vsync` is needed (see
  `package/helium.sh`). A window whose picture is being recorded at that time goes on, and so does one that the
  shell has not shown yet (it shows a window only once it has a picture). `test/phone_window.py NAME --hidden`
  counts the pictures that are handed over. On the phone, with a page that moves all the time: 90 pictures a
  second on the screen and 107 % of one processor core; behind the home screen no picture and 2 % of a core;
  a window behind the browser's own second window draws nothing either. The battery itself is not measured.
- **The home screen's end:** the relay asks the browser to end when the compositor's side is gone, so that it
  writes its data, and says so with the time in `relay.log`.
- **A long address:** the phone's graphics driver ends a program whose command line is longer than 1 KB. An
  address of more than 100 bytes therefore comes with a second start (`package/helium.sh`), which passes it on
  before the driver is loaded.
- **Private tabs** end when the last of them is closed: the private window goes and the normal one comes to the
  front. Before, a new private tab was opened in its place and the cookies stayed until the browser ended.
- **Tabs at the start:** as left the last time, the default in the phone interface. "Keep Tabs" in Settings.
- **Camera, location, notifications:** the launcher turns them off with Chromium's own switch for that
  (`PermissionsKillSwitch`), so a website gets a no and nobody is asked for something that cannot work: the jail has
  no way to them. Settings has no rows for them. When the package gets the permissions, the flags and the rows come back.
- **Graphics inside the main process:** the phone's driver works only there (`--in-process-gpu`), so a fault in it
  takes the browser along, and it is not in a jail of its own inside the browser. WebGPU is off for that reason.
  A process of its own needs buffers the driver can share (GBM, dmabuf) *(not there)*.
- **Passwords:** `--password-store=basic`, no key from the phone. The jail keeps other apps out of the folder.
- **No printing:** built with `use_cups=false`, so no printer library comes from Debian.
- **The launcher file** is `sharan-browser.desktop` since 0.1.18 (`helium.desktop` before). The jail finds its
  profile, `/etc/sailjail/permissions/sharan-browser.profile`, by that name, and asks for the permissions once
  more after the update. Data stay in `~/.local/share/helium`. Links from other apps: the package's `%post` names
  it in `/usr/share/applications/mimeapps.list`, the system's list of defaults; before, it was the first browser
  by the alphabet. `X-Sharan-Renamed-From` is for a home screen that keeps the icon's place.

## On the phone

Releases 6 and 7, 12 December 2026, steered over the DevTools protocol. Nobody touched or saw the screen: a
picture of the whole screen is refused to programs outside the group `privileged`, and DevTools shows only the
website. The plain `--phone-ui` ran there, without the strip beside the notch. Release 10 was then used with
a real finger in `--phone-ui=full`, with a picture of the whole screen after each step.

| What | Measured |
|---|---|
| Drawing | through the GPU (Mali-G610, OpenGL ES 3.2 by way of libhybris) |
| Start | the first answer after 0.6 s |
| Five drags over a Wikipedia article | 445 of 487 frames at 90 Hz; the first three drags 293 of 296 |
| Flings into parts not painted yet | stalls of 30 to 80 ms, once about 240 ms |
| Work while scrolling | 97 % of one core in all, the compositor 39 % |
| At rest | about 1 % of one core |
| Memory | about 350 MB of its own with two tabs |
| Keyboard | the website shrinks from 811 to 484 units in one step, and grows back in one |
| End | 10 of 10 clean |

- Part of the frames missing in the last drags had nothing new to show: the touches of the test came in pairs.
- The stalls are the painting of the website on the GPU. It shares one thread with the drawing of the window,
  because the GPU code runs in the main process.
- The bar left and did not come back before the top of the page: without a strip the two did not move apart.
  Fixed in release 8.
- `Input.synthesizeScrollGesture` scrolls nothing here, and leaves an observer that keeps the browser at 7 %.
  Use `Input.dispatchTouchEvent`.

What only the phone showed, all fixed in release 10:

- **Size of the sheets:** the compositor maximizes every window. `Widget::GetSize()` is the size without that,
  so the tab cards had 630 of 2272 px. `GetWindowBoundsInScreen()` is right.
- **Private tabs** are in a window of their own, and there was no way back from it: the compositor has no
  `xdg_activation_v1`, and hiding and showing the window does not bring it to the front either. Qt's
  `qt_surface_extension` has a request for it. It is sent when the browser shows a window on somebody's request
  (a card, a link from another program), not for a website that asks.
- **Link address bubble:** Chromium shows the address of a link under the mouse in a corner, for a touch too,
  over the bar. It is off.
- **Font:** Chromium takes the font of its interface from fontconfig, with no name, and that is DejaVu Sans on
  the phone. `package/fonts.conf` is for the browser only and names the phone's own font. Chromium has a
  fontconfig of its own inside: `fc-match` on the phone does not say what the browser gets, `FC_DEBUG=4` does.

## The page

`chrome/browser/resources/phone/`: plain HTML, CSS and JavaScript, no framework. Its types are checked by
the TypeScript compiler of the source tree. `phone.js` starts with a description of what the page and
`PhoneSheet` say to each other.

- **Undo:** a closed tab is only hidden for 4 seconds and then really closed. Undo therefore brings back
  everything in it, for private tabs and Close All Tabs too, and needs no code in the browser.
- **Private tabs** are in a window of their own, as on the desktop. The cards list both kinds; choosing one
  of the other kind brings its window to the front. Closing the last one ends them.
- **Share** copies the address until there is a way to the phone's share menu.
- `test/phone_page.py` runs the page in an ordinary Chrome with the browser's side stubbed and checks what
  it sends for each touch.

## Beside the notch

With `--phone-ui=full` the website covers the window from the first row.

- **The strip** (27 units, a whole number of pixels below the cutout's 66) keeps the content below the notch
  at the top of a page. Its color is that of the page's header, else `theme-color`, else the page's
  background. It leaves with the scroll.
- **A header that sticks** keeps the strip. `PhonePageObserver` in the renderer asks what is at the top
  middle of the page, and whether it or a parent is `fixed` or `sticky`. It asks when the page has loaded, after a
  touch and while scrolling: at most every 80 ms, and once 350 ms after the last of these. Each look costs a
  hit test and a few computed styles; a trace from the phone has to show that it does not cost a frame.
- **`viewport-fit=cover`:** no strip, the full height, and 27 as `env(safe-area-inset-top)`.
- **Signs of the shell** (clock, battery) could lie over the page; Sharan shows none, so nobody reads this key
  now. `/apps/helium/top-is-light` in dconf says whether
  it is light there: `true` asks for dark signs. Written only when it flips, and when the window becomes the
  active one. Over a scrolled page the page's background decides.

Known gaps: a tab that was left scrolled shows the strip again until its next scroll;
with `--phone-bar-top` the key follows the theme also in private windows.

## Full screen

Up to release 10 the screen went black. Two causes, both found with `WAYLAND_DEBUG=client`:

- **The bubble "Press Esc to exit full screen"** is a security surface, and Chromium gives such a widget a
  surface of its own, whatever the platform can do. With that subsurface over the window, Sailfish's compositor shows
  nothing and sends no touches. The bubble for a locked pointer did the same. `ChromeViewsDelegate` now keeps every
  widget with a parent inside the window; menus and tooltips are popups, which work.
- **The compositor never answers** `set_fullscreen` and `unset_fullscreen`.
  `ExclusiveAccessManager::ExitExclusiveAccess()` waits for that before it tells the page. `WebContents::ExitFullscreen()`,
  which the Esc key uses, does not.

`PhoneFullScreen` exists while a window is in full screen:

- **A swipe down** of 90 units or more ends it. A page that uses touches itself (a video player with gestures, a
  game) keeps its swipes, but for those that start in the upper 120 units, so there is always a way out.
  Sailfish numbers fingers as the kernel does (56612), not from 0.
- **The hint** "Swipe Down to Exit Full Screen" is shown for 2 seconds, once for each website in a tab. It is a layer
  of the window and takes no touches.
- **The display stays on** while a page holds a wake lock, which every playing video does: the browser asks Sailfish's MCE
  for a pause of the blanking every 50 seconds.
- **Going home ends it** as well. The shell only takes the keyboard's focus away (`wl_keyboard.leave`), it does not change the
  window's state.
- If the top of a video is above the screen when it goes to full screen, the page is scrolled up by as much afterwards. Chromium's
  scroll anchoring does that in every Chrome.
- **Held sideways,** a video turns by itself if the shell does not turn the window, see Landscape.

## Landscape

Jolla's home screen can turn a window of a desktop program (`Desktop.settings.xdg_window_rotation`), but has that
switched off. It only tells in `wl_output.transform` how the phone is held. Sharan switches it on.

- **The home screen turns the window:** it gets 875 x 413 units beside the notch, and touches in its own directions.
  The browser then has nothing above it to keep free: a window that is wider than high has no strip and a safe area
  of 0 (`phone_page.cc`), and gets both back upright. Bar, sheets, tab cards and menus lay themselves out for the width.
- **It does not:** only what is in full screen turns. `PhoneFullScreen` follows the display's rotation and gives the
  window's root a transform, so pictures, touches and the hint turn together. If the window is wide, it does nothing.
- **No size is kept** from one start to the next: the window takes what the home screen gives it, however the phone
  was held the last time.
- **A finger that lies on a link or a picture** gets its menu. Chromium would begin to drag the link and show the menu
  only after a drop on the same place, which never comes here, so `touch_drag_drop_enabled` is off on the phone.
- **Not there:** the keyboard in a turned window was only tried in the emulation.

## The theme

The browser has the theme of the home screen, which writes its colors as JSON into the dconf key
`/apps/phone-home/colors`. `phone_theme.cc` reads the key at the start with the `dconf` command and again when
dconf's `Notify` signal on the session bus names it; it never polls. Without the key: Tokyo Night. Private
windows keep their own colors, and so do the private cards when the normal window shows them, and the other way around.

It replaces Chromium's source of system settings (`ui::OsSettingsProvider`), so a change goes the way of a
system theme: bar, dialogs, `chrome://phone` and `prefers-color-scheme` of all open tabs, without loading a
page again. `light` decides between light and dark.

| Part | Field |
|---|---|
| Page behind the tab cards, start page | `page`; `shade` if that is empty (Glass) |
| Bar, sheets, suggestions, dialogs | `sheet` |
| Address, hovered rows | `chip`; `menu` in light themes, where a chip is hardly seen on a sheet |
| Text, dimmed text, accent and text on it | `on`, `sub`, `accent`, `onAccent` |

## The shield

The ad blocker (uBlock Origin) is a built-in extension. Its popup is not needed.

- **Count:** it writes the count of each tab into its button's title, "uBlock Origin (12)" or "(off)".
  `ExtensionAction::GetTitle(tab_id)` reads that in the browser. Large counts arrive shortened ("1.2k").
- **On or off per site:** there was no command for it. Patch 0017 adds one to `js/commands.js` and
  `manifest.json` (`toggle-trusted-status`); it does what the big button in uBlock's popup does and loads
  the website again.

uBlock Origin is GPL-3.0, as this repository is. The change is kept here as a patch in source form, with
uBlock's copyright notice; `LICENSE` is the same license text.

## What Sailfish's window wrapper would have to change

`/usr/share/lipstick-jolla-home-qt5/windowwrappers/XdgWindowWrapper.qml` gives every desktop window a
smaller area than the screen. In portrait on this phone, in pixels:

| Property | Now | For the browser |
|---|---|---|
| `topAvoidance` | 66: the larger of `cornerAvoidance` (20) and `Screen.topCutout.height` | 0 |
| `bottomAvoidance` | 20 (`cornerAvoidance`), or the keyboard's height | 0, or the keyboard's height |
| `maxSize` | from these two; sent with `window.surface.requestSize()` on every change | stays |
| `window.y` | `topAvoidance` | 0, follows by itself |

- **Done in the home screen Sharan:** a program whose `.desktop` file has the line `X-Sharan-Full-Screen=true`
  gets `topAvoidance` 0 and only the keyboard at the bottom. The wrapper finds the program with
  `JollaSystemInfo.isWindowForLauncherItem(window, item)`, which compares the arguments of the window's process
  with `Exec`; our window belongs to the relay, so the relay runs under the name `/usr/bin/helium`.
- **`package/helium.sh` looks for that name in the wrapper** at each start. Found: `--phone-ui=full`, and the
  browser keeps the notch free itself. Otherwise plain `--phone-ui` in the smaller area, with black above and
  below.
- **Keyboard:** keep it. The window ends above the keyboard, so the bar and the suggestions land there with
  no code of ours. Open question: whether `keyboardHeight` changes in one step or in many while the
  keyboard slides in. Each change is a resize of the website; if there are many, the wrapper should send
  only the last one.
- **Full screen:** the wrapper ignores the request, but a window that covers the screen needs nothing more,
  see below.
- **Landscape:** the cutout is always taken from the top of the *panel*, so turned by 90 degrees it is at
  the side, and the wrapper keeps it out of the window, see Landscape.

## Risks

1. The moving bar lags. Measured, see above.
2. Keyboard and window height arrive late or in many steps, so the bar jumps.
3. Compositor: popups, focus and input methods go through a relay today (see `package/helium.sh`).
4. Dialogs made for wide windows. Most are limited by `GetDialogTop/Bottom`, some will need a size.

## Keeping it alive

- Our files are our own (`chrome/browser/ui/phone`, `chrome/browser/ui/views/phone`,
  `browser_view_phone_layout_impl`). Chromium's, Helium's and uBlock's files get hooks, build files included. How much:
  `git --git-dir=tree.git diff --shortstat --diff-filter=M helium-0.23.1.1 jolla`.
- One patch per subject, in the order of use, exported with `build.py export`.
- `check.py` runs Chromium's clang-format on our files and a full syntax check with the compile flags of the
  build, including Chromium's own clang plugins. `check.py gn` finds missing dependencies and cycles in
  the build files. Neither writes to the tree.
- At an update: apply the patches, `check.py`, compile, the scroll test above. Expected 0.5 to 1 day each
  *(guess)*. Most likely to move: `toolbar_view.cc` and `browser_view_layout*`.
