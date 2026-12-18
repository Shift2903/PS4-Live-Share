PS4 Live Share for Windows (beta)
=================================

1. Extract the whole folder wherever you want (for example in Documents).
2. Double-click PS4LiveShare.exe. Language: menu at the top right (Français, English, Español).
3. In the app: "Install / Prepare", then "Check requirements".
4. "Start the stream", then open Live Share Libre on the PS4 (jailbreak active).

The first time, Windows may ask for firewall permission for "mediamtx":
tick "Private networks" and accept. Without it, the console can't send the picture.

Windows SmartScreen may show "Windows protected your PC" or "Unknown publisher": the app
is not signed (signing costs money). Check the ZIP's SHA-256 against the releases page,
then "More info" > "Run anyway".

No sound in this version. This program can't guarantee that a PS4 will never shut down:
read docs/RISQUES-CONSOLE.md on the project page before trying.

Your settings and logs are in %LOCALAPPDATA%\PS4LiveShare.
To remove everything: close the app, delete this folder and that one.

Full guide: https://github.com/Shift2903/PS4-Live-Share/blob/main/docs/en/USER-GUIDE.md
License: GPL-3.0 (see LICENCE-GPL-3.0.txt). Included components: LICENCES-TIERS.txt.
