# User guide: PS4 Live Share for Windows

[Français](../GUIDE-UTILISATEUR.md) · **English** · [Español](../es/GUIA-USUARIO.md)

This guide is for someone who has never done this before. Allow 20 minutes the first time.

## 1. What is it?
PS4 Live Share shows **a PS4's screen on your PC**, live: 720p, 60 frames per second, with a 1 to 3 second delay. The PS4 can be at your place or at someone else's. A friend can also watch from home.

**What it doesn't do**
- **No sound** in this version.
- No remote control of the console (this is not Remote Play).
- No streaming to Twitch or YouTube.
- It **only works with a jailbroken PS4** (GoldHEN). Without a jailbreak, it's impossible.

> **Warning.** A jailbreak can crash a console and make it lose data. Read [RISQUES-CONSOLE.md](../RISQUES-CONSOLE.md) (in French). Never try it on a console that isn't yours without its owner's permission.

## 2. What you need
| | Minimum | Tested |
|---|---|---|
| PC | Windows 10 or 11, 64-bit | Windows 10 (21H2) |
| PS4 | jailbroken, GoldHEN with BinLoader and FTP | **only one**: PS4 Fat, firmware 14.00, GoldHEN 2.4b18.14 |
| Network | PS4 and PC on a router (Wi-Fi or cable) | 2.4 GHz Wi-Fi for the PS4 |
| Upload speed (if the console is elsewhere) | 6 Mb/s where the console is | – |

Other firmwares and models (Slim, Pro) are **not checked**.

## 3. Install the app on the PC
1. Download `PS4LiveShare-<version>-windows.zip` from the [releases page](https://github.com/Shift2903/PS4-Live-Share/releases).
2. Recommended: right-click the ZIP > **Properties** > tick **Unblock** > OK. Windows will ask fewer questions afterwards.
3. Right-click the ZIP > **Extract All**. Choose a folder, for example `Documents`.
4. Open the folder and double-click **PS4LiveShare.exe**.
5. If Windows shows **"Windows protected your PC"** or **"Unknown publisher"**: click *More info*, then *Run anyway* (or *Run*). This is normal: the app is not signed with a paid certificate. To be sure you have the right file, compare its fingerprint: `Get-FileHash PS4LiveShare-<version>-windows.zip` in PowerShell must give the same value as the one on the releases page.
6. The app follows your Windows language. To change it, use the menu at the top right (Français, English, Español).

Nothing is installed in Windows: the app stays in its folder. Your settings go in `%LOCALAPPDATA%\PS4LiveShare`.

## 4. Prepare (once only)
1. **Live** tab > **Install / Prepare**. The app creates random passwords and the console settings.
2. **Check requirements.** Each line is green, orange or red. For each line that isn't green, the fix is written below it.

## 5. Install Live Share Libre on the PS4 (once only)
1. On the PS4: jailbreak, then GoldHEN. Wait **2 minutes**.
2. Install the `LiveShareLibre-01.01.pkg` package with GoldHEN's *Package Installer* (see [libre/README.md](../../libre/README.md), in French).

## 6. Find the PS4
**Console** tab:
1. **Detect the PS4.** The console must be on and on the same router as the PC.
2. If nothing is found, type its address by hand. On the PS4: *Settings > Network > View Connection Status > IP Address* (for example `192.168.1.20`).
3. **Test the connection.** You'll see whether GoldHEN's FTP and the capture answer.

The search only finds consoles **in your home**. A console at someone else's place can't be found from your PC: that's normal.

## 7. Send the settings to the console
1. In GoldHEN, turn on the **FTP server**.
2. **Console** tab > **Send settings to the console**.

You only need to do it again if you change the delay or the ports, or if the PC's address changes.

## 8. Watch the stream
1. PC: **Live** tab > **Start the stream**. The status changes to "Waiting for the console".
2. PS4: open **Live Share Libre**, wait for "Live Share est lancé", press PS and start your game.
3. The picture shows up in the app within a few seconds. Bitrate, losses and viewers are shown on the right.

**The first time**, Windows may ask for firewall permission for *mediamtx*: tick **Private networks** and accept. Without it, the picture can't arrive.

## 9. If the console is at someone else's place
> ⚠️ **Not yet tried for real**: this mode has only been simulated on a PC. The first test between two homes is still to be done.

This is the default since 1.0.0-beta.3: the app assumes the console is somewhere else.

1. In **your** router, forward port **UDP 8890** to your PC. Every router is different: look for "port forwarding" in its settings page.
2. **Console** tab: **Create the folder for the console**. The app finds your router's Internet address by itself (you can change it, or use a DNS name, in the **Settings** tab).
3. Send this folder **privately** to the person who has the PS4: it contains the stream passwords.
4. They follow `READ-ME.txt` (or `A-LIRE.txt`, `LEEME.txt`): with an FTP app on their phone, they put `config.ini` in `/data/ps4-live-share` on the console. Once only.
5. Run **Check requirements**: it tells you whether the address the console targets is really yours.
6. With Live Share Libre 01.02, they press **Triangle**: the console shows its IP address and tests whether your PC answers (stream started, port forwarded). *01.02 has not been tried on a real console yet.*

Nothing needs to be set up in the other home's router.

## 10. Let a friend watch
> ⚠️ **Not yet tried for real**: this mode has only been simulated on a PC. The first test between two homes is still to be done.

1. **Settings** tab: tick *Some viewers watch from another router or over 4G/5G*.
2. In your router, forward **TCP 8088** and **UDP + TCP 8189** to your PC.
3. **Live** tab > **Link for a viewer**. Only send this link to your friend: it contains the access code.
4. They open it in Chrome, Edge, Firefox or Safari.

Each remote viewer uses about **5 Mb/s of your upload speed**. The network diagnosis tells you how many you can host. Default maximum: 4.

## 11. Stop cleanly
| What you want | How |
|---|---|
| Stop watching | **Stop the stream**, or close the window |
| Stop sending from the console | PS4: reopen Live Share Libre, press **Circle** |
| Stop everything on the console | PS4: **rest mode** (the jailbreak stays active) |

Closing the window also stops the video server: nothing stays open on the PC.

## 12. Common problems
| Problem | Fix |
|---|---|
| Stuck on "Waiting for the console" | Jailbreak active? Live Share Libre open on the PS4? Run "Check requirements", then Console tab > Test |
| "PC address changed" | **Prepare**, then **Send settings**. To avoid it: static DHCP lease in the router |
| "Port already in use" | Another copy of the app (or the old `Regarder-le-direct.cmd`) is open. Close it |
| The picture often freezes | Network diagnosis; 3 s delay; move the PS4 closer to the router (the PS4 Fat only has 2.4 GHz) |
| Picture frozen for more than 10 s, then nothing | On the PS4: rest mode, then reopen Live Share Libre |
| A friend sees nothing | Missing port forwarding, or their network blocks the video: they can try over 4G/5G |
| Nothing shows in the window | Run `PS4LiveShare.exe --navigateur`: the interface opens in your browser |
| The console shuts down | **Stop.** Read [RISQUES-CONSOLE.md](../RISQUES-CONSOLE.md) |

## 13. After an error
1. Click **Stop the stream**, then **Start the stream**.
2. Still nothing: close the app and open it again.
3. On the PS4: rest mode, wake up, reopen Live Share Libre. **Don't restart the capture several times in a row.**
4. To ask for help: **Logs** button, and attach `application-<date>.log` to your message. Passwords are never written in it; still check there's nothing personal in it.

## 14. Uninstall
1. Close the app.
2. Delete its folder (the one with `PS4LiveShare.exe`).
3. Delete `%LOCALAPPDATA%\PS4LiveShare` (type it in File Explorer's address bar).
4. If you set up port forwarding in your router, remove it.
5. On the PS4: delete the Live Share Libre app, and the `/data/ps4-live-share` folder over FTP if you want.
