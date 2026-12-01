"""
Canteen Ordering System - Stall Staff Dashboard (Tkinter)

Tkinter never touches the database. It only talks to the Django JSON API.

HOW TO RUN
    pip install requests
    python stall_dashboard.py

MOCK MODE (no Django needed): keep USE_MOCK = True
    Login with any username and any password.
REAL MODE: set USE_MOCK = False and make sure SERVER_URL points to Django.

PAYMENT RULE
    Card and GCash orders are created already CONFIRMED (the Django checkout
    must set that). Only CASH orders start as PENDING and need the stall to
    click Confirm after the customer pays at the counter.

API CONTRACT THIS FILE EXPECTS (agree on this with the API member)
    POST /api/login/                    body: {"username","password"}
                                        -> {"ok": true, "stall": "Stall name"}
    GET  /api/orders/                   -> {"completed_today": 5,
                                            "orders": [
                                              {"id", "ticket_number", "customer_name",
                                               "payment_method", "status", "total",
                                               "created_at", "items": [{"name","quantity"}]}]}
                                        (ACTIVE orders of the staff's stall only,
                                         oldest first)
    POST /api/orders/<id>/status/       body: {"status": "confirmed"}  -> {"ok": true}
    GET  /api/menu/                     -> {"items": [{"id","name","price","is_available"}]}
    POST /api/menu/<id>/availability/   body: {"is_available": false}  -> {"ok": true}

    Status values are lowercase: pending, confirmed, preparing, ready,
    completed, cancelled. payment_method values: cash, card, gcash.
    The login must set a session cookie (requests.Session keeps it).
    For the quick version, the API views should be @csrf_exempt.
"""

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

import requests

# ----------------------------------------------------------------------------
# SETTINGS (change these in one place)
# ----------------------------------------------------------------------------
SERVER_URL = "http://10.38.138.79:8000"   # the only place the server URL lives
USE_MOCK = False                        # True = fake data, False = real Django API
REFRESH_MS = 5000                      # auto-refresh every 5 seconds
TIMEOUT = 5                            # seconds before a request gives up

# Which status buttons are allowed for each current status
NEXT_ACTIONS = {
    "pending":   ["confirmed", "cancelled"],   # cash orders only
    "confirmed": ["preparing", "cancelled"],
    "preparing": ["ready", "cancelled"],
    "ready":     ["completed", "cancelled"],
}

PAYMENT_LABELS = {"cash": "Cash", "card": "Card", "gcash": "GCash"}

# ----------------------------------------------------------------------------
# DESIGN (from the design sheet)
# ----------------------------------------------------------------------------
PRIMARY = "#d9480f"
PRIMARY_DARK = "#b53c0b"
SECONDARY = "#f08c00"
BG = "#fff8f2"
TEXT = "#2b2b2b"
MUTED = "#6b6b6b"
BORDER = "#e6ddd5"
SUCCESS = "#2f9e44"
INFO = "#1c7ed6"
DANGER = "#e03131"
DARK = "#495057"
DISABLED_BG = "#d0d0d0"
DISABLED_FG = "#8a8a8a"
SIDEBAR = "#bf3f0a"
SIDEBAR_ACTIVE = "#e8590c"
TOGGLE_OFF = "#adb5bd"
ACTIVE_TINT = "#ffe8d9"
COMPLETED_TINT = "#d3f9d8"
PREPARING_TINT = "#fff0d6"
PENDING_TINT = "#e9ecef"
TABLE_HEADER_BG = "#f4ece6"
TABLE_SELECTED_BG = "#ffd8a8"
HOVER_SUCCESS = "#237a35"
HOVER_SECONDARY = "#c97300"
HOVER_INFO = "#1864ab"
HOVER_DARK = "#343a40"
HOVER_DANGER = "#b52626"

STATUS_COLORS = {
    "pending": "#868e96",
    "confirmed": INFO,
    "preparing": SECONDARY,
    "ready": SUCCESS,
    "completed": DARK,
    "cancelled": DANGER,
}
ROW_TINTS = {
    "pending": "#f1f3f5",
    "confirmed": "#e7f5ff",
    "preparing": "#fff4e6",
    "ready": "#ebfbee",
}

F_H1 = ("Segoe UI", 20, "bold")
F_H2 = ("Segoe UI", 13, "bold")
F_TEXT = ("Segoe UI", 10)
F_BOLD = ("Segoe UI", 10, "bold")
F_SMALL = ("Segoe UI", 9)


# ----------------------------------------------------------------------------
# API CLIENTS
# ----------------------------------------------------------------------------
class ApiError(Exception):
    """Raised for any problem talking to the server (shown to the user)."""


class RealApi:
    """Talks to the Django JSON API using requests."""

    def __init__(self, base_url):
        self.base = base_url.rstrip("/")
        self.session = requests.Session()   # keeps the login cookie

    def _call(self, method, path, **kwargs):
        try:
            resp = self.session.request(
                method, self.base + path, timeout=TIMEOUT, **kwargs
            )
        except requests.exceptions.RequestException:
            raise ApiError("Cannot reach the server. Is Django running?")
        if resp.status_code in (401, 403):
            raise ApiError("Not logged in or not allowed.")
        if not resp.ok:
            raise ApiError(f"Server error ({resp.status_code}).")
        try:
            return resp.json()
        except ValueError:
            raise ApiError("Server sent an unexpected reply.")

    def login(self, username, password):
        data = self._call(
            "POST", "/api/login/",
            json={"username": username, "password": password},
        )
        if not data.get("ok"):
            raise ApiError("Wrong username or password.")
        return data.get("stall", "My Stall")

    def get_orders(self):
        """Returns (active_orders, completed_today)."""
        data = self._call("GET", "/api/orders/")
        return data.get("orders", []), data.get("completed_today", 0)

    def set_status(self, order_id, status):
        self._call("POST", f"/api/orders/{order_id}/status/",
                   json={"status": status})

    def get_menu(self):
        return self._call("GET", "/api/menu/")["items"]

    def set_availability(self, item_id, is_available):
        self._call("POST", f"/api/menu/{item_id}/availability/",
                   json={"is_available": is_available})


class MockApi:
    """Fake in-memory data so the UI can be built and tested without Django."""

    def __init__(self):
        # Cash orders start "pending". Card / GCash start "confirmed".
        self.orders = [
            {"id": 1, "ticket_number": "A-010", "customer_name": "Maria Santos",
             "payment_method": "cash", "status": "pending", "total": 85.00,
             "created_at": "12:05 PM",
             "items": [{"name": "Beef Tapa with Garlic Rice and Fried Egg Special",
                        "quantity": 1}]},
            {"id": 2, "ticket_number": "A-011", "customer_name": "",
             "payment_method": "card", "status": "confirmed", "total": 65.00,
             "created_at": "12:10 PM",
             "items": [{"name": "Chicken Adobo", "quantity": 1}]},
            {"id": 3, "ticket_number": "A-012", "customer_name": "Juan Dela Cruz",
             "payment_method": "gcash", "status": "preparing", "total": 230.00,
             "created_at": "12:15 PM",
             "items": [{"name": "Chicken Adobo", "quantity": 2},
                       {"name": "Plain Rice", "quantity": 2},
                       {"name": "Pork Sinigang", "quantity": 1}]},
            {"id": 4, "ticket_number": "A-013", "customer_name": "Carlo Reyes",
             "payment_method": "cash", "status": "pending", "total": 70.00,
             "created_at": "12:18 PM",
             "items": [{"name": "Pork Sinigang", "quantity": 1}]},
            {"id": 5, "ticket_number": "A-014", "customer_name": "Anna Lim",
             "payment_method": "gcash", "status": "ready", "total": 30.00,
             "created_at": "12:20 PM",
             "items": [{"name": "Plain Rice", "quantity": 2}]},
        ]
        self.completed_base = 5
        self.menu = [
            {"id": 1, "name": "Chicken Adobo", "price": 65.00, "is_available": True},
            {"id": 2, "name": "Pork Sinigang", "price": 70.00, "is_available": True},
            {"id": 3, "name": "Beef Tapa with Garlic Rice and Fried Egg Special",
             "price": 85.00, "is_available": True},
            {"id": 4, "name": "Plain Rice", "price": 15.00, "is_available": True},
            {"id": 5, "name": "Pancit Canton", "price": 50.00, "is_available": False},
        ]

    def login(self, username, password):
        if not username:
            raise ApiError("Enter a username.")
        return "Aling Nena's Kitchen"

    def get_orders(self):
        active = [o for o in self.orders
                  if o["status"] not in ("completed", "cancelled")]
        done = self.completed_base + sum(
            1 for o in self.orders if o["status"] == "completed")
        return active, done

    def set_status(self, order_id, status):
        for o in self.orders:
            if o["id"] == order_id:
                o["status"] = status

    def get_menu(self):
        return self.menu

    def set_availability(self, item_id, is_available):
        for m in self.menu:
            if m["id"] == item_id:
                m["is_available"] = is_available


def make_api():
    return MockApi() if USE_MOCK else RealApi(SERVER_URL)


# ----------------------------------------------------------------------------
# SMALL REUSABLE WIDGETS
# ----------------------------------------------------------------------------
def make_card(parent):
    """White box with a thin border (stands in for the rounded cards)."""
    return tk.Frame(parent, bg="white", highlightthickness=1,
                    highlightbackground=BORDER)


class FlatButton(tk.Label):
    """A colored button that looks the same on every OS and can be disabled."""

    def __init__(self, master, text, command, bg=PRIMARY, fg="white",
                 hover=PRIMARY_DARK, outline=False, **kw):
        extra = {"highlightthickness": 2, "highlightbackground": PRIMARY} if outline else {}
        super().__init__(master, text=text, bg=bg, fg=fg, font=F_BOLD,
                         padx=14, pady=9, cursor="hand2", **extra, **kw)
        self.command = command
        self.base_bg, self.base_fg, self.hover_bg = bg, fg, hover
        self.enabled = True
        self.bind("<Enter>", lambda e: self.enabled and self.config(bg=self.hover_bg))
        self.bind("<Leave>", lambda e: self.enabled and self.config(bg=self.base_bg))
        self.bind("<ButtonRelease-1>", self._click)

    def _click(self, event):
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        if self.enabled and inside:
            self.command()

    def set_enabled(self, enabled):
        self.enabled = enabled
        if enabled:
            self.config(bg=self.base_bg, fg=self.base_fg, cursor="hand2")
        else:
            self.config(bg=DISABLED_BG, fg=DISABLED_FG, cursor="arrow")


class Switch(tk.Canvas):
    """On/off toggle switch. Calls command(new_state) when clicked."""

    def __init__(self, master, is_on, command, bg="white"):
        super().__init__(master, width=48, height=26, bg=bg,
                         highlightthickness=0, cursor="hand2")
        self.is_on = is_on
        self.command = command
        self.bind("<Button-1>", lambda e: self.command(not self.is_on))
        self.draw()

    def draw(self):
        self.delete("all")
        color = SUCCESS if self.is_on else TOGGLE_OFF
        self.create_oval(1, 1, 25, 25, fill=color, outline=color)
        self.create_oval(23, 1, 47, 25, fill=color, outline=color)
        self.create_rectangle(13, 1, 35, 25, fill=color, outline=color)
        x = 36 if self.is_on else 12
        self.create_oval(x - 10, 3, x + 10, 23, fill="white", outline="white")


def make_badge(parent, status):
    return tk.Label(parent, text=status.title(), bg=STATUS_COLORS[status],
                    fg="white", font=F_BOLD, padx=12, pady=2)


class ConfirmDialog(tk.Toplevel):
    """Logout confirmation (matches screen 5 of the design)."""

    def __init__(self, master, title, message, confirm_text, on_confirm):
        super().__init__(master, bg="white")
        self.title("Canteen Ordering System")
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.on_confirm = on_confirm

        body = tk.Frame(self, bg="white", padx=36, pady=24)
        body.pack()
        icon = tk.Canvas(body, width=48, height=48, bg="white", highlightthickness=0)
        icon.create_oval(2, 2, 46, 46, fill=PRIMARY, outline=PRIMARY)
        icon.create_text(24, 24, text="?", fill="white", font=("Segoe UI", 20, "bold"))
        icon.pack()
        tk.Label(body, text=title, bg="white", fg=TEXT, font=F_H2).pack(pady=(10, 2))
        tk.Label(body, text=message, bg="white", fg=MUTED, font=F_TEXT).pack(pady=(0, 16))

        row = tk.Frame(body, bg="white")
        row.pack(fill="x")
        row.columnconfigure((0, 1), weight=1, uniform="b")
        FlatButton(row, "Cancel", self.destroy, bg="white", fg=TEXT,
                   hover=BG, outline=True).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        FlatButton(row, confirm_text, self._confirm, bg=PRIMARY,
                   hover=PRIMARY_DARK).grid(row=0, column=1, sticky="ew", padx=(6, 0))

        self.update_idletasks()
        top = master.winfo_toplevel()
        x = top.winfo_rootx() + (top.winfo_width() - self.winfo_width()) // 2
        y = top.winfo_rooty() + (top.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{x}+{y}")
        self.grab_set()

    def _confirm(self):
        self.destroy()
        self.on_confirm()


# ----------------------------------------------------------------------------
# SCREEN 1: LOGIN
# ----------------------------------------------------------------------------
class LoginFrame(tk.Frame):
    def __init__(self, master, api, on_success):
        super().__init__(master, bg=BG)
        self.api = api
        self.on_success = on_success

        box = make_card(self)
        box.place(relx=0.5, rely=0.5, anchor="center")
        inner = tk.Frame(box, bg="white", padx=40, pady=30)
        inner.pack()

        logo = tk.Canvas(inner, width=72, height=72, bg="white", highlightthickness=0)
        logo.create_oval(2, 2, 70, 70, fill=PRIMARY, outline=PRIMARY)
        logo.create_text(36, 36, text="C", fill="white", font=("Segoe UI", 28, "bold"))
        logo.pack()
        tk.Label(inner, text="Canteen Ordering System", bg="white", fg=TEXT,
                 font=F_H2).pack(pady=(10, 0))
        tk.Label(inner, text="Staff Login", bg="white", fg=MUTED,
                 font=F_TEXT).pack(pady=(0, 18))

        tk.Label(inner, text="Username", bg="white", fg=TEXT, font=F_BOLD,
                 anchor="w").pack(fill="x")
        self.username = ttk.Entry(inner, width=32, font=F_TEXT)
        self.username.pack(pady=(2, 10), ipady=4)

        tk.Label(inner, text="Password", bg="white", fg=TEXT, font=F_BOLD,
                 anchor="w").pack(fill="x")
        self.password = ttk.Entry(inner, width=32, font=F_TEXT, show="*")
        self.password.pack(pady=(2, 16), ipady=4)

        FlatButton(inner, "Login", self.do_login).pack(fill="x")

        self.message = tk.Label(inner, text="", bg="white", fg=DANGER, font=F_SMALL)
        self.message.pack(pady=(8, 0))
        note = "Authorized staff only."
        if USE_MOCK:
            note += "\n(Mock mode: any username and password works)"
        tk.Label(inner, text=note, bg="white", fg=MUTED, font=F_SMALL).pack(pady=(6, 0))

        self.username.focus()
        master.bind("<Return>", lambda e: self.do_login())

    def do_login(self):
        self.message.config(text="")
        try:
            stall_name = self.api.login(
                self.username.get().strip(), self.password.get())
        except ApiError as err:
            self.message.config(text=str(err))
            return
        self.master.unbind("<Return>")
        self.on_success(stall_name)


# ----------------------------------------------------------------------------
# SCREENS 2 + 3: DASHBOARD AND MENU MANAGEMENT
# ----------------------------------------------------------------------------
class DashboardFrame(tk.Frame):
    def __init__(self, master, api, stall_name, on_logout):
        super().__init__(master, bg=BG)
        self.api = api
        self.stall_name = stall_name
        self.on_logout = on_logout
        self.orders = {}
        self.menu_items = {}
        self.menu_snapshot = None
        self.refresh_job = None
        self.clock_job = None

        self.build_sidebar()
        self.content = tk.Frame(self, bg=BG, padx=22, pady=16)
        self.content.pack(side="left", fill="both", expand=True)

        self.page_dashboard = tk.Frame(self.content, bg=BG)
        self.page_menu = tk.Frame(self.content, bg=BG)
        self.build_dashboard_page()
        self.build_menu_page()

        self.show_page("dashboard")
        self.tick_clock()
        self.refresh()

    # ---------- Sidebar ----------
    def build_sidebar(self):
        side = tk.Frame(self, bg=SIDEBAR, width=190)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        logo = tk.Canvas(side, width=56, height=56, bg=SIDEBAR, highlightthickness=0)
        logo.create_oval(2, 2, 54, 54, fill="white", outline="white")
        logo.create_text(28, 28, text="C", fill=PRIMARY, font=("Segoe UI", 22, "bold"))
        logo.pack(pady=(22, 6))
        tk.Label(side, text="Canteen\nOrdering System", bg=SIDEBAR, fg="white",
                 font=F_BOLD, justify="center").pack(pady=(0, 24))

        self.nav = {}
        for key, label in [("dashboard", "Dashboard"), ("menu", "Menu")]:
            item = tk.Label(side, text=label, bg=SIDEBAR, fg="white", font=F_BOLD,
                            anchor="w", padx=22, pady=11, cursor="hand2")
            item.pack(fill="x")
            item.bind("<Button-1>", lambda e, k=key: self.show_page(k))
            self.nav[key] = item

        logout = tk.Label(side, text="Logout", bg=SIDEBAR, fg="white", font=F_TEXT,
                          anchor="w", padx=22, pady=11, cursor="hand2")
        logout.pack(side="bottom", fill="x", pady=(0, 14))
        logout.bind("<Button-1>", lambda e: self.ask_logout())

    def show_page(self, name):
        self.page_dashboard.pack_forget()
        self.page_menu.pack_forget()
        page = self.page_dashboard if name == "dashboard" else self.page_menu
        page.pack(fill="both", expand=True)
        for key, item in self.nav.items():
            item.config(bg=SIDEBAR_ACTIVE if key == name else SIDEBAR)

    # ---------- Dashboard page ----------
    def build_dashboard_page(self):
        page = self.page_dashboard

        # header
        head = tk.Frame(page, bg=BG)
        head.pack(fill="x")
        left = tk.Frame(head, bg=BG)
        left.pack(side="left")
        tk.Label(left, text=f"Welcome, {self.stall_name}!", bg=BG, fg=TEXT,
                 font=F_H1).pack(anchor="w")
        tk.Label(left, text="Here's what's happening with your orders today.",
                 bg=BG, fg=MUTED, font=F_TEXT).pack(anchor="w")
        self.clock_label = tk.Label(head, text="", bg=BG, fg=TEXT, font=F_TEXT)
        self.clock_label.pack(side="right", anchor="n")

        # stat cards
        stats = tk.Frame(page, bg=BG)
        stats.pack(fill="x", pady=14)
        stats.columnconfigure((0, 1, 2, 3), weight=1, uniform="stat")
        self.stat_labels = {}
        for col, (key, label, tint, color) in enumerate([
                ("active", "Active Orders", ACTIVE_TINT, PRIMARY),
                ("completed", "Completed", COMPLETED_TINT, SUCCESS),
                ("preparing", "Preparing", PREPARING_TINT, SECONDARY),
                ("pending", "Pending", PENDING_TINT, MUTED)]):
            card = make_card(stats)
            card.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 8, 0))
            row = tk.Frame(card, bg="white", padx=12, pady=10)
            row.pack(fill="x")
            dot = tk.Canvas(row, width=40, height=40, bg="white", highlightthickness=0)
            dot.create_oval(1, 1, 39, 39, fill=tint, outline=tint)
            dot.create_oval(14, 14, 26, 26, fill=color, outline=color)
            dot.pack(side="left")
            text = tk.Frame(row, bg="white")
            text.pack(side="left", padx=10)
            number = tk.Label(text, text="0", bg="white", fg=TEXT, font=("Segoe UI", 18, "bold"))
            number.pack(anchor="w")
            tk.Label(text, text=label, bg="white", fg=MUTED, font=F_SMALL).pack(anchor="w")
            self.stat_labels[key] = number

        # body: orders table + details panel
        body = tk.Frame(page, bg=BG)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, minsize=290)
        body.rowconfigure(0, weight=1)

        self.build_orders_table(body)
        self.build_details_panel(body)

    def build_orders_table(self, body):
        card = make_card(body)
        card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        title = tk.Frame(card, bg="white", padx=12, pady=10)
        title.pack(fill="x")
        tk.Label(title, text="Active Orders", bg="white", fg=TEXT, font=F_H2).pack(side="left")
        tk.Label(title, text=" (Oldest First)", bg="white", fg=MUTED, font=F_TEXT).pack(side="left")

        style = ttk.Style()
        style.configure("Orders.Treeview", rowheight=34, font=F_TEXT,
                        background="white", fieldbackground="white", borderwidth=0)
        style.configure("Orders.Treeview.Heading", font=F_BOLD,
                        background=TABLE_HEADER_BG, foreground=TEXT, relief="flat")
        style.map("Orders.Treeview",
                  background=[("selected", TABLE_SELECTED_BG)],
                  foreground=[("selected", TEXT)])

        cols = ("no", "ticket", "customer", "items", "total", "status", "time")
        wrap = tk.Frame(card, bg="white")
        wrap.pack(fill="both", expand=True, padx=1, pady=(0, 1))
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings",
                                 style="Orders.Treeview", selectmode="browse")
        heads = {"no": "#", "ticket": "Ticket", "customer": "Customer",
                 "items": "Items", "total": "Total", "status": "Status", "time": "Time"}
        widths = {"no": 28, "ticket": 62, "customer": 105, "items": 170,
                  "total": 72, "status": 82, "time": 74}
        for c in cols:
            self.tree.heading(c, text=heads[c])
            self.tree.column(c, width=widths[c], anchor="w" if c in ("customer", "items") else "center",
                             stretch=(c == "items"))
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        for status, tint in ROW_TINTS.items():
            self.tree.tag_configure(status, background=tint)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_select())

    def build_details_panel(self, body):
        card = make_card(body)
        card.grid(row=0, column=1, sticky="nsew")
        inner = tk.Frame(card, bg="white", padx=16, pady=12)
        inner.pack(fill="both", expand=True)
        tk.Label(inner, text="Order Details", bg="white", fg=TEXT, font=F_H2).pack(anchor="w", pady=(0, 8))

        grid = tk.Frame(inner, bg="white")
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        self.detail = {}
        for r, (key, label) in enumerate([
                ("ticket", "Ticket No."), ("customer", "Customer"), ("items", "Items"),
                ("total", "Total"), ("status", "Status"), ("time", "Time Received"),
                ("payment", "Payment Method")]):
            tk.Label(grid, text=label, bg="white", fg=MUTED, font=F_TEXT,
                     anchor="nw").grid(row=r, column=0, sticky="nw", pady=4, padx=(0, 10))
            value = tk.Label(grid, text="-", bg="white", fg=TEXT, font=F_BOLD,
                             anchor="w", justify="left", wraplength=150)
            value.grid(row=r, column=1, sticky="w", pady=4)
            self.detail[key] = value
        self.detail["total"].config(font=("Segoe UI", 14, "bold"))
        self.detail["ticket"].config(font=("Segoe UI", 14, "bold"))

        # status buttons
        btns = tk.Frame(inner, bg="white")
        btns.pack(fill="x", side="bottom", pady=(10, 0))
        btns.columnconfigure((0, 1, 2), weight=1, uniform="btn")
        self.buttons = {}
        specs = [("confirmed", "Confirm", SUCCESS, HOVER_SUCCESS, 0, 0, 1),
                 ("preparing", "Preparing", SECONDARY, HOVER_SECONDARY, 0, 1, 1),
                 ("ready", "Ready", INFO, HOVER_INFO, 0, 2, 1),
                 ("completed", "Completed", DARK, HOVER_DARK, 1, 0, 1),
                 ("cancelled", "Cancel Order", DANGER, HOVER_DANGER, 1, 1, 2)]
        for status, label, color, hover, row, col, span in specs:
            btn = FlatButton(btns, label, lambda s=status: self.change_status(s),
                             bg=color, hover=hover)
            btn.grid(row=row, column=col, columnspan=span, sticky="ew", padx=2, pady=2)
            btn.set_enabled(False)
            self.buttons[status] = btn
        tk.Label(inner, text="Cash orders: click Confirm after the customer pays at\n"
                             "the counter. Card and GCash orders arrive confirmed.",
                 bg="white", fg=MUTED, font=F_SMALL, justify="left").pack(
                     side="bottom", anchor="w")

    # ---------- Orders logic ----------
    def selected_order(self):
        sel = self.tree.selection()
        return self.orders.get(int(sel[0])) if sel else None

    def on_select(self):
        order = self.selected_order()
        if order is None:
            for key, lbl in self.detail.items():
                lbl.config(text="-")
            self.detail["status"].config(bg="white", fg=TEXT, padx=0, pady=0)
            allowed = []
        else:
            d = self.detail
            d["ticket"].config(text=order["ticket_number"])
            d["customer"].config(text=order["customer_name"] or "-")
            d["items"].config(text="\n".join(
                f"\u2022 {i['name']} x{i['quantity']}" for i in order["items"]))
            d["total"].config(text=f"PHP {order['total']:.2f}")
            d["status"].config(text=order["status"].title(),
                               bg=STATUS_COLORS[order["status"]], fg="white", padx=12, pady=2)
            d["time"].config(text=order["created_at"], fg=PRIMARY)
            d["payment"].config(text=PAYMENT_LABELS.get(order["payment_method"], "-"))
            allowed = NEXT_ACTIONS.get(order["status"], [])
        for status, btn in self.buttons.items():
            btn.set_enabled(status in allowed)

    def change_status(self, new_status):
        order = self.selected_order()
        if order is None:
            return
        if new_status == "cancelled" and not messagebox.askyesno(
                "Cancel order", f"Cancel order {order['ticket_number']}?"):
            return
        try:
            self.api.set_status(order["id"], new_status)
        except ApiError as err:
            messagebox.showerror("Error", str(err))
            return
        self.refresh()

    # ---------- Menu page ----------
    def build_menu_page(self):
        page = self.page_menu
        tk.Label(page, text="Menu Management", bg=BG, fg=TEXT, font=F_H1).pack(anchor="w")
        tk.Label(page, text="Flip the switch to mark an item Available or Sold out. "
                            "Customers see the change on the stall page.",
                 bg=BG, fg=MUTED, font=F_TEXT).pack(anchor="w", pady=(0, 12))

        card = make_card(page)
        card.pack(fill="both", expand=True)

        header = tk.Frame(card, bg=TABLE_HEADER_BG, padx=14, pady=8)
        header.pack(fill="x")
        header.columnconfigure(0, weight=1)
        tk.Label(header, text="Item Name", bg=TABLE_HEADER_BG, font=F_BOLD, anchor="w").grid(row=0, column=0, sticky="w")
        tk.Label(header, text="Price", bg=TABLE_HEADER_BG, font=F_BOLD, width=12).grid(row=0, column=1)
        tk.Label(header, text="Available", bg=TABLE_HEADER_BG, font=F_BOLD, width=20).grid(row=0, column=2)

        # scrollable list of rows
        holder = tk.Frame(card, bg="white")
        holder.pack(fill="both", expand=True)
        canvas = tk.Canvas(holder, bg="white", highlightthickness=0)
        bar = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self.menu_rows = tk.Frame(canvas, bg="white")
        window = canvas.create_window((0, 0), window=self.menu_rows, anchor="nw")
        self.menu_rows.bind("<Configure>",
                            lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(window, width=e.width))
        canvas.bind("<Enter>", lambda e: canvas.bind_all(
            "<MouseWheel>", lambda ev: canvas.yview_scroll(int(-ev.delta / 120), "units")))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

    def load_menu(self):
        try:
            items = self.api.get_menu()
        except ApiError:
            return   # the Live/Offline label is handled by the orders refresh
        snapshot = tuple((m["id"], m["name"], m["price"], m["is_available"]) for m in items)
        if snapshot == self.menu_snapshot:
            return   # nothing changed, avoid redrawing
        self.menu_snapshot = snapshot
        self.menu_items = {m["id"]: m for m in items}

        for child in self.menu_rows.winfo_children():
            child.destroy()
        for m in items:
            row = tk.Frame(self.menu_rows, bg="white", padx=14, pady=10)
            row.pack(fill="x")
            row.columnconfigure(0, weight=1)
            tk.Label(row, text=m["name"], bg="white", fg=TEXT, font=F_TEXT,
                     anchor="w", justify="left", wraplength=360).grid(row=0, column=0, sticky="w")
            tk.Label(row, text=f"PHP {m['price']:.2f}", bg="white", fg=TEXT, font=F_TEXT,
                     width=12).grid(row=0, column=1)
            cell = tk.Frame(row, bg="white", width=160)
            cell.grid(row=0, column=2)
            Switch(cell, m["is_available"],
                   lambda new, mid=m["id"]: self.set_availability(mid, new)).pack(side="left", padx=(0, 8))
            tk.Label(cell, text="Available" if m["is_available"] else "Sold out",
                     bg="white", fg=SUCCESS if m["is_available"] else DANGER,
                     font=F_BOLD, width=10, anchor="w").pack(side="left")
            tk.Frame(self.menu_rows, bg=BORDER, height=1).pack(fill="x")

    def set_availability(self, item_id, new_state):
        try:
            self.api.set_availability(item_id, new_state)
        except ApiError as err:
            messagebox.showerror("Error", str(err))
            return
        self.load_menu()

    # ---------- Refresh loop and clock ----------
    def refresh(self):
        """Fetch orders, redraw, then schedule the next refresh."""
        if self.refresh_job:
            self.after_cancel(self.refresh_job)

        selected = self.tree.selection()
        try:
            orders, completed = self.api.get_orders()
        except ApiError:
            orders = None

        if orders is not None:
            self.orders = {o["id"]: o for o in orders}
            self.tree.delete(*self.tree.get_children())
            for n, o in enumerate(orders, start=1):   # server sorts oldest first
                items = ", ".join(f"{i['name']} x{i['quantity']}" for i in o["items"])
                self.tree.insert(
                    "", "end", iid=str(o["id"]), tags=(o["status"],),
                    values=(n, o["ticket_number"], o["customer_name"] or "-", items,
                            f"PHP {o['total']:.2f}", o["status"].title(), o["created_at"]))
            if selected and self.tree.exists(selected[0]):
                self.tree.selection_set(selected[0])
            self.on_select()

            self.stat_labels["active"].config(text=str(len(orders)))
            self.stat_labels["completed"].config(text=str(completed))
            self.stat_labels["preparing"].config(
                text=str(sum(1 for o in orders if o["status"] == "preparing")))
            self.stat_labels["pending"].config(
                text=str(sum(1 for o in orders if o["status"] == "pending")))

        self.load_menu()
        self.refresh_job = self.after(REFRESH_MS, self.refresh)

    def tick_clock(self):
        self.clock_label.config(text=datetime.now().strftime("%a, %b %d, %Y    %I:%M %p"))
        self.clock_job = self.after(1000, self.tick_clock)

    # ---------- Logout ----------
    def ask_logout(self):
        ConfirmDialog(self, "Log out?", "Are you sure you want to log out?",
                      "Log Out", self.on_logout)

    def destroy(self):
        for job in (self.refresh_job, self.clock_job):
            if job:
                self.after_cancel(job)
        super().destroy()


# ----------------------------------------------------------------------------
# APP
# ----------------------------------------------------------------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Canteen Ordering System")
        self.geometry("1120x680")
        self.minsize(980, 620)
        self.configure(bg=BG)
        ttk.Style(self).theme_use("clam")   # lets us color Treeview headings

        self.api = make_api()
        self.current = None
        self.show_login()

    def swap(self, frame):
        if self.current is not None:
            self.current.destroy()
        self.current = frame
        self.current.pack(fill="both", expand=True)

    def show_login(self):
        self.api = make_api()   # fresh session after logout
        self.swap(LoginFrame(self, self.api, self.show_dashboard))

    def show_dashboard(self, stall_name):
        self.swap(DashboardFrame(self, self.api, stall_name, self.show_login))


if __name__ == "__main__":
    App().mainloop()