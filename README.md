# TS3 Blacklist Bypass (Linux GUI)

برنامه گرافیکی تک‌دکمه‌ای برای لینوکس که کار [پروژه اصلی](https://github.com/AsmrCodeZ-YT/Teamspeak-Client-Blacklist-Bypass-Python) را انجام می‌دهد:

- دامنه‌های بلاک‌لیست TeamSpeak 3 را به فایل `/etc/hosts` اضافه می‌کند و قبل از آن پشتیبان می‌گیرد.
- پوشه کش کلاینت TeamSpeak 3 (`~/.ts3client/cache`) را پاک می‌کند.
- با یک دکمه هر دو کار را انجام می‌دهد.
- دکمه دوم (`Remove Bypass Entries`) خط‌های اضافه‌شده را از `/etc/hosts` حذف می‌کند.

## نمونه رابط کاربری

![نمونه طراحی رابط کاربری](design/ui-mockup.svg)

## نصب

نیازها: `python3` (نسخه 3.8 یا بالاتر)، `Tkinter` (بسته `python3-tk`)، و `pkexec` (polkit) برای پنجره رمز مدیر.

### روش ۱: بسته Deb (Debian / Ubuntu و مشتق‌ها)

```bash
./build-deb.sh
sudo apt install ./dist/ts3-bypass-gui_1.0.0_all.deb
```

### روش ۲: اسکریپت نصب (سایر توزیع‌ها)

```bash
sudo ./install.sh
```

اسکریپت نصب روی Debian/Ubuntu در صورت نبود Tkinter آن را با `python3-tk` نصب می‌کند. روی توزیع‌های دیگر، بسته Tkinter را خودتان نصب کنید (مثلاً `python3-tkinter` در Fedora).

### Arch Linux / Omarchy

```bash
sudo pacman -S --needed tk
sudo ./install.sh
```

اگر پنجره رمز مدیر (`pkexec`) کار نکرد، این دستور را در ترمینال اجرا کنید:

```bash
sudo ts3-bypass-gui --apply --user "$USER"
```

## اجرا

- از منوی برنامه‌ها: **TS3 Blacklist Bypass**
- یا در ترمینال: `ts3-bypass-gui`

روی دکمه **Enable Bypass** بزنید. سیستم رمز مدیر را می‌پرسد. بعد از پیام `Done`، کلاینت TeamSpeak 3 را ببندید و دوباره باز کنید.

## خط فرمان

```bash
ts3-bypass-gui --status                              # نمایش وضعیت فعلی (JSON)
sudo ts3-bypass-gui --apply --user "$USER"           # افزودن خط‌ها + پاک کردن کش
sudo ts3-bypass-gui --restore --user "$USER"         # حذف خط‌های اضافه‌شده
```

اگر پنجره رمز مدیر (`pkexec`) در سیستم شما کار نکرد، دستور `--apply` بالا را در ترمینال اجرا کنید.

## مسیرها و فایل‌ها

| مورد | مسیر |
| --- | --- |
| فایل hosts | `/etc/hosts` |
| پشتیبان hosts | `/etc/hosts.bak` (فقط وقتی تغییری لازم باشد ساخته می‌شود) |
| کش TeamSpeak 3 | `~/.ts3client/cache` |
| فایل‌های برنامه | `/opt/ts3-bypass-gui/` |
| لانچر | `/usr/local/bin/ts3-bypass-gui` (در بسته Deb: `/usr/bin/ts3-bypass-gui`) |
| منوی برنامه | `/usr/share/applications/ts3-bypass-gui.desktop` |

## حذف برنامه

```bash
sudo /opt/ts3-bypass-gui/uninstall.sh
```

اگر با بسته Deb نصب شده است:

```bash
sudo apt remove ts3-bypass-gui
```

حذف برنامه، فایل `/etc/hosts.bak` را پاک نمی‌کند. برای برگرداندن `/etc/hosts` به حالت اول، اول دکمه **Remove Bypass Entries** را بزنید.

## نکات

- برای نتیجه بهتر، اول TeamSpeak 3 را ببندید و بعد کش را پاک کنید.
- این برنامه فقط خط‌های زیر را به `/etc/hosts` اضافه می‌کند:
  ```text
  0.0.0.0 blacklist2.teamspeak.com
  0.0.0.0 blacklist.teamspeak.com
  ```
- این ابزار بر پایه پروژه [Teamspeak-Client-Blacklist-Bypass-Python](https://github.com/AsmrCodeZ-YT/Teamspeak-Client-Blacklist-Bypass-Python) ساخته شده است. مسئولیت استفاده بر عهده کاربر است.
