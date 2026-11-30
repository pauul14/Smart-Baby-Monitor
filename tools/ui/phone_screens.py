"""Screenshot / tap helper for OUR app only (edu.bca182.babymonitor). Usage:
  phone_screens.py shot <outdir> <name>      screenshot, status bar cropped off
  phone_screens.py tap <text-or-id>          tap our app's node whose text/content-desc/resource-id matches
  phone_screens.py scroll down|up            swipe in the middle of the screen
  phone_screens.py texts                     list our app's visible texts (for checking)
  phone_screens.py key <KEYCODE_...>          send one key event (only while our app is in front)
  phone_screens.py text <ascii>               type text into the focused field of our app (only while our app is in front)"""
import io, re, subprocess, sys, pathlib, xml.etree.ElementTree as ET
from PIL import Image
ADB = r".\.tools\sdk\platform-tools\adb.exe"
PKG = "edu.bca182.babymonitor"
STATUS_BAR_PX = 72

def adb(*a, binary=False):
    r = subprocess.run([ADB, *a], capture_output=True, timeout=60)
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")

def nodes():
    adb("shell", "uiautomator", "dump", "/data/local/tmp/bm_ui.xml")
    x = adb("shell", "cat", "/data/local/tmp/bm_ui.xml"); adb("shell", "rm", "/data/local/tmp/bm_ui.xml")
    root = ET.fromstring(x[x.index("<?xml"):] if "<?xml" in x else x)
    return [n for n in root.iter("node") if n.get("package") in (PKG, "android")]

def center(n):
    a = list(map(int, re.findall(r"\d+", n.get("bounds"))))
    return (a[0] + a[2]) // 2, (a[1] + a[3]) // 2

def ours():
    m = re.search(r"mCurrentFocus=Window\{\S+ \S+ (\S+)\}", adb("shell", "dumpsys", "window"))
    return bool(m and m.group(1).startswith(PKG))

cmd = sys.argv[1]
adb("shell", "input", "keyevent", "KEYCODE_WAKEUP")
if cmd in ("key", "text", "scroll") and not ours():
    sys.exit("STOP: our app is not in front - no input sent")
if cmd == "key":
    adb("shell", "input", "keyevent", sys.argv[2]); print("key", sys.argv[2]); sys.exit(0)
if cmd == "text":
    adb("shell", "input", "text", sys.argv[2]); print("typed", sys.argv[2]); sys.exit(0)
if cmd == "shot":
    out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    focus = adb("shell", "dumpsys", "window")
    m = re.search(r"mCurrentFocus=Window\{\S+ \S+ (\S+)\}", focus)
    if not m or not m.group(1).startswith(PKG):
        sys.exit(f"STOP: foreground window is not our app ({m.group(1) if m else '?'}) - no screenshot taken")
    img = Image.open(io.BytesIO(adb("exec-out", "screencap", "-p", binary=True)))
    img = img.crop((0, STATUS_BAR_PX, img.width, img.height))
    p = out / f"{sys.argv[3]}.png"; img.save(p); print(p, img.size)
elif cmd == "tap":
    want = sys.argv[1 + 1]
    for n in nodes():
        if want in (n.get("text"), n.get("content-desc")) or n.get("resource-id", "").endswith("/" + want):
            x, y = center(n); adb("shell", "input", "tap", str(x), str(y)); print("tapped", want, x, y); break
    else:
        sys.exit(f"not found: {want}")
elif cmd == "scroll":
    y1, y2 = (1250, 450) if sys.argv[2] == "down" else (450, 1250)
    adb("shell", "input", "swipe", "360", str(y1), "360", str(y2), "400"); print("scrolled", sys.argv[2])
elif cmd == "texts":
    for n in nodes():
        t = n.get("text") or n.get("content-desc")
        if t: print(n.get("bounds"), t)
