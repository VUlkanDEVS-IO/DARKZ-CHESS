from __future__ import annotations

from darkz_device_auth import DeviceLoginFlow, build_qr_matrix


class LoginController:
    """Controller-first device login. No text input or virtual keyboard exists."""

    def __init__(self, flow=None):
        self.flow = flow or DeviceLoginFlow()
        self.challenge = None
        self.qr_matrix = ()
        self.status = "Preparando DARK LOGIN..."
        self.error = ""
        self._started = False
        self.start()

    def start(self):
        self.challenge = None
        self.qr_matrix = ()
        self.status = "GERANDO QR CODE..."
        self.error = ""
        self._started = True
        self.flow.start()

    def poll(self):
        authorized = None
        while True:
            event = self.flow.poll_event()
            if event is None:
                break
            kind = event.get("type")
            if kind == "challenge":
                self.challenge = event.get("challenge") or {}
                try:
                    self.qr_matrix = build_qr_matrix(
                        str(self.challenge.get("verification_uri_complete") or "")
                    )
                    self.status = "AGUARDANDO VOCÊ AUTORIZAR NO CELULAR..."
                except Exception as exc:
                    self.error = str(exc)
                    self.status = "NÃO FOI POSSÍVEL GERAR O QR"
            elif kind == "authorized":
                self.status = "CONTA AUTORIZADA"
                authorized = event
            elif kind == "status":
                self.status = str(event.get("message") or "AGUARDANDO AUTORIZAÇÃO...")
            elif kind in ("expired", "denied", "consumed", "error"):
                self.status = str(event.get("message") or "SOLICITAÇÃO ENCERRADA")
                if kind == "error":
                    self.error = self.status
        return authorized

    def activate(self):
        self.start()
        return "device_restart"

    def handle_event(self, event):
        event_type = int(event.type)
        if event_type in (0x651, 0x603):
            button = int(event.button.button)
            if button == 1:  # physical B = confirm / generate a fresh QR
                return self.activate()
        elif event_type == 0x300:
            key = int(event.key.keysym.sym)
            if key in (13, 10, 32):
                return self.activate()
        return None

    def draw(self, g, Rect, logo, busy=False, error=""):
        bg = (9, 14, 13, 255)
        panel = (20, 29, 25, 255)
        panel2 = (28, 40, 33, 255)
        edge = (65, 87, 71, 255)
        cream = (244, 242, 231, 255)
        muted = (157, 176, 162, 255)
        green = (142, 205, 157, 255)
        accent = (229, 109, 80, 255)

        g.fill(0, 0, 640, 480, bg)
        g.fill(0, 0, 640, 5, accent)
        g.fill(18, 16, 604, 448, panel)
        g.border(18, 16, 604, 448, edge, 1)
        g.fill(18, 16, 604, 3, accent)

        if logo:
            g.copy(logo, None, Rect(38, 30, 60, 60))
        g.text("DARK LOGIN", 112, 30, 29, cream, "barlow")
        g.text("ENTRADA SEGURA POR CELULAR OU PC", 114, 62, 9, muted, "bold")
        g.fill(482, 31, 116, 28, panel2)
        g.border(482, 31, 116, 28, edge, 1)
        g.text("R36S / ARKOS", 540, 40, 8, green, "bold", True)

        # High contrast QR including the mandatory four-module quiet zone.
        g.fill(48, 112, 222, 222, (255, 255, 255, 255))
        if self.qr_matrix:
            count = len(self.qr_matrix)
            cell = max(1, min(4, 206 // count))
            total = count * cell
            start_x = 48 + (222 - total) // 2
            start_y = 112 + (222 - total) // 2
            for row_index, row in enumerate(self.qr_matrix):
                for col_index, dark in enumerate(row):
                    if dark:
                        g.fill(start_x + col_index * cell, start_y + row_index * cell,
                               cell, cell, (7, 13, 10, 255))
        else:
            g.border(48, 112, 222, 222, edge, 2)
            g.text("QR", 159, 206, 26, muted, "barlow", True)
            g.text("GERANDO...", 159, 244, 9, muted, "bold", True)

        g.text("ESCANEIE COM A CÂMERA", 298, 121, 16, cream, "barlow")
        g.text("OU ABRA O LINK NO COMPUTADOR", 298, 144, 8, muted, "bold")
        g.text("CÓDIGO DO DISPOSITIVO", 298, 183, 9, green, "bold")
        user_code = str((self.challenge or {}).get("user_code") or "--------")
        g.text(user_code, 298, 203, 24, cream, "barlow")
        g.text("ENDEREÇO DE VINCULAÇÃO", 298, 252, 8, muted, "bold")
        g.wrap("darkz-chess-api.enzolas140.workers.dev/device", 298, 269,
               285, 9, cream, "manrope", 3, 3)
        g.text("1. Entre ou crie sua conta no celular.", 298, 323, 8, muted, "manrope")
        g.text("2. Confira o código e autorize o R36S.", 298, 340, 8, muted, "manrope")
        g.text("3. O login acontece automaticamente.", 298, 357, 8, muted, "manrope")

        g.fill(42, 376, 556, 50, panel2)
        g.border(42, 376, 556, 50, edge, 1)
        status_color = green if "AUTORIZADA" in self.status else (
            accent if self.error or "EXPIR" in self.status or "NÃO FOI" in self.status else muted
        )
        g.wrap(self.error or self.status, 56, 390, 525, 9, status_color, "bold", 2, 2)
        g.text("B: GERAR NOVO QR", 58, 439, 8, cream, "bold")
        g.text("START + SELECT: SAIR", 580, 439, 8, muted, "bold", True)
