import socket, struct, time, threading, statistics, http.client
from datetime import datetime, timedelta, timezone
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput

HOST = "sgp-api.buy.mi.com"
PATH = "/bbs/api/v1/unlock/apply"
BODY = '{"device":"duchamp","region":"global"}'
BJ = timezone(timedelta(hours=8))

def ntp_offset(server):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(3)
            t0 = time.monotonic()
            s.sendto(b"\x1b" + 47 * b"\0", (server, 123))
            data = s.recv(48)
            t1 = time.monotonic()
        sec, frac = struct.unpack("!II", data[40:48])
        return sec - 2208988800 + frac / 2**32 - (t0 + t1) / 2
    except OSError:
        return None

def rtt():
    res = []
    for _ in range(5):
        try:
            t = time.monotonic()
            socket.create_connection((HOST, 443), 3).close()
            res.append(time.monotonic() - t)
        except OSError:
            pass
        time.sleep(0.1)
    return statistics.median(res) if res else 0.15

def send(token, at, off):
    time.sleep(max(0, at - time.monotonic()))
    try:
        c = http.client.HTTPSConnection(HOST, timeout=5)
        c.request("POST", PATH, BODY, {
            "Cookie": "new_bbs_serviceToken=" + token,
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Linux; Android 15; POCO X6 Pro)"})
        r = c.getresponse()
        log(f"{off*1000:+.0f} ms -> {r.status} {r.read(160).decode(errors='replace')}")
        c.close()
    except Exception as e:
        log(f"{off*1000:+.0f} ms -> ERR {e}")

def run(token, burst, spread):
    delay = rtt()
    offs = [o for o in map(ntp_offset, ["pool.ntp.org", "time.google.com",
            "time.cloudflare.com", "ntp.aliyun.com"]) if o is not None]
    clock = statistics.median(offs) if offs else time.time() - time.monotonic()
    if not offs:
        log("NTP недоступен, беру часы телефона")
    now = datetime.fromtimestamp(clock + time.monotonic(), BJ)
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    target = midnight.timestamp() - clock - delay / 2
    log(f"RTT {delay*1000:.0f} мс, ждать {target - time.monotonic():.0f} сек")
    threads = []
    for i in range(burst):
        off = -spread / 2 + spread * i / (burst - 1) if burst > 1 else 0
        t = threading.Thread(target=send, args=(token, target + off, off), daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join()
    log("Готово")


def log(text):
    Clock.schedule_once(lambda dt: App.get_running_app().add(text))


class SniperApp(App):
    title = "MI Sniper"

    def build(self):
        Window.allow_screensaver = False
        root = BoxLayout(orientation="vertical", padding=20, spacing=10)

        def field(hint, text=""):
            w = TextInput(hint_text=hint, text=text, multiline=False, size_hint_y=None, height="48dp")
            root.add_widget(w)
            return w

        self.token = field("new_bbs_serviceToken")
        self.burst = field("Запросов", "8")
        self.spread = field("Разброс, мс", "800")
        self.button = Button(text="START", size_hint_y=None, height="52dp")
        self.button.bind(on_release=self.start)
        root.add_widget(self.button)
        self.out = TextInput(readonly=True)
        root.add_widget(self.out)
        return root

    def add(self, text):
        self.out.text += text + "\n"

    def on_pause(self):
        return True

    def start(self, *_):
        token = self.token.text.strip()
        try:
            burst = min(10, max(1, int(self.burst.text)))
            spread = min(5000, max(0, int(self.spread.text))) / 1000
        except ValueError:
            return self.add("Введи числа")
        if not token:
            return self.add("Вставь токен")
        self.button.disabled = True

        def work():
            try:
                run(token, burst, spread)
            except Exception as e:
                log(f"Ошибка: {e}")
            Clock.schedule_once(lambda dt: setattr(self.button, "disabled", False))

        threading.Thread(target=work, daemon=True).start()


SniperApp().run()
